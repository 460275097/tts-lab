"""B / C 档：独立下载的「情绪引擎包」（PyTorch 底座 + 模型），与 exe 本体完全分离。

为什么这么做
------------
IndexTTS2 / F5-TTS 这类「原生支持情绪」的模型必须装 PyTorch，依赖 + 权重 1.5 ~ 7 GB，
再把它们塞进 exe 会让 exe 从 75 MB 涨到几 GB。所以：

  1) exe 里只放「引擎包管理器 + 子进程桥」（几十 KB 的 Python 代码）；
  2) 底座 `data/engine_packs/runtime`（便携 Python 3.11 + CPU 版 torch/torchaudio）与
     每个包的模型目录都在 exe 外面，用户点「下载」时才下；
  3) 真正推理时用底座 Python 起一个常驻子进程（worker），父子进程用 JSON Lines 通信，
     模型只加载一次，之后逐句复用——情绪页签的「逐句喂情绪脚本」就落在这条通道上。

包状态目录
----------
  data/engine_packs/
    runtime/python/python.exe       便携 Python + site-packages（torch 等）
    runtime/runtime.json            底座安装标记
    <pack_id>/
      src/…                         源码（index-tts 用；f5-tts 走 pip 不需要）
      ckpt/  checkpoints/           模型权重
      install.ps1                   本次生成的安装脚本（可人工查看/重跑）
      install.log                   安装日志（界面「查看日志」直接打开）
      state.json                    {stage, pct, msg, updated}（安装进度）
      installed.json                {ok:true, ...}（装好标记，界面据此显示「✅已下载」）

环境变量（只作为默认值）
------------------------
  TTS_PACK_DIR        引擎包根目录（默认 <程序目录>/data/engine_packs）
  TTS_PACK_PY         直接指定底座 python.exe（调试用）
  TTS_PACK_THREADS    子进程里 torch.set_num_threads 的值（默认跟 config.threads_of 一致）
"""
import json
import os
import re
import subprocess
import sys
import tempfile
import threading
import time

from . import config

# ---------------- 包注册表 ----------------
PACKS = [
    {
        "id": "indextts2",
        "tier": "B",
        "name": "IndexTTS2（原生情绪 · 中文最强）",
        "short": "IndexTTS2",
        "repo": "https://github.com/index-tts/index-tts",
        "tier_label": "B 档 · 原生情绪引擎",
        "langs": ["zh", "en", "mix"],
        "lang_label": "中文 / 英文 / 中英混合",
        "appr_mb": 6800,
        "need_ref": True,
        "need_ref_text": True,
        "emotion_modes": ["vector", "audio", "text"],
        "native": [
            "情绪向量 emo_vector（8 维：高兴/愤怒/悲伤/恐惧/反感/低落/惊讶/平静）",
            "情绪权重 emo_alpha 0~1.2（模型内部对向量分支按 0~1 裁剪）",
            "情绪参考音 emo_audio_prompt（换情绪参考音，音色仍由参考音决定）",
            "情绪文字指令 emo_text（use_emo_text，需额外的 Qwen 情绪模型）",
            "音色 / 情绪解耦：参考音定音色，情绪向量或情绪参考音定情绪",
        ],
        "limits": "CPU 能跑但慢（1.9B 参数量级，2 核 CPU 每句几十秒到几分钟）；8 GB 内存机器吃紧，建议 16 GB 或独显。",
        "weights_note": "IndexTeam/IndexTTS-2（gpt/s2mel/emo_matrix 等）+ 辅助模型 w2v-bert-2.0 / MaskGCT / campplus / BigVGAN",
    },
    {
        "id": "f5tts",
        "tier": "C",
        "name": "F5-TTS（情绪参考音 · 轻量克隆）",
        "short": "F5-TTS",
        "repo": "https://github.com/SWivid/F5-TTS",
        "tier_label": "C 档 · 情绪参考音引擎",
        "langs": ["zh", "en", "mix"],
        "lang_label": "中文 / 英文（短句更稳）",
        "appr_mb": 1700,
        "need_ref": True,
        "need_ref_text": True,
        "emotion_modes": ["audio"],
        "native": [
            "情绪由「参考音」决定：12 段内置情绪参考音（平静/开心/生气/悲伤/惊讶/温柔）直接选",
            "音色与情绪同时来自参考音——想同一把嗓子换情绪，就换同一说话人的另一段情绪参考音",
            "语速 speed（0.5~2.0）、nfe_step（质量/速度换算步数）、cfg_strength",
        ],
        "limits": "音色和情绪绑定在参考音上（不像 IndexTTS2 能解耦）；长句容易漏字，建议按短句喂；CPU 比 IndexTTS2 快很多。",
        "weights_note": "SWivid/F5-TTS · F5TTS_v1_Base（model_1250000.safetensors 1.35 GB）+ vocos-mel-24khz 声码器",
    },
]
PACK_BY_ID = {p["id"]: p for p in PACKS}

# 共享底座（便携 Python + CPU torch）
RUNTIME_PIP = [
    ("numpy>=2.2,<2.6", "数值（torch 2.x 要 numpy 2，别再退回 1.26）"),
    ("scipy", "数值/重采样"),
    ("soundfile", "音频读写（wav/flac/ogg）"),
    ("huggingface_hub", "下权重"),
    ("modelscope", "国内权重镜像（可选）"),
    ("librosa", "音频前端"),
]
# 每个包额外的 pip 依赖
PACK_PIP = {
    "indextts2": [
        ("transformers==4.52.4", "文本/语义模型"),
        ("omegaconf", "配置"),
        ("safetensors", "权重读取"),
        ("munch", "配置容器"),
        ("einops", "张量重排"),
        ("g2p-en", "英文 G2P"),
        ("sentencepiece", "BPE"),
        ("cn2an", "中文数字"),
        ("pypinyin", "拼音"),
        ("jieba", "分词"),
        ("wetext", "文本正则化"),
        ("vocos", "声码器辅助"),
        ("torchdiffeq", "扩散采样"),
        ("vector-quantize-pytorch", "语义编解码"),
        ("hydra-core", "配置"),
        ("tqdm", "进度"),
    ],
    "f5tts": [
        ("f5-tts", "F5-TTS 官方包"),
    ],
}

_MIRROR_PYPI = "https://pypi.tuna.tsinghua.edu.cn/simple"
_MIRROR_HF = "https://hf-mirror.com"
# 源码 zip 多镜像（GitHub 直连在国内经常只有几十 KB/s）
_SRC_MIRRORS = [
    "https://gh-proxy.com/https://codeload.github.com/{repo}/zip/refs/heads/{branch}",
    "https://ghproxy.net/https://codeload.github.com/{repo}/zip/refs/heads/{branch}",
    "https://codeload.github.com/{repo}/zip/refs/heads/{branch}",
]

_LOCK = threading.Lock()
_ADAPTERS = {}


# ---------------- 路径 ----------------
def packs_root() -> str:
    env = os.environ.get("TTS_PACK_DIR", "").strip()
    if env:
        return env
    return os.path.join(config.app_root(), "data", "engine_packs")


def pack_dir(pid: str) -> str:
    return os.path.join(packs_root(), pid)


def runtime_dir() -> str:
    return os.path.join(packs_root(), "runtime")


def runtime_py() -> str:
    env = os.environ.get("TTS_PACK_PY", "").strip()
    if env and os.path.exists(env):
        return env
    return os.path.join(runtime_dir(), "python", "python.exe")


def pack_python(pid: str) -> str:
    """该包用哪个 Python：优先包内独立 venv（B 档要 torch 2.8 + transformers 4.52，会跟 C 档冲突），否则共享底座。"""
    venv = os.path.join(pack_dir(pid), "venv", "Scripts", "python.exe")
    if os.path.exists(venv):
        return venv
    return runtime_py()


def bridge_dir() -> str:
    cands = [os.path.join(getattr(sys, "_MEIPASS", ""), "engine_bridge"),
             os.path.join(config.app_root(), "engine_bridge"),
             os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "engine_bridge")]
    for c in cands:
        if c and os.path.isdir(c):
            return c
    return cands[1]


def _dir_mb(path: str) -> float:
    total = 0
    for root, _dirs, files in os.walk(path):
        for f in files:
            try:
                total += os.path.getsize(os.path.join(root, f))
            except Exception:
                pass
    return total / (1024.0 * 1024.0)


# ---------------- 状态 ----------------
def runtime_status() -> dict:
    py = runtime_py()
    ok = os.path.exists(py)
    info = {"ok": ok, "python": py, "mb": 0.0, "torch": "", "log": "", "stamp": ""}
    if ok:
        try:
            info["mb"] = round(_dir_mb(runtime_dir()), 1)
        except Exception:
            pass
        mark = os.path.join(runtime_dir(), "runtime.json")
        if os.path.exists(mark):
            try:
                with open(mark, "r", encoding="utf-8") as f:
                    d = json.load(f)
                info["torch"] = d.get("torch", "")
                info["stamp"] = d.get("installed_at", "")
            except Exception:
                pass
        logf = os.path.join(runtime_dir(), "install.log")
        if os.path.exists(logf):
            info["log"] = _tail(logf, 4000)
    return info


def _tail(path: str, limit: int = 4000) -> str:
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            data = f.read()
        return data[-limit:]
    except Exception:
        return ""


def state(pid: str) -> dict:
    p = pack_dir(pid)
    st = {"id": pid, "installed": False, "runtime": runtime_status()["ok"], "mb": 0.0,
          "stage": "未安装", "pct": 0, "msg": "", "log_tail": "", "busy": False,
          "weights_mb": 0.0, "src_mb": 0.0, "checked": False}
    if os.path.isdir(p):
        try:
            st["mb"] = round(_dir_mb(p), 1)
        except Exception:
            pass
    inst = os.path.join(p, "installed.json")
    if os.path.exists(inst):
        try:
            with open(inst, "r", encoding="utf-8") as f:
                d = json.load(f)
            st["installed"] = bool(d.get("ok"))
            st["checked"] = bool(d.get("checked"))
            st["installed_at"] = d.get("installed_at", "")
            st["weights_mb"] = d.get("weights_mb", 0)
        except Exception:
            pass
    sp = os.path.join(p, "state.json")
    if os.path.exists(sp):
        try:
            with open(sp, "r", encoding="utf-8") as f:
                d = json.load(f)
            st["stage"] = d.get("stage", st["stage"])
            st["pct"] = int(d.get("pct", 0) or 0)
            st["msg"] = d.get("msg", "")
            st["updated"] = d.get("updated", "")
        except Exception:
            pass
    logf = os.path.join(p, "install.log")
    if os.path.exists(logf):
        st["log_tail"] = _tail(logf, 2500)
    st["busy"] = _install_running(pid)
    if st["busy"] and st["stage"] in ("未安装", "完成"):
        st["stage"] = "安装中"
    return st


def _pid_file(pid: str) -> str:
    return os.path.join(pack_dir(pid), "install.pid")


def _install_running(pid: str) -> bool:
    """安装进程是否还在跑：看 pid 文件里的进程是否存活。"""
    pf = _pid_file(pid)
    if not os.path.exists(pf):
        return False
    try:
        with open(pf, "r", encoding="utf-8") as f:
            p = int(f.read().strip() or 0)
    except Exception:
        return False
    if p <= 0:
        return False
    try:
        out = subprocess.run(["tasklist", "/FI", f"PID eq {p}", "/NH"], capture_output=True, text=True,
                             timeout=8, creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
        return str(p) in (out.stdout or "")
    except Exception:
        return False


def badge(pid: str) -> str:
    """界面用的状态徽标：✅已下载 / ⏳安装中 42% / ⬇未下载 / ⚠底座缺失。"""
    st = state(pid)
    if st["installed"]:
        return "✅已下载"
    if st["busy"]:
        return f"⏳安装中 {st['pct']}%"
    if not st["runtime"]:
        return "⬇未下载（需先装底座）"
    return "⬇未下载"


# ---------------- 安装：生成脚本 + 后台执行 ----------------
def _write_state(pid: str, stage: str, pct: int, msg: str = ""):
    try:
        os.makedirs(pack_dir(pid), exist_ok=True)
        with open(os.path.join(pack_dir(pid), "state.json"), "w", encoding="utf-8") as f:
            json.dump({"stage": stage, "pct": int(pct), "msg": msg,
                       "updated": time.strftime("%Y-%m-%d %H:%M:%S")}, f, ensure_ascii=False)
    except Exception:
        pass


def _ps(path: str) -> str:
    return path.replace("'", "''")


def build_install_script(pid: str) -> str:
    """生成该包的 PowerShell 安装脚本（写到包目录，便于人工排查/重跑）。"""
    pack = PACK_BY_ID[pid]
    py = runtime_py()
    root = packs_root()
    pdir = pack_dir(pid)
    zip_urls = ",\n    ".join(f"'{u.format(repo=pack['repo'].split('github.com/')[-1], branch='main')}'"
                              for u in _SRC_MIRRORS) if pid == "indextts2" else ""
    pip_lines = "\n".join(f"Install-Pip '{n}'  # {why}" for n, why in RUNTIME_PIP + PACK_PIP.get(pid, []))
    weights_block = _weights_block(pid, py, pdir)
    src_block = _src_block(pid, pdir, zip_urls)
    return f"""# -*- coding: utf-8 -*-
# {pack['name']} 安装脚本（由朗读模型试听台 v{config.APP_VERSION} 生成，可人工重跑）
$ErrorActionPreference = 'Continue'
[Console]::OutputEncoding = [Text.Encoding]::UTF8
$pdir = '{_ps(pdir)}'
$py   = '{_ps(py)}'
$idx  = '{_MIRROR_PYPI}'
$env:HF_ENDPOINT = '{_MIRROR_HF}'
$env:HF_HUB_DISABLE_TELEMETRY = '1'
$env:HF_HUB_DISABLE_XET = '1'
$env:PIP_DISABLE_PIP_VERSION_CHECK = '1'
$env:PYTHONUTF8 = '1'
New-Item -ItemType Directory -Force -Path $pdir | Out-Null

function Log($m) {{
    $line = '[' + (Get-Date).ToString('HH:mm:ss') + '] ' + $m
    Write-Host $line
    Add-Content -Path (Join-Path $pdir 'install.log') -Value $line -Encoding UTF8
}}
function State($stage, $pct, $msg) {{
    $o = @{{ stage = $stage; pct = [int]$pct; msg = $msg; updated = (Get-Date).ToString('s') }}
    $o | ConvertTo-Json | Set-Content -Path (Join-Path $pdir 'state.json') -Encoding UTF8
    Log ("stage=$stage pct=$pct $msg")
}}
function Install-Pip($name) {{
    Log ("pip install " + $name)
    & $py -m pip install --no-cache-dir -i $idx --no-warn-script-location $name 2>&1 |
        Select-Object -Last 2 | ForEach-Object {{ Log $_ }}
}}

State '检查共享底座' 2 '检查便携 Python / torch'
if (-not (Test-Path $py)) {{ State '失败' 0 '缺少共享底座：请先在引擎包面板点「① 安装共享底座」'; exit 3 }}
$tv = & $py -c "import torch;print(torch.__version__)" 2>&1
Log ('base python ok, torch=' + ($tv -join ' '))
if ($tv -notmatch '^\\d') {{ State '失败' 0 '共享底座里的 torch 不可用，请重装底座'; exit 4 }}

State '安装 Python 依赖' 6 'pip 安装依赖（只装缺的）'
{pip_lines}
$tv = & $py -c "import torch;print(torch.__version__)" 2>&1
Log ('deps done, torch=' + ($tv -join ' '))
if ($tv -notmatch '^\\d') {{ State '失败' 8 '依赖安装后 torch 仍不可用，请看日志'; exit 5 }}

{src_block}
{weights_block}

$mb = 0
try {{ $mb = [math]::Round(((Get-ChildItem -Recurse -File -ErrorAction SilentlyContinue | Measure-Object Length -Sum).Sum) / 1MB, 1) }} catch {{}}
@{{ ok = $true; installed_at = (Get-Date).ToString('s'); mb = $mb; pack = '{pid}'; version = '{config.APP_VERSION}' }} |
    ConvertTo-Json | Set-Content -Path (Join-Path $pdir 'installed.json') -Encoding UTF8
State '完成' 100 ('安装完成，占用约 ' + $mb + ' MB')
Log 'PACK INSTALL DONE'
"""


def _src_block(pid: str, pdir: str, zip_urls: str) -> str:
    if pid != "indextts2":
        # f5-tts 走 pip（官方包自带全部代码），不需要拉源码
        return "State '准备代码' 12 'F5-TTS 由 pip 安装，无需拉源码'"
    return f"""State '下载源码' 12 '下载 index-tts 源码（多镜像自动回退）'
$srcRoot = Join-Path $pdir 'src'
New-Item -ItemType Directory -Force -Path $srcRoot | Out-Null
$zip = Join-Path $srcRoot 'index-tts.zip'
$urls = @(
    {zip_urls}
)
$got = $false
foreach ($u in $urls) {{
    if ($got) {{ break }}
    Log ('try ' + $u)
    & curl.exe -sSL --noproxy '*' --retry 2 --max-time 900 -o $zip $u
    if ((Test-Path $zip) -and ((Get-Item $zip).Length -gt 3000000)) {{ $got = $true }}
}}
if (-not $got) {{ State '失败' 12 '源码下载失败（GitHub 直连/镜像都没通），可稍后重试或手动放入 src 目录'; exit 6 }}
Log ('zip size=' + (Get-Item $zip).Length)
try {{ & tar.exe -xf $zip -C $srcRoot }} catch {{ Log ('tar failed: ' + $_) }}
$ex = Get-ChildItem $srcRoot -Directory -Filter 'index-tts*' | Select-Object -First 1
if ($ex) {{
    if (Test-Path (Join-Path $srcRoot 'index-tts')) {{ Log 'src dir exists, keep' }} else {{ Rename-Item $ex.FullName 'index-tts' }}
}}
Remove-Item $zip -ErrorAction SilentlyContinue
$pyFile = Join-Path $srcRoot 'index-tts\\indextts\\infer_v2.py'
if (-not (Test-Path $pyFile)) {{ State '失败' 12 '源码解压后找不到 indextts/infer_v2.py'; exit 7 }}
Log 'src ready'"""


def _weights_block(pid: str, py: str, pdir: str) -> str:
    dler = os.path.join(bridge_dir(), "download_pack.py")
    if pid == "indextts2":
        return f"""State '下载权重' 40 '下载 IndexTTS2 主权重（约 3~4 GB，最慢的一步）'
& $py '{_ps(dler)}' indextts2 '{_ps(pdir)}'
if ($LASTEXITCODE -ne 0) {{ State '失败' 40 '主权重下载失败，看日志后重试（已下载的分片会复用）'; exit 8 }}
State '预载辅助模型' 85 '预下载 w2v-bert / MaskGCT / campplus / BigVGAN'
& $py '{_ps(dler)}' indextts2-aux '{_ps(pdir)}'
if ($LASTEXITCODE -ne 0) {{ State '失败' 85 '辅助模型下载失败'; exit 9 }}"""
    return f"""State '下载权重' 40 '下载 F5-TTS 权重（model_1250000.safetensors 1.35 GB）+ vocos 声码器'
& $py '{_ps(dler)}' f5tts '{_ps(pdir)}'
if ($LASTEXITCODE -ne 0) {{ State '失败' 40 'F5-TTS 权重下载失败，看日志后重试'; exit 8 }}"""


def install(pid: str) -> tuple:
    """后台开始安装（不阻塞界面）。返回 (ok, 文案)。"""
    if pid not in PACK_BY_ID:
        return False, "未知引擎包"
    if _install_running(pid):
        return False, "这个包已经在安装了，等它跑完"
    if not runtime_status()["ok"]:
        return False, "还没有共享底座（便携 Python + torch）：先点「① 安装共享底座」"
    os.makedirs(pack_dir(pid), exist_ok=True)
    script = os.path.join(pack_dir(pid), "install.ps1")
    try:
        with open(script, "w", encoding="utf-8-sig") as f:
            f.write(build_install_script(pid))
    except Exception as e:
        return False, f"写安装脚本失败：{e}"
    _write_state(pid, "启动中", 1, "准备安装")
    try:
        flags = subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP
    except Exception:
        flags = 0
    try:
        p = subprocess.Popen(["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", script],
                             creationflags=flags, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                             close_fds=True)
    except Exception as e:
        return False, f"启动安装进程失败：{e}"
    try:
        with open(_pid_file(pid), "w", encoding="utf-8") as f:
            f.write(str(p.pid))
        with open(os.path.join(pack_dir(pid), "install.log"), "a", encoding="utf-8") as f:
            f.write(f"[{time.strftime('%H:%M:%S')}] 安装进程 PID={p.pid}\n")
    except Exception:
        pass
    config.log(f"[引擎包] 开始安装 {pid}，PID={p.pid}，脚本={script}")
    return True, "已开始安装（界面会显示进度，慢的是下载权重那一步）"


def install_runtime() -> tuple:
    """安装/修复共享底座（便携 Python + CPU torch）。"""
    if _install_running("runtime"):
        return False, "底座已经在安装了"
    os.makedirs(runtime_dir(), exist_ok=True)
    script = os.path.join(runtime_dir(), "install_runtime.ps1")
    txt = f"""$ErrorActionPreference = 'Continue'
[Console]::OutputEncoding = [Text.Encoding]::UTF8
$rt  = '{_ps(runtime_dir())}'
$idx = '{_MIRROR_PYPI}'
$env:PIP_DISABLE_PIP_VERSION_CHECK = '1'
$env:PYTHONUTF8 = '1'
New-Item -ItemType Directory -Force -Path $rt | Out-Null
function Log($m) {{
    $line = '[' + (Get-Date).ToString('HH:mm:ss') + '] ' + $m
    Write-Host $line
    Add-Content -Path (Join-Path $rt 'install.log') -Value $line -Encoding UTF8
}}
function State($stage, $pct, $msg) {{
    @{{ stage = $stage; pct = [int]$pct; msg = $msg; updated = (Get-Date).ToString('s') }} |
        ConvertTo-Json | Set-Content -Path (Join-Path $rt 'state.json') -Encoding UTF8
    Log ("stage=$stage pct=$pct $msg")
}}
$py = Join-Path $rt 'python\\python.exe'
if (-not (Test-Path $py)) {{
    State '下载便携 Python' 5 '下载 python-build-standalone 3.11（约 41 MB）'
    $tgz = Join-Path $rt 'py311.tar.gz'
    $urls = @(
        'https://cdn.npmmirror.com/binaries/python-build-standalone/20241016/cpython-3.11.10+20241016-x86_64-pc-windows-msvc-install_only.tar.gz',
        'https://registry.npmmirror.com/-/binary/python-build-standalone/20241016/cpython-3.11.10+20241016-x86_64-pc-windows-msvc-install_only.tar.gz'
    )
    $ok = $false
    foreach ($u in $urls) {{
        if ($ok) {{ break }}
        Log ('try ' + $u)
        & curl.exe -sSL --noproxy '*' --retry 3 -o $tgz $u
        if ((Test-Path $tgz) -and ((Get-Item $tgz).Length -gt 30000000)) {{ $ok = $true }}
    }}
    if (-not $ok) {{ State '失败' 5 '便携 Python 下载失败'; exit 2 }}
    State '解压' 15 '解压便携 Python'
    & tar.exe -xzf $tgz -C $rt
    Remove-Item $tgz -ErrorAction SilentlyContinue
}}
if (-not (Test-Path $py)) {{ State '失败' 15 '解压后仍找不到 python.exe'; exit 3 }}
Log ((& $py -c "import sys;print(sys.version)") -join ' ')

State '安装 torch' 30 'pip 安装 numpy/scipy/soundfile（约 30 MB）'
& $py -m ensurepip --upgrade | Out-Null
& $py -m pip install --upgrade pip -i $idx --no-warn-script-location 2>&1 | Select-Object -Last 2 | ForEach-Object {{ Log $_ }}
& $py -m pip install --no-cache-dir -i $idx --no-warn-script-location numpy==1.26.4 scipy soundfile huggingface_hub 2>&1 |
    Select-Object -Last 3 | ForEach-Object {{ Log $_ }}

State '安装 torch' 55 'pip 安装 CPU 版 torch / torchaudio（约 250 MB，最慢的一步）'
& $py -m pip install --no-cache-dir -i $idx --no-warn-script-location torch==2.5.1 torchaudio==2.5.1 2>&1 |
    Select-Object -Last 3 | ForEach-Object {{ Log $_ }}

$tv = & $py -c "import torch,torchaudio;print('torch',torch.__version__,'audio',torchaudio.__version__,'cuda',torch.cuda.is_available())" 2>&1
Log ($tv -join ' ')
if (($tv -join ' ') -notmatch 'torch') {{ State '失败' 90 'torch 安装后仍无法 import'; exit 4 }}
@{{ installed_at = (Get-Date).ToString('s'); python = $py; torch = ($tv -join ' ') }} |
    ConvertTo-Json | Set-Content -Path (Join-Path $rt 'runtime.json') -Encoding UTF8
State '完成' 100 '共享底座就绪'
Log 'RUNTIME DONE'
"""
    try:
        with open(script, "w", encoding="utf-8-sig") as f:
            f.write(txt)
    except Exception as e:
        return False, f"写脚本失败：{e}"
    _write_state("runtime", "启动中", 1, "准备安装底座")
    try:
        flags = subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP
    except Exception:
        flags = 0
    try:
        p = subprocess.Popen(["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", script],
                             creationflags=flags, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, close_fds=True)
    except Exception as e:
        return False, f"启动失败：{e}"
    try:
        with open(_pid_file("runtime"), "w", encoding="utf-8") as f:
            f.write(str(p.pid))
    except Exception:
        pass
    config.log(f"[引擎包] 开始安装共享底座，PID={p.pid}")
    return True, "已开始安装共享底座（约 300 MB，几分钟）"


def runtime_state() -> dict:
    st = runtime_status()
    p = os.path.join(runtime_dir(), "state.json")
    d = {"stage": "未安装", "pct": 0, "msg": "", "busy": _install_running("runtime")}
    if os.path.exists(p):
        try:
            with open(p, "r", encoding="utf-8") as f:
                d.update(json.load(f))
        except Exception:
            pass
    d.update({"ok": st["ok"], "mb": st["mb"], "torch": st["torch"]})
    return d


# ---------------- 子进程桥 ----------------
class _Audio(object):
    __slots__ = ("samples", "sample_rate")

    def __init__(self, samples, sample_rate):
        self.samples = samples
        self.sample_rate = int(sample_rate)


class BridgeTTS(object):
    """鸭子类型适配器：给 emotion.synthesize_script 当「模型对象」用。

    只实现 engine.synthesize 需要的那一点接口：
        .generate(text, sid=0, speed=1.0, callback=fn) -> 对象(.samples/.sample_rate)
    另外通过 set_segment() 把「本句情绪」传给子进程，走模型原生情绪参数。
    """
    native_emotion = True
    emo_ref_lookup = None

    def __init__(self, pid: str, ref_wav: str = "", ref_text: str = "", threads: int = 0):
        self.pid = pid
        self.ref_wav = ref_wav or ""
        self.ref_text = ref_text or ""
        self.threads = int(threads or 0)
        self.seg = None
        self.strength = 1.0
        self.proc = None
        self.sr = 0
        self.load_sec = 0.0
        self.last_err = ""
        self._buf = b""
        self._id = 0
        self._lock = threading.Lock()
        self._tmp = tempfile.mkdtemp(prefix=f"ttslab_{pid}_")

    # ---- 与 emotion.py 的钩子 ----
    def set_segment(self, seg=None, strength: float = 1.0, params: dict = None, neutral: bool = False):
        self.seg = None if neutral else seg
        self.strength = float(strength if not neutral else 0.0)
        self._neutral = bool(neutral)

    def set_ref(self, wav: str, text: str = ""):
        self.ref_wav = wav or ""
        if text:
            self.ref_text = text

    def set_emo_ref_lookup(self, fn):
        """注入「情绪 key → (情绪参考音路径, 参考文本)」的查表函数（主进程有参考音库）。"""
        self.emo_ref_lookup = fn

    # ---- 子进程 ----
    def _spawn(self):
        py = runtime_py()
        if not os.path.exists(py):
            raise RuntimeError("共享底座没装好（缺便携 Python），请先在情绪页签装底座")
        worker = os.path.join(bridge_dir(), "worker.py")
        if not os.path.exists(worker):
            raise RuntimeError(f"找不到子进程脚本：{worker}")
        env = dict(os.environ)
        env["PYTHONUTF8"] = "1"
        env["PYTHONIOENCODING"] = "utf-8"
        env["HF_ENDPOINT"] = _MIRROR_HF
        env["HF_HUB_DISABLE_XET"] = "1"
        env["OMP_NUM_THREADS"] = str(max(1, self.threads or 2))
        env["TOKENIZERS_PARALLELISM"] = "false"
        flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
        config.log(f"[引擎包] 启动 worker：{py} {self.pid}")
        self.proc = subprocess.Popen([py, worker, "--pack", self.pid, "--pack-dir", pack_dir(self.pid),
                                      "--threads", str(max(1, self.threads or 2))],
                                     stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                     creationflags=flags, env=env, bufsize=0)
        t0 = time.time()
        ev = self._read_event(timeout=3600)
        if ev.get("event") == "error":
            raise RuntimeError("引擎包启动失败：" + str(ev.get("msg", "")))
        if ev.get("event") != "ready":
            raise RuntimeError(f"引擎包没有正常就绪：{ev}")
        self.sr = int(ev.get("sr") or 0)
        self.load_sec = time.time() - t0
        config.log(f"[引擎包] {self.pid} 就绪：sr={self.sr} 加载 {self.load_sec:.1f}s")

    def _read_event(self, timeout: float = 3600) -> dict:
        """读一行 JSON 事件（worker 所有输出都是 JSON Lines，包括日志）。"""
        end = time.time() + timeout
        while True:
            nl = self._buf.find(b"\n")
            if nl >= 0:
                line, self._buf = self._buf[:nl], self._buf[nl + 1:]
                line = line.strip()
                if not line:
                    continue
                try:
                    ev = json.loads(line.decode("utf-8", "replace"))
                except Exception:
                    continue
                if ev.get("event") == "log":
                    config.log(f"[worker/{self.pid}] {ev.get('msg', '')}")
                    continue
                return ev
            if time.time() > end:
                raise RuntimeError("引擎包响应超时")
            if self.proc is None or self.proc.poll() is not None:
                tail = self._buf.decode("utf-8", "replace")[-400:]
                raise RuntimeError(f"引擎包进程退出了（exit={getattr(self.proc, 'returncode', '?')}）{tail}")
            chunk = self.proc.stdout.read(1)
            if chunk:
                self._buf += chunk

    def _send(self, obj: dict):
        data = (json.dumps(obj, ensure_ascii=False) + "\n").encode("utf-8")
        self.proc.stdin.write(data)
        self.proc.stdin.flush()

    def _emotion_payload(self) -> dict:
        if self.seg is None or self.strength <= 0.001:
            return {"mode": "none"}
        from . import emotion as emo_mod
        key = (self.seg.get("emotion") or "neutral")
        e = emo_mod.EMOTIONS.get(key, emo_mod.EMOTIONS["neutral"])
        inten = float(self.seg.get("intensity", 0.7) or 0.7)
        alpha = max(0.0, min(1.2, 0.35 + 0.9 * inten * self.strength))
        vec = [round(float(v) * min(1.0, inten * self.strength), 3) for v in e["idx_vec"]]
        zh = any("\u4e00" <= ch <= "\u9fff" for ch in (self.seg.get("text") or ""))
        instruct = e.get("instruct") if zh or not e.get("instruct_en") else e.get("instruct_en")
        base = {"key": key, "alpha": round(alpha, 3), "vector": vec, "instruct": instruct or "",
                "intensity": round(inten, 3), "strength": round(self.strength, 3)}
        pack = PACK_BY_ID.get(self.pid) or {}
        modes = pack.get("emotion_modes") or []
        # 情绪参考音路线（F5-TTS / IndexTTS2 的 emo_audio_prompt）：换同说话人的另一段情绪参考音
        if "audio" in modes and getattr(self, "emo_ref_lookup", None):
            try:
                path, text = self.emo_ref_lookup(key) or ("", "")
            except Exception:
                path, text = "", ""
            if path and os.path.exists(path):
                base.update({"mode": "audio", "audio": path, "audio_text": text})
                return base
        # 情绪向量路线（IndexTTS2 emo_vector）
        base["mode"] = "vector"
        return base

    def generate(self, text: str, sid: int = 0, speed: float = 1.0, callback=None):
        with self._lock:
            if self.proc is None or self.proc.poll() is not None:
                self._spawn()
            self._id += 1
            rid = self._id
            out = os.path.join(self._tmp, f"req_{rid}.wav")
            req = {"id": rid, "action": "tts", "text": text, "speed": float(speed), "sid": int(sid),
                   "ref_wav": self.ref_wav, "ref_text": self.ref_text, "out": out,
                   "emotion": self._emotion_payload()}
            self._send(req)
            while True:
                ev = self._read_event(timeout=7200)
                if ev.get("id") not in (None, rid):
                    continue
                if ev.get("event") == "progress":
                    if callback:
                        callback(float(ev.get("pct", 0.0)))
                    continue
                if ev.get("event") == "error":
                    self.last_err = str(ev.get("msg", ""))
                    raise RuntimeError(self.last_err)
                if ev.get("event") == "done":
                    samples, sr = _load_wav(ev.get("wav") or out)
                    self.sr = sr
                    if callback:
                        callback(1.0)
                    return _Audio(samples, sr)

    def close(self):
        try:
            if self.proc and self.proc.poll() is None:
                try:
                    self._send({"action": "quit"})
                except Exception:
                    pass
                try:
                    self.proc.wait(timeout=6)
                except Exception:
                    self.proc.kill()
        except Exception:
            pass
        self.proc = None


def _load_wav(path: str):
    import wave
    import numpy as np
    with wave.open(path, "rb") as w:
        sr = w.getframerate()
        n = w.getnframes()
        raw = w.readframes(n)
        ch = w.getnchannels()
        sw = w.getsampwidth()
    if sw == 2:
        x = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
    elif sw == 4:
        x = np.frombuffer(raw, dtype=np.int32).astype(np.float32) / 2147483648.0
    else:
        x = np.frombuffer(raw, dtype=np.uint8).astype(np.float32)
        x = (x - 128.0) / 128.0
    if ch > 1:
        x = x.reshape(-1, ch).mean(axis=1)
    return x, sr


def get_adapter(pid: str, ref_wav: str = "", ref_text: str = "", threads: int = 0) -> BridgeTTS:
    """取（或复用）该包的常驻适配器。"""
    key = (pid, ref_wav)
    with _LOCK:
        a = _ADAPTERS.get(key)
        if a is not None and a.proc is not None and a.proc.poll() is None:
            a.set_ref(ref_wav, ref_text)
            return a
        a = BridgeTTS(pid, ref_wav=ref_wav, ref_text=ref_text, threads=threads)
        _ADAPTERS[key] = a
        return a


def stop_all():
    with _LOCK:
        for a in list(_ADAPTERS.values()):
            try:
                a.close()
            except Exception:
                pass
        _ADAPTERS.clear()


def check_ready(pid: str) -> tuple:
    """真正可用性检查（不加载模型）：python 能 import 依赖、权重文件在。"""
    st = state(pid)
    if not st["runtime"]:
        return False, "共享底座没装好"
    if not st["installed"]:
        return False, "这个引擎包还没装（点「下载并安装」）"
    py = runtime_py()
    script = os.path.join(bridge_dir(), "check_pack.py")
    if not os.path.exists(script):
        return True, "(跳过自检)"
    try:
        out = subprocess.run([py, script, "--pack", pid, "--pack-dir", pack_dir(pid)],
                             capture_output=True, text=True, timeout=300, encoding="utf-8", errors="replace",
                             creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
    except Exception as e:
        return False, f"自检命令失败：{e}"
    txt = (out.stdout or "") + (out.stderr or "")
    return out.returncode == 0, txt.strip()[-600:]


def model_list(settings: dict = None) -> list:
    """给情绪页「试听模型」下拉用的引擎包条目（跟 sherpa 模型同构，方便复用 UI 逻辑）。"""
    rows = []
    for p in PACKS:
        st = state(p["id"])
        rows.append({
            "name": f"【引擎包·{p['tier']} 档】{p['name']}  {badge(p['id'])}",
            "dir": pack_dir(p["id"]),
            "spec": {"type": "pack:" + p["id"], "pack_id": p["id"], "lang": "zh", "langs": p["langs"],
                     "tier": p["tier"], "pack": p},
            "pack_state": st,
        })
    return rows


# ---------------- 情绪引擎实测榜（只有真实合成出声才进榜） ----------------
def bench_path() -> str:
    return os.path.join(config.app_root(), "data", "emotion_bench.json")


def bench_load() -> list:
    try:
        with open(bench_path(), "r", encoding="utf-8") as f:
            d = json.load(f)
        if isinstance(d, dict):
            d = d.get("rows", [])
        return [r for r in d if isinstance(r, dict)]
    except Exception:
        return []


def bench_save(rows: list):
    try:
        os.makedirs(os.path.dirname(bench_path()), exist_ok=True)
        with open(bench_path(), "w", encoding="utf-8") as f:
            json.dump({"rows": rows}, f, ensure_ascii=False, indent=1)
    except Exception:
        pass


def bench_add(row: dict) -> list:
    rows = bench_load()
    rows.append(row)
    bench_save(rows)
    return rows


def mark_checked(pid: str, note: str = "") -> bool:
    """真实下载 + 成功试听出声后，给这个包盖「通过检验」的章。"""
    p = os.path.join(pack_dir(pid), "installed.json")
    try:
        d = {}
        if os.path.exists(p):
            with open(p, "r", encoding="utf-8") as f:
                d = json.load(f)
        d["checked"] = True
        d["checked_at"] = time.strftime("%Y-%m-%d %H:%M:%S")
        d["checked_note"] = note
        with open(p, "w", encoding="utf-8") as f:
            json.dump(d, f, ensure_ascii=False, indent=1)
        return True
    except Exception:
        return False


def bench_rank(pid: str = "") -> list:
    """按 RTF 从快到慢排（同包内），并标出「已过检验 / 未过检验」。"""
    rows = bench_load()
    if pid:
        rows = [r for r in rows if r.get("pack") == pid]
    return sorted(rows, key=lambda r: float(r.get("rtf") or 99.0))
