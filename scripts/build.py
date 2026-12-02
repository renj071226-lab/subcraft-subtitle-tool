#!/usr/bin/env python3
"""构建与打包脚本：应用包、模型包、冻结版验证。

在 products/subtitle-tool/ 下运行（路径都按脚本所在位置推导，CI 上同样能用）：
  python3 scripts/build.py --app          # PyInstaller 出应用包 + 许可文件复制到包根 + 打应用 ZIP
  python3 scripts/build.py --model-pack   # 打模型包 ZIP（保留符号链接，只含用得上的模型）
  python3 scripts/build.py --smoke        # 轻冒烟：复制一份应用包，--cli --help + 单语转写跑通
  python3 scripts/build.py --verify       # 重验证：应用包 + 解压模型包，跑冻结版 --self-test
  python3 scripts/build.py --all          # 以上全部（--smoke 在 --verify 之后跑，避免互相干扰）

设计说明（教训都来自 M4-PLAN.md 步骤 2/3 的实测）：
- 应用包不含模型（M4 步骤 3 定，分包交付）。构建完必须断言 dist 里没有
  models/，否则就是旧的全捆绑残留或 spec 回退——PyInstaller 不清理旧 dist，
  所以构建一律加 --clean --noconfirm。
- 许可文件进 datas 只会落在 _internal/ 里，买家在包根目录看不到；构建完再
  手工复制一份到包根目录（ScribeDrop 的做法），并断言它们在包根。
- 模型包是普通目录，不用符号链接（2026-11-27 修）：.hf-cache 的符号链接
  布局（snapshots/ 指回 blobs/ 的权重）经 Python zipfile 解压或 Windows
  自带解压会变成装着路径文字的小文件，冻结版随即报“无法加载识别模型”。
  所以模型包只含实文件：models/opus-mt-en-zh-ct2-int8（翻译）+
  models/whisper-base（识别，4 个文件从 HF 缓存里按真实路径拷出来），
  程序先找这个普通目录（见 subtitle_tool._asr_model_dir）。模型包平台
  无关，打一次即可，Windows/macOS 构建机不用重复打；打包全程不用 zip
  命令，Windows 自带解压也能直接解。
- --smoke 与 --verify 都在 build/ 下搭台操作，不污染 dist/（--smoke 会让
  冻结版首次运行自动下载识别模型，下载物落在台子里的 _internal/.hf-cache）。
"""

import argparse
import hashlib
import os
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parent.parent
DIST_DIR = PROJECT_DIR / "dist"
APP_DIR = DIST_DIR / "subtitle-tool"
APP_ZIP = DIST_DIR / "SubCraft-字幕工坊-应用包.zip"
MODEL_ZIP = DIST_DIR / "SubCraft-字幕工坊-模型包.zip"
LICENSE_FILES = ["LICENSE", "THIRD-PARTY-NOTICES.md", "GPL-2.0.txt"]
BUILD_DIR = PROJECT_DIR / "build"


def run(cmd, **kwargs):
    print(f"$ {' '.join(str(c) for c in cmd)}", flush=True)
    subprocess.run(cmd, check=True, **kwargs)


def sha256(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def exe_name():
    return "subtitle-tool.exe" if sys.platform.startswith("win") else "subtitle-tool"


def pyinstaller_cmd():
    venv_exe = PROJECT_DIR / ".venv" / "bin" / "pyinstaller"
    if venv_exe.is_file():
        return [str(venv_exe)]
    return [sys.executable, "-m", "PyInstaller"]


def build_app():
    """PyInstaller 出应用包，许可文件复制到包根，断言布局，打应用 ZIP。"""
    run([*pyinstaller_cmd(), "--clean", "--noconfirm", "subtitle-tool.spec"],
        cwd=PROJECT_DIR)
    exe = APP_DIR / exe_name()
    assert exe.is_file(), f"应用包里没有可执行文件：{exe}"
    for name in LICENSE_FILES:
        shutil.copyfile(PROJECT_DIR / name, APP_DIR / name)
        assert (APP_DIR / name).is_file(), f"许可文件没落到包根：{name}"
    # _internal 里也有一份（datas 进来的），包根这一份才是买家看得见的。
    # 示例音频也放一份到包根：README 让买家“把包里自带的 jfk-10s.wav 拖进去
    # 试手”，它若只在 _internal/samples/ 里，买家根本找不到（2026-11-28
    # 步骤 6 验收挖出）；datas 那份留着，冻结版 --self-test 用它。
    shutil.copyfile(PROJECT_DIR / "samples" / "jfk-10s.wav", APP_DIR / "jfk-10s.wav")
    assert (APP_DIR / "jfk-10s.wav").is_file(), "示例音频没落到包根"
    assert (APP_DIR / "_internal" / "glossary.json").is_file(), "术语表没进包"
    assert not (APP_DIR / "models").exists(), (
        "应用包里混进了 models/：要么是旧的全捆绑残留，要么是 spec 回退了")
    app_bytes = 0
    seen_inodes = set()
    for path in APP_DIR.rglob("*"):
        if not path.is_file():
            continue
        stat = path.stat()  # 跟随符号链接；同 inode 只计一次，避免版本化 .so 链接重复计数
        key = (stat.st_dev, stat.st_ino)
        if key not in seen_inodes:
            seen_inodes.add(key)
            app_bytes += stat.st_size
    print(f"应用包：{APP_DIR}，解包 {app_bytes / 1e6:.1f} MB（唯一文件计）", flush=True)
    if APP_ZIP.exists():
        APP_ZIP.unlink()
    with zipfile.ZipFile(APP_ZIP, "w", zipfile.ZIP_DEFLATED) as zf:
        for path in sorted(APP_DIR.rglob("*")):
            if path.is_file():
                # zipfile 跟随符号链接存目标内容（11-26 的 218.5MB 包就是这么打的）；
                # 解压后两个名字都是实文件，程序照常跑，只多占一点体积。
                zf.write(path, path.relative_to(DIST_DIR))
    with zipfile.ZipFile(APP_ZIP) as zf:
        assert zf.testzip() is None, "应用 ZIP 校验失败"
        assert f"subtitle-tool/{exe_name()}" in zf.namelist(), "应用 ZIP 里没有可执行文件"
    print(f"应用 ZIP：{APP_ZIP}，{APP_ZIP.stat().st_size / 1e6:.1f} MB，"
          f"SHA-256 {sha256(APP_ZIP)[:16]}…", flush=True)
    return APP_DIR


def build_model_pack():
    """打模型包 ZIP：只含实文件，不用符号链接，任何解压工具都能解。

    内容只有 models/ 下两个子目录：
    - opus-mt-en-zh-ct2-int8：翻译模型（转换产物，实文件，原样拷）。
    - whisper-base：识别模型，从 .hf-cache 里按真实路径拷出 4 个文件
      （model.bin、config.json、tokenizer.json、vocabulary.txt），
      解析 snapshots/ 里的符号链接取到真正的权重文件。
    models/ 里的 opus 原始包（299MB）与官方 zip（276MB）、.hf-cache
    的其余内容都不进包。"""
    opus = PROJECT_DIR / "models" / "opus-mt-en-zh-ct2-int8"
    assert opus.is_dir(), f"翻译模型目录缺失：{opus}"
    snapshot = PROJECT_DIR / ".hf-cache" / "hub" / "models--Systran--faster-whisper-base" / "snapshots"
    revisions = [p for p in snapshot.iterdir() if p.is_dir()] if snapshot.is_dir() else []
    assert len(revisions) == 1, f"识别模型快照应恰好 1 个，实际 {len(revisions)} 个"
    revision = revisions[0]
    whisper_files = {}
    for name in ("model.bin", "config.json", "tokenizer.json", "vocabulary.txt"):
        target = (revision / name).resolve()
        assert target.is_file(), f"识别模型缺 {name}：{revision / name}"
        whisper_files[name] = target
    if MODEL_ZIP.exists():
        MODEL_ZIP.unlink()
    with zipfile.ZipFile(MODEL_ZIP, "w", zipfile.ZIP_DEFLATED) as zf:
        for path in sorted(opus.rglob("*")):
            if path.is_file():
                assert not path.is_symlink(), f"模型包里出现符号链接：{path}"
                zf.write(path, path.relative_to(PROJECT_DIR))
        for name, target in sorted(whisper_files.items()):
            zf.write(target, f"models/whisper-base/{name}")
    with zipfile.ZipFile(MODEL_ZIP) as zf:
        names = zf.namelist()
        infos = zf.infolist()
        uncompressed = sum(info.file_size for info in infos)
        assert zf.testzip() is None, "模型 ZIP 校验失败"
        assert "models/whisper-base/model.bin" in names, "模型包里没有识别模型"
        assert "models/opus-mt-en-zh-ct2-int8/model.bin" in names, "模型包里没有翻译模型"
        assert not any("opus-mt-en-zh-original" in n or "opus-2020-07-17.zip" in n
                       or ".hf-cache" in n for n in names), "模型包里混进了不该有的东西"
        links = [i for i in infos if (i.external_attr >> 16) & 0o120000 == 0o120000]
        assert not links, f"模型包里还有 {len(links)} 个符号链接"
    assert 200_000_000 < uncompressed < 260_000_000, (
        f"模型包解包 {uncompressed / 1e6:.0f} MB，不在 200–260MB 之间——可能漏了模型或重复打包了")
    print(f"模型 ZIP：{MODEL_ZIP}，{MODEL_ZIP.stat().st_size / 1e6:.1f} MB"
          f"（解包 {uncompressed / 1e6:.1f} MB），SHA-256 {sha256(MODEL_ZIP)[:16]}…",
          flush=True)
    return MODEL_ZIP


def stage_app_with_models(stage, inside=True):
    """把应用包复制到台子、把模型包解压到程序旁边，供 --smoke / --verify 用。

    inside=True（默认）：模型包解压到程序文件夹里面（<台子>/subtitle-tool/models/），
    即构建脚本一直用的搭台布局；inside=False：解压到台子根目录，models/ 落在
    程序文件夹旁边（<台子>/models/），即 README 教买家的布局。两种布局程序都
    要认（2026-11-28 步骤 6 验收：只认里面那一种时，按 README 装的人断网会
    直接报“无法加载识别模型”），verify() 里两种都跑一遍冻结版自测。"""
    if stage.exists():
        shutil.rmtree(stage)
    stage.mkdir(parents=True)
    staged_app = stage / "subtitle-tool"
    shutil.copytree(APP_DIR, staged_app, symlinks=True)
    with zipfile.ZipFile(MODEL_ZIP) as zf:
        zf.extractall(staged_app if inside else stage)
    models_root = staged_app if inside else stage
    assert (models_root / "models" / "whisper-base" / "model.bin").is_file()
    assert (models_root / "models" / "opus-mt-en-zh-ct2-int8" / "model.bin").is_file()
    return staged_app


def run_frozen(exe, args, timeout):
    env = dict(os.environ)
    try:
        run([str(exe), *args], env=env, timeout=timeout)
    except subprocess.TimeoutExpired:
        raise AssertionError(f"冻结版 {args} 超时（{timeout} 秒）")


def smoke():
    """轻冒烟：--cli --help 能启动，再单语转写 10 秒样本（识别模型走自动下载）。"""
    stage = BUILD_DIR / "smoke-stage"
    if stage.exists():
        shutil.rmtree(stage)
    stage.mkdir(parents=True)
    staged_app = stage / "subtitle-tool"
    shutil.copytree(APP_DIR, staged_app, symlinks=True)
    exe = staged_app / exe_name()
    try:
        run_frozen(exe, ["--cli", "--help"], timeout=60)
        # 样本复制到台子里再转写，不污染仓库里的 samples/。
        sample = stage / "jfk-10s.wav"
        shutil.copyfile(PROJECT_DIR / "samples" / "jfk-10s.wav", sample)
        run_frozen(exe, ["--cli", str(sample), "--force"], timeout=900)
        srt = sample.with_suffix(".srt")
        assert srt.is_file() and srt.stat().st_size > 0, "冒烟转写没出字幕"
        print(f"冒烟通过：{srt.name} {srt.stat().st_size} 字节", flush=True)
    finally:
        shutil.rmtree(stage, ignore_errors=True)


def verify():
    """重验证：应用包 + 解压模型包，跑冻结版 --self-test（xvfb 下开窗口）。

    两种模型布局都跑一遍：程序文件夹里面（构建脚本一直用的搭台布局）与
    程序文件夹旁边（README 教买家的布局），免得只验一种、另一种在买家
    手里坏掉（2026-11-28 步骤 6 的教训）。"""
    assert MODEL_ZIP.is_file(), "先打模型包（--model-pack），再验证"
    for inside, label in ((True, "模型在程序文件夹里面"), (False, "模型在程序文件夹旁边")):
        stage = BUILD_DIR / ("verify-stage" if inside else "verify-stage-beside")
        staged_app = stage_app_with_models(stage, inside=inside)
        exe = staged_app / exe_name()
        try:
            if sys.platform.startswith("linux"):
                run(["xvfb-run", "-a", str(exe), "--self-test"], timeout=600)
            else:
                run([str(exe), "--self-test"], timeout=600)
            print(f"冻结版自测通过（{label}）", flush=True)
        finally:
            shutil.rmtree(stage, ignore_errors=True)


def main():
    # Windows 控制台默认 cp1252/cp936 等本地编码，打印中文日志会直接
    # UnicodeEncodeError（2026-12-02 GitHub Actions windows-latest 实测：
    # PyInstaller 已构建成功，倒在构建后的一句中文 print 上）。
    # 启动时先把标准输出/错误切到 UTF-8，替换不了的字符降级处理。
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--app", action="store_true", help="构建应用包并打 ZIP")
    parser.add_argument("--model-pack", action="store_true", help="打模型包 ZIP")
    parser.add_argument("--smoke", action="store_true", help="轻冒烟：启动 + 单语转写")
    parser.add_argument("--verify", action="store_true", help="冻结版 --self-test 全套")
    parser.add_argument("--all", action="store_true", help="以上全部")
    args = parser.parse_args()
    if args.all or not any([args.app, args.model_pack, args.smoke, args.verify]):
        args.app = args.model_pack = args.verify = True
    BUILD_DIR.mkdir(exist_ok=True)
    if args.app:
        build_app()
    if args.model_pack:
        build_model_pack()
    if args.verify:
        verify()
    if args.smoke:
        smoke()
    print("构建脚本完成。", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
