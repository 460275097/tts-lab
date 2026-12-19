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
    # ---- v1.5.0 新增：A 档纯 ONNX 新结构（Kitten / Supertonic / Pocket / MeloTTS ONNX）----
    "hf-en-kitten-nano-int8": dict(level="builtin", runtime="软件内置 sherpa-onnx 2.0.2（Kitten 结构）",
                                   deps="无（首次试听自动释放 exe 内置英文词典）", vram="0", disk="28 MB",
                                   note="24 kHz、8 音色，int8 量化；A 档纯 ONNX"),
    "hf-en-kitten-micro": dict(level="builtin", runtime="软件内置 sherpa-onnx 2.0.2（Kitten 结构）",
                               deps="无（自动释放 exe 内置英文词典）", vram="0", disk="45 MB",
                               note="24 kHz、8 音色；Kitten 中档"),
    "hf-en-kitten-mini": dict(level="builtin", runtime="软件内置 sherpa-onnx 2.0.2（Kitten 结构）",
                              deps="无（自动释放 exe 内置英文词典）", vram="0", disk="82 MB",
                              note="24 kHz、8 音色；Kitten 最大档"),
    "hf-en-supertonic-int8": dict(level="builtin", runtime="软件内置 sherpa-onnx 2.0.2（Supertonic 结构）",
                                  deps="无（6 个 ONNX 分片 + voice.bin 模型自带）", vram="0", disk="96 MB",
                                  note="44.1 kHz、10 音色；英文/多语，CPU 很快"),
    "hf-en-supertonic3-int8": dict(level="builtin", runtime="软件内置 sherpa-onnx 2.0.2（Supertonic 结构）",
                                   deps="无（6 个 ONNX 分片 + voice.bin 模型自带）", vram="0", disk="145 MB",
                                   note="44.1 kHz、10 音色；Supertonic 3 新版"),
    "hf-en-pocket-int8": dict(level="builtin", runtime="软件内置 sherpa-onnx 2.0.2（Pocket 结构）",
                              deps="无（软件内置参考音 app/assets/refs/pocket_en_ref.wav）", vram="0", disk="198 MB",
                              note="24 kHz，克隆式：自动带内置参考音；只读英文"),
    "hf-mix-melo-onnx-zh": dict(level="builtin", runtime="软件内置 sherpa-onnx 2.0.2（VITS/Melo 导出）",
                                deps="无（仓库自带 lexicon.txt + tokens.txt）", vram="0", disk="177 MB",
                                note="44.1 kHz，中文 + 英文混读；只下 zh 子目录"),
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
                       vram="0", disk="145 MB", note="单音色，语速偏慢"),
    "hf-eula": dict(level="builtin", runtime="软件内置 sherpa-onnx", deps="无",
                    vram="0", disk="145 MB", note="播音腔重"),
    "hf-zhll": dict(level="builtin", runtime="软件内置 sherpa-onnx", deps="无",
                    vram="0", disk="136 MB", note="16 kHz 上限"),
    "hf-aishell3": dict(level="builtin", runtime="软件内置 sherpa-onnx", deps="无",
                        vram="0", disk="344 MB（int8 40 MB）", note="174 说话人，录音棚语料"),
    "hf-kokoro": dict(level="builtin", runtime="软件内置 sherpa-onnx", deps="无（模型自带 espeak-ng-data）",
                      vram="0", disk="401 MB", note="英文 / 中文多语种，中文多音字错读偏多"),
    "hf-melo": dict(level="builtin", runtime="软件内置 sherpa-onnx", deps="无（模型自带 lexicon.txt）",
                    vram="0", disk="245 MB（int8 53 MB）", note="44.1 kHz，中英混读"),
    # ---- 英文 ONNX ----
    "hf-en-amy": dict(level="builtin", runtime="软件内置 sherpa-onnx", deps="无（自带 espeak-ng-data，缺了自动用 exe 内置）",
                      vram="0", disk="81 MB", note="16 kHz，英文 low 档女声"),
    "hf-en-lessac": dict(level="builtin", runtime="软件内置 sherpa-onnx", deps="无（自带 espeak-ng-data）",
                         vram="0", disk="81 MB", note="22.05 kHz，英文 medium 女声"),
    "hf-en-ryan": dict(level="builtin", runtime="软件内置 sherpa-onnx", deps="无（自带 espeak-ng-data）",
                       vram="0", disk="81 MB", note="16 kHz，英文 low 档男声，非商用"),
    "hf-en-alba": dict(level="builtin", runtime="软件内置 sherpa-onnx", deps="无（自带 espeak-ng-data）",
                       vram="0", disk="81 MB", note="22.05 kHz，英式女声"),
    "hf-en-libritts": dict(level="builtin", runtime="软件内置 sherpa-onnx", deps="无（自带 espeak-ng-data）",
                           vram="0", disk="97 MB", note="22.05 kHz，904 说话人"),
    "hf-en-matcha": dict(level="builtin", runtime="软件内置 sherpa-onnx", deps="无（声码器自动补齐，与中文 Matcha 共用）",
                         vram="0", disk="92 MB + 声码器 54 MB", note="英文 LJSpeech 单人女声"),
    "hf-en-melo": dict(level="builtin", runtime="软件内置 sherpa-onnx", deps="无（模型自带 lexicon.txt）",
                       vram="0", disk="175 MB", note="44.1 kHz，英文 5 女声"),
    # ---- 英文 ONNX（v1.4.3 新增：全部真实下载并合成验证过能出声）----
    "hf-en-inflect-nano": dict(level="builtin", runtime="软件内置 sherpa-onnx", deps="无（首次试听自动释放内置英文词典）",
                               vram="0", disk="16 MB", note="Inflect 3.96M 蒸馏，24 kHz 男声，Apache-2.0"),
    "hf-en-inflect-micro": dict(level="builtin", runtime="软件内置 sherpa-onnx", deps="无（首次试听自动释放内置英文词典）",
                                vram="0", disk="38 MB", note="Inflect 9.36M 蒸馏，24 kHz 男声，Apache-2.0"),
    "hf-en-amy-medium": dict(level="builtin", runtime="软件内置 sherpa-onnx", deps="无（自带 espeak-ng-data，缺了自动用 exe 内置）",
                             vram="0", disk="63 MB", note="22.05 kHz，amy medium 女声"),
    "hf-en-ryan-medium": dict(level="builtin", runtime="软件内置 sherpa-onnx", deps="无（自带 espeak-ng-data）",
                              vram="0", disk="63 MB", note="22.05 kHz，ryan medium 男声（非商用条款）"),
    "hf-en-lessac-high": dict(level="builtin", runtime="软件内置 sherpa-onnx", deps="无（自带 espeak-ng-data）",
                              vram="0", disk="114 MB", note="22.05 kHz，lessac high 女声"),
    "hf-en-danny-low": dict(level="builtin", runtime="软件内置 sherpa-onnx", deps="无（自带 espeak-ng-data）",
                            vram="0", disk="63 MB", note="16 kHz，danny low 男声"),
    "hf-en-kathleen-low": dict(level="builtin", runtime="软件内置 sherpa-onnx", deps="无（自带 espeak-ng-data）",
                               vram="0", disk="63 MB", note="16 kHz，kathleen low 女声"),
    "hf-en-hfc-female": dict(level="builtin", runtime="软件内置 sherpa-onnx", deps="无（自带 espeak-ng-data）",
                             vram="0", disk="63 MB", note="22.05 kHz，hfc_female medium 女声"),
    "hf-en-glados": dict(level="builtin", runtime="软件内置 sherpa-onnx", deps="无（自带 espeak-ng-data）",
                         vram="0", disk="114 MB", note="22.05 kHz，GLaDOS 机械女声，high 档偏慢"),
    "hf-en-ljspeech-high": dict(level="builtin", runtime="软件内置 sherpa-onnx", deps="无（自带 espeak-ng-data）",
                                vram="0", disk="114 MB", note="22.05 kHz，LJSpeech high 女声"),
    "hf-en-alan": dict(level="builtin", runtime="软件内置 sherpa-onnx", deps="无（自带 espeak-ng-data）",
                       vram="0", disk="63 MB", note="22.05 kHz，英音男声"),
    "hf-en-jenny": dict(level="builtin", runtime="软件内置 sherpa-onnx", deps="无（自带 espeak-ng-data）",
                        vram="0", disk="63 MB", note="22.05 kHz，英音女声"),
    "hf-en-cori": dict(level="builtin", runtime="软件内置 sherpa-onnx", deps="无（自带 espeak-ng-data）",
                       vram="0", disk="114 MB", note="22.05 kHz，英音 high 女声，偏慢"),
    "hf-en-vctk": dict(level="builtin", runtime="软件内置 sherpa-onnx", deps="无（自带 espeak-ng-data）",
                       vram="0", disk="82 MB", note="22.05 kHz，109 个英式说话人"),
    "hf-en-arctic": dict(level="builtin", runtime="软件内置 sherpa-onnx", deps="无（自带 espeak-ng-data）",
                         vram="0", disk="82 MB", note="22.05 kHz，18 个说话人"),
    "hf-en-coqui-ljspeech": dict(level="builtin", runtime="软件内置 sherpa-onnx", deps="无（自带 espeak-ng-data）",
                                 vram="0", disk="114 MB", note="22.05 kHz，Coqui VITS 单人女声"),
    "hf-en-coqui-vctk": dict(level="builtin", runtime="软件内置 sherpa-onnx", deps="无（自带 espeak-ng-data）",
                             vram="0", disk="122 MB", note="22.05 kHz，109 个说话人"),
    "hf-mix-matcha-zhen": dict(level="builtin", runtime="软件内置 sherpa-onnx", deps="无（自动下载 16 kHz 声码器 54 MB）",
                               vram="0", disk="131 MB", note="中英混读，16 kHz；英文词表小，部分英文词会丢"),
    "hf-mix-kokoro-v11-int8": dict(level="builtin", runtime="软件内置 sherpa-onnx", deps="无（模型自带 espeak-ng-data 与词典）",
                                   vram="0", disk="197 MB", note="103 音色，24 kHz，int8；CPU 偏慢"),
    # ---- 英文 GitHub 工程 ----
    "gh-coqui": dict(level="export", runtime="Python 3.9–3.11 + PyTorch 2.x（或 pip 包 TTS）",
                     deps="torch、torchaudio、transformers、coqpit", vram="0（CPU 可跑；XTTS 建议 ≥4 GB）",
                     disk="0.1–1.8 GB", note="VITS 可导 ONNX 进本软件；XTTS 权重非商用"),
    "gh-piper": dict(level="builtin", runtime="C++ 单文件可执行 / Python piper-tts（本软件直接吃其 ONNX）",
                     deps="无（ONNX 版只需 onnxruntime）", vram="0", disk="60–80 MB", note="树莓派 4 也能实时"),
    "gh-piper1": dict(level="builtin", runtime="pip install piper-tts（Python 3.9+）或下 ONNX 直跑",
                      deps="onnxruntime、espeak-ng-data（权重自带）", vram="0", disk="60–80 MB",
                      note="GPL-3.0，商用前看许可"),
    "gh-styletts2": dict(level="export", runtime="Python 3.10 + PyTorch 2.x",
                         deps="torch、transformers、munch、torchaudio", vram="≥2 GB（推理）", disk="0.5 GB",
                         note="要导 ONNX；三端直接用 Kokoro 更省事"),
    "gh-vits": dict(level="export", runtime="Python 3.8+ + PyTorch 1.13+",
                    deps="torch、torchaudio、librosa、matplotlib", vram="≥4 GB（训练）", disk="0.2 GB",
                    note="原版研究代码，无现成 ONNX"),
    # ---- 2026-12 补充：英文 / 多语种新项目 ----
    "gh-chatterbox": dict(level="gpu", runtime="Python 3.10+ + PyTorch 2.x（CPU/MPS 可跑但慢）",
                          deps="torch、torchaudio、transformers、s3tokenizer、resemble-perth",
                          vram="≥6 GB（推荐）", disk="约 1–3 GB", note="输出带 PerTh 隐形水印；英文/多语克隆"),
    "gh-kitten": dict(level="export", runtime="Python 3.10+ + onnxruntime（官方直接发 ONNX）",
                      deps="onnxruntime、phonemizer / misaki（英文音素化）", vram="0", disk="25–80 MB",
                      note="只英文；包格式与本软件现有装配不同，需适配后才能直跑"),
    "gh-vibevoice": dict(level="gpu", runtime="Python 3.10+ + PyTorch + CUDA 12",
                         deps="torch、transformers、diffusers、flash-attn（可选）", vram="≥16 GB（1.5B 可 8 GB 起）",
                         disk="5.4 GB 起", note="长音频/多人播客，CPU 基本不可用"),
    "gh-voxcpm": dict(level="gpu", runtime="Python 3.10+ + PyTorch 2.5 + CUDA 12",
                      deps="torch、transformers、MiniCPM-4、vllm（可选流式）", vram="≈8 GB", disk="约 5 GB",
                      note="30 语种 + 9 中文方言，48 kHz"),
    "gh-qwen3tts": dict(level="gpu", runtime="Python 3.10+ + PyTorch + CUDA（或 vLLM）",
                        deps="torch、transformers、qwen3-tts 相关包", vram="≥8 GB", disk="1.5–4 GB",
                        note="0.6B / 1.7B，10 语种，流式低延迟"),
    "gh-dia": dict(level="gpu", runtime="Python 3.10+ + PyTorch + CUDA",
                   deps="torch、transformers、soundfile", vram="≥10 GB", disk="3.4 GB",
                   note="英文双人对话，带情绪/笑声标签"),
    "gh-orpheus": dict(level="gpu", runtime="Python 3.10+ + PyTorch + CUDA",
                       deps="torch、transformers（Llama-3.2-3B）、snac", vram="≥8 GB", disk="3 GB",
                       note="英文拟人朗读，情绪标签"),
}

DEFAULT = dict(level="export", runtime="需自行确认", deps="需自行确认", vram="—", disk="—", note="")


def _finish(info: dict) -> dict:
    lv = LEVELS.get(info["level"], LEVELS["export"])
    info["label"] = lv["label"]
    info["short"] = lv["short"]
    info["color"] = lv["color"]
    info["level_desc"] = lv["desc"]
    return info


def of(entry_id: str) -> dict:
    info = dict(DEFAULT)
    info.update(ENV.get(entry_id, {}))
    return _finish(info)


GENERIC_ONNX = dict(level="builtin", runtime="软件内置 sherpa-onnx（已验证含 ONNX 权重）", deps="无",
                    vram="0", disk="—", note="不在内置档案里的模型：能识别出 ONNX 权重即开箱即用")


def of_runtime(entry_id: str, has_onnx: bool = False) -> dict:
    """模型环境判定：档案里有就按档案；没有但已识别出 ONNX 权重的，一律算「开箱即用」。"""
    if entry_id and entry_id in ENV:
        return of(entry_id)
    if has_onnx:
        info = dict(DEFAULT)
        info.update(GENERIC_ONNX)
        return _finish(info)
    return of(entry_id or "")


def badge(entry_id: str) -> str:
    """给表格用的一列：开箱即用 / 需转 ONNX / 需显卡环境"""
    return of(entry_id)["label"]
