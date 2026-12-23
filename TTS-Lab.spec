# -*- mode: python ; coding: utf-8 -*-
from PyInstaller.utils.hooks import collect_submodules
from PyInstaller.utils.hooks import collect_all

datas = [
    # 英文 / 中英混合模型用：内置英文 IPA 词典（CMUdict 转 IPA，压缩约 0.8 MB）
    # sherpa-onnx 2.x 已移除 espeak-ng，英文 Piper 模型只带 tokens 不带 lexicon，
    # 首次试听时由 engine.ensure_en_lexicon 释放成模型目录里的 lexicon.txt。
    ('app/assets/en_lexicon.txt.gz', 'assets'),
    # 英文词级 OOV 兜底词表（CMUdict 压缩词表，约 0.35 MB）
    ('app/assets/cmudict_words.txt.gz', 'assets'),
    # 共享底座：espeak-ng-data（英文/多语音素化兜底，约 18 MB，压缩后约 6 MB）
    ('app/assets/espeak-ng-data', 'assets/espeak-ng-data'),
    # Pocket TTS 克隆式模型内置参考音（约 50 KB）
    ('app/assets/refs', 'assets/refs'),
    # v1.6.0 克隆参考音库：内置 4 段中英文参考音（软件自己的模型合成，约 0.7 MB）
    ('app/assets/clone_refs', 'assets/clone_refs'),
    # v1.8.0 B/C 档情绪引擎包：只打包「子进程桥 + 下载/自检脚本」（几十 KB），
    # PyTorch 与权重一律下到 data/engine_packs，exe 体积不涨。
    ('engine_bridge', 'engine_bridge'),
]
binaries = []
hiddenimports = ['numpy', 'requests', 'tqdm', 'app', 'app.ui']
hiddenimports += collect_submodules('huggingface_hub')
tmp_ret = collect_all('sherpa_onnx')
datas += tmp_ret[0]; binaries += tmp_ret[1]; hiddenimports += tmp_ret[2]
tmp_ret = collect_all('onnx')
datas += tmp_ret[0]; binaries += tmp_ret[1]; hiddenimports += tmp_ret[2]
# v1.6.0：soundfile（导入 MP3 / FLAC / OGG 参考音，约 3 MB；含 _soundfile_data 里的 libsndfile）
for _mod in ('soundfile', '_soundfile_data'):
    tmp_ret = collect_all(_mod)
    datas += tmp_ret[0]; binaries += tmp_ret[1]; hiddenimports += tmp_ret[2]


a = Analysis(
    ['main.py'],
    pathex=[],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name='TTS-Lab',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
