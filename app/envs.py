"""环境要求标签：选模型前先看清「要不要配环境」。

三档：
  builtin —— ONNX 权重 + 软件自带 sherpa-onnx 运行时，双击就能跑
  export  —— PyTorch 权重，需自己转成 ONNX（社区有导出件则可直接用）
  gpu     —— 依赖 PyTorch + CUDA，只能在自己的显卡机器上跑
"""

LEVELS = {
    "builtin": {
        "label": "开箱即用",
        "short": "免安装",
        "color": "#15803d",
        "desc": "ONNX 权重 + 软件内置 sherpa-onnx 运行时。不用装 Python、不用改配置，下载完点试听就出声。",
    },
    "export": {
        "label": "需转 ONNX",
        "short": "需转换",
        "color": "#b45309",
        "desc": "官方发的是 PyTorch 权重，本软件只吃 ONNX。得用官方脚本导出（或找社区已导出的 onnx 分支）才能试听；推理本身仍可纯 CPU。",
    },
    "gpu": {
        "label": "需显卡环境",
        "short": "需 GPU",
        "color": "#b91c1c",
        "desc": "依赖 PyTorch + CUDA，模型动辄 1～3 GB，只在带独立显卡的机器上跑得动，装进本软件没有意义，只能自己另建环境。",
    },
}

# 每个仓库的具体环境清单
ENV = {
    # ---- GitHub 工程 ----
    "gh-gpt-sovits": dict(level="gpu", runtime="Python 3.10 + PyTorch 2.x + CUDA 12",
                          deps="torch、torchaudio、ffmpeg、funasr、numpy<2",
                          vram="≥6 GB（推理）", disk="3.0 GB", note="还需参考音频做少样本克隆"),
    "gh-chattts": dict(level="gpu", runtime="Python 3.9+ + PyTorch 2.x",
                       deps="torch、torchaudio、transformers、nemo_text_processing",
                       vram="≥4 GB", disk="1.1 GB", note="CPU 也能跑但一句要等几十秒"),
    "gh-fish": dict(level="gpu", runtime="Python 3.10+ + PyTorch 2.4 + CUDA 12.1",
                    deps="torch、torchaudio、transformers、hydra-core、einx",
                    vram="≥8 GB", disk="1.5 GB", note="官方推荐 4090 级显卡"),
    "gh-index": dict(level="gpu", runtime="Python 3.10 + PyTorch 2.x + CUDA",
                     deps="torch、transformers、bigvgan、munch、safetensors",
                     vram="≥8 GB", disk="2.0 GB（带判别器 5.6 GB）", note="多模型串联，显存吃得比体积大"),
    "gh-cosyvoice": dict(level="gpu", runtime="Python 3.10 + PyTorch 2.x + CUDA 12",
                         deps="torch、torchaudio、onnxruntime-gpu、transformers、matcha-tts",
                         vram="≥8 GB", disk="2.0 GB（整仓 4.9 GB）", note="官方给了 FastAPI 服务脚本"),
    "gh-sherpa": dict(level="builtin", runtime="本软件已内置（pip 包 / C++ / AAR / WASM）",
                      deps="无（Python 包仅需 sherpa-onnx 一个）", vram="0", disk="30 MB",
                      note="它就是本软件的推理内核，本身不含模型，模型另下"),
    "gh-f5": dict(level="gpu", runtime="Python 3.10 + PyTorch 2.x + CUDA",
                  deps="torch、torchaudio、transformers、ema-pytorch、vocos",
                  vram="≥8 GB", disk="1.35 GB", note="权重多为 CC-BY-NC，商用前必查"),
    "gh-paddle": dict(level="export", runtime="Python 3.8–3.10 + PaddlePaddle 2.6",
                      deps="paddlepaddle、paddlespeech、paddle2onnx（导出用）",
                      vram="0（CPU 可跑）", disk="0.2–0.3 GB", note="导出 ONNX 后可进本软件；音色偏播音腔"),
    "gh-spark": dict(level="gpu", runtime="Python 3.10 + PyTorch 2.x + CUDA",
                     deps="torch、transformers（Qwen2.5-0.5B）、einops",
                     vram="≥8 GB", disk="2.7 GB", note="0.5B LLM，CPU 基本不可用"),
    "gh-kokoro": dict(level="export", runtime="Python 3.10 + PyTorch（或直接下 ONNX 版）",
                      deps="torch、misaki、phonemizer；ONNX 版只需 onnxruntime",
                      vram="0", disk="327 MB（int8 ONNX 约 80 MB）", note="有现成 ONNX 与 kokoro-js，三端都能落地"),
    "gh-bertvits2": dict(level="export", runtime="Python 3.10 + PyTorch 2.x",
                         deps="torch、transformers（中文 BERT）、jieba、cn2an",
                         vram="≥4 GB", disk="0.5 GB", note="AGPL，社区有 ONNX 导出件"),
    "gh-emoti": dict(level="export", runtime="Python 3.9+ + PyTorch 2.x",
                     deps="torch、torchaudio、transformers、nltk、pypinyin",
                     vram="≥4 GB", disk="1.0 GB", note="FastSpeech2 结构，可导 ONNX"),
    "gh-melo": dict(level="export", runtime="Python 3.9+ + PyTorch 2.x",
                    deps="torch、torchaudio、mecab-python3、unidic-lite、jieba",
                    vram="0（CPU 可跑）", disk="208 MB", note="有 ONNX 导出脚本"),
    "gh-mega": dict(level="gpu", runtime="Python 3.10 + PyTorch 2.x + CUDA",
                    deps="torch、torchaudio、transformers、diffusers",
                    vram="≥8 GB", disk="1.5 GB", note="扩散采样，步数越多越慢"),

    # ---- HF 可直接跑的 ONNX ----
    "hf-huayan": dict(level="builtin", runtime="软件内置 sherpa-onnx", deps="无",
                      vram="0", disk="21 MB", note="16 kHz，词表缺 240 个字的音素，实测会吞字"),
    "hf-xiaoya": dict(level="builtin", runtime="软件内置 sherpa-onnx", deps="无",
                      vram="0", disk="21 MB", note="int8 量化，x86 上不一定比 fp32 快"),
    "hf-chaowen": dict(level="builtin", runtime="软件内置 sherpa-onnx", deps="无",
                       vram="0", disk="66 MB", note="男声"),
    "hf-matcha": dict(level="builtin", runtime="软件内置 sherpa-onnx", deps="无（声码器自动下载 54 MB）",
                      vram="0", disk="146 MB", note="需独立声码器，软件首次使用自动补齐"),
    "hf-fanchen": dict(level="builtin", runtime="软件内置 sherpa-onnx", deps="无",
                       vram="0", disk="138 MB", note="187 个说话人，音色质量参差"),
    "hf-theresa": dict(level="builtin", runtime="软件内置 sherpa-onnx", deps="无",
                       vram="0", disk="139 MB", note="单音色，语速偏慢"),
    "hf-eula": dict(level="builtin", runtime="软件内置 sherpa-onnx", deps="无",
                    vram="0", disk="139 MB", note="播音腔重"),
    "hf-zhll": dict(level="builtin", runtime="软件内置 sherpa-onnx", deps="无",
                    vram="0", disk="136 MB", note="16 kHz 上限"),
    "hf-aishell3": dict(level="builtin", runtime="软件内置 sherpa-onnx", deps="无",
                        vram="0", disk="344 MB（int8 40 MB）", note="174 说话人，录音棚语料"),
    "hf-kokoro": dict(level="builtin", runtime="软件内置 sherpa-onnx", deps="无",
                      vram="0", disk="401 MB", note="多语种，中文多音字错读偏多"),
    "hf-melo": dict(level="builtin", runtime="软件内置 sherpa-onnx", deps="无",
                    vram="0", disk="245 MB（int8 53 MB）", note="44.1 kHz，中英混读"),
}

DEFAULT = dict(level="export", runtime="需自行确认", deps="需自行确认", vram="—", disk="—", note="")


def of(entry_id: str) -> dict:
    info = dict(DEFAULT)
    info.update(ENV.get(entry_id, {}))
    lv = LEVELS.get(info["level"], LEVELS["export"])
    info["label"] = lv["label"]
    info["short"] = lv["short"]
    info["color"] = lv["color"]
    info["level_desc"] = lv["desc"]
    return info


def badge(entry_id: str) -> str:
    """给表格用的一列：开箱即用 / 需转 ONNX / 需显卡环境"""
    return of(entry_id)["label"]
