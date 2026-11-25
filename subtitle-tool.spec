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
# 3. 模型与缓存也要进包：翻译模型 models/opus-mt-en-zh-ct2-int8 与
#    faster-whisper 的 .hf-cache/hub，否则缺模型分支只会先交付原文再报错。
# 4. samples/jfk-10s.wav 是随包示例音频（10 秒），让买家双击就能试，不用
#    自己找视频；不是测试残留。
datas += [
    ('glossary.json', '.'),
    ('models/opus-mt-en-zh-ct2-int8', 'models/opus-mt-en-zh-ct2-int8'),
    ('.hf-cache/hub', '.hf-cache/hub'),
    ('samples/jfk-10s.wav', 'samples'),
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
    excludes=['nvidia'],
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
