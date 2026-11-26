# -*- mode: python ; coding: utf-8 -*-
from PyInstaller.utils.hooks import collect_data_files
from PyInstaller.utils.hooks import collect_all

datas = []
binaries = []
hiddenimports = []
# 冻结版实测教训（2026-11-25 试打包，见 M4-PLAN.md 步骤 2 记录）：
# 1. datas 的目标路径不要写 _internal 前缀：onedir 模式下 PyInstaller 会自动
#    在目标前再加一层 _internal，写了就会落到 _internal/_internal 里。
# 2. glossary.json 是运行期数据文件（bilingual_subtitles.py 用
#    Path(__file__).with_name("glossary.json") 读它），不进包就会在翻译后
#    报“打不开术语表”，GUI 只显示一句“字幕生成中断”。
# 3. 模型不进应用包（M4 步骤 3 定，分包交付）：翻译模型与识别模型缓存由
#    模型包提供，解压到程序所在目录；translation.py 与 subtitle_tool.py
#    在冻结版先找程序旁边的 models/ 与 .hf-cache，找不到才回落包内。
#    旧的全捆绑写法（datas 里写 models/ 与 .hf-cache/hub）已删。
# 4. samples/jfk-10s.wav 是随包示例音频（10 秒），让买家双击就能试，不用
#    自己找视频；jfk-opening.wav 与 faraday-candle-lecture3.wav 是冻结版
#    --self-test 的对照样本（gui.py 自测用），不是测试残留。
# 5. hf_xet 已排除（M4 步骤 3 瘦身实测）：huggingface_hub 的可选依赖，
#    本产品只读本地模型、从不联网下载，冻结版实测去掉后管线照常跑，省约 11 MB。
# 6. 许可合规包随包走：LICENSE + THIRD-PARTY-NOTICES.md + GPL-2.0.txt
#    进 datas 后只会落在 _internal/ 里（见第 1 条），买家在包根目录看不到；
#    按 ScribeDrop 的做法，构建完再手工复制一份到包根目录
#    （cp LICENSE THIRD-PARTY-NOTICES.md GPL-2.0.txt dist/subtitle-tool/）。
#    步骤 4 出跨平台包时把这一步写进构建脚本，别只靠 datas。
datas += [
    ('glossary.json', '.'),
    ('LICENSE', '.'),
    ('THIRD-PARTY-NOTICES.md', '.'),
    ('GPL-2.0.txt', '.'),
    ('samples/jfk-10s.wav', 'samples'),
    ('samples/jfk-opening.wav', 'samples'),
    ('samples/long-sample/faraday-candle-lecture3.wav', 'samples/long-sample'),
]
datas += collect_data_files('onnxruntime')
tmp_ret = collect_all('tkinterdnd2')
datas += tmp_ret[0]; binaries += tmp_ret[1]; hiddenimports += tmp_ret[2]
tmp_ret = collect_all('faster_whisper')
datas += tmp_ret[0]; binaries += tmp_ret[1]; hiddenimports += tmp_ret[2]
tmp_ret = collect_all('ctranslate2')
datas += tmp_ret[0]; binaries += tmp_ret[1]; hiddenimports += tmp_ret[2]
tmp_ret = collect_all('av')
datas += tmp_ret[0]; binaries += tmp_ret[1]; hiddenimports += tmp_ret[2]


a = Analysis(
    ['gui.py'],
    pathex=[],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=['nvidia', 'hf_xet'],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='subtitle-tool',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=True,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name='subtitle-tool',
)
