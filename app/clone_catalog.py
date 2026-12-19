"""克隆 / 声音复刻模型目录（v1.6.0）。

分两块，互不混淆：
  1）DOWNLOADABLE：本软件（sherpa-onnx 2.0.2）下载后就能出声的克隆模型（ZipVoice 4 档 + Pocket TTS 2 档），
     带分类标识：[克隆·混合] 紫色 = 中英混读，[克隆·英] 蓝色 = 只读英文；
  2）ARCHIVE_ONLY：网上很火、但 sherpa-onnx 跑不了（PyTorch / 需显卡 / 社区 ONNX 体积过大）的克隆模型，
     「仅档案·听不了」，只在克隆调研榜与说明里展示，不提供下载。

参考音要求：ZipVoice 必须同时提供「参考音频 wav + 这段音频的逐字文本」；
Pocket TTS 只要参考音频，不需要文本（软件已内置英文参考音，下载完直接能听）。
"""
import os

GH_TTS = "https://github.com/k2-fsa/sherpa-onnx/releases/download/tts-models/"
GH_VOC = "https://github.com/k2-fsa/sherpa-onnx/releases/download/vocoder-models/"
ZIPVOICE_SHARED = {"vocos_24khz.onnx": GH_VOC + "vocos_24khz.onnx",
                   "lexicon-en-us.txt": GH_TTS + "lexicon-en-us.txt"}
VOCODER_MB = 51.6
EN_LEX_MB = 6.0

TAG = {"mix": "[克隆·混合]", "zh": "[克隆·中]", "en": "[克隆·英]"}
LANG_LABEL = {"zh": "中文克隆", "en": "英文克隆", "mix": "中英混合克隆"}

# 调研分（选型参考，满分 100）：自然度 / 音色还原 / 中文表现 / 轻量可跑 / 社区热度 / 许可 综合
RESEARCH_SCORE = {
    "cv-zipvoice-distill-int8": 88, "cv-zipvoice-distill-fp32": 87, "cv-zipvoice-distill-fp32b": 87,
    "cv-zipvoice-base": 86, "cv-pocket-int8": 80, "cv-pocket-fp32": 81,
}

# ---------------- 可直接下载试听的克隆模型 ----------------
DOWNLOADABLE = [
    {
        "id": "cv-zipvoice-distill-int8", "name": "ZipVoice 蒸馏 int8（首推）", "lang": "mix",
        "engine_type": "zipvoice", "engine": "ZipVoice（Flow Matching 蒸馏 int8）",
        "backbone": "ZipVoice Flow Matching + Vocos 24 kHz 声码器",
        "dir_name": "sherpa-onnx-zipvoice-distill-int8-zh-en-emilia",
        "archive": GH_TTS + "sherpa-onnx-zipvoice-distill-int8-zh-en-emilia.tar.bz2",
        "size_mb": round(104.1 + VOCODER_MB + EN_LEX_MB, 1),
        "size_text": "约 162 MB（模型 104 MB + 声码器 52 MB + 英文词典 6 MB）",
        "sr": "24 kHz", "speakers": "克隆音色（参考音 + 逐字文本）",
        "license": "Apache-2.0", "stars": 1127,
        "repo": "k2-fsa/ZipVoice", "repo_url": "https://github.com/k2-fsa/ZipVoice",
        "weight_url": "https://github.com/k2-fsa/sherpa-onnx/releases/tag/tts-models",
        "needs_text": True, "ref_lang": "zh",
        "positioning": "首推：CPU 可跑的中英双语零样本克隆，4 步流匹配蒸馏，体积只有 104 MB",
        "shortcoming": "参考文本必须与参考音逐字对应；中文按单字查 lexicon，缺的字会被静默跳过（试听台会标红）",
        "deploy_note": "sherpa-onnx 官方 ONNX 导出；EXE 开箱即用，APK / WEB 复用同一套 sherpa 运行时",
        "rtf4": 0.55,
    },
    {
        "id": "cv-zipvoice-distill-fp32", "name": "ZipVoice 蒸馏 fp32", "lang": "mix",
        "engine_type": "zipvoice", "engine": "ZipVoice（Flow Matching 蒸馏 fp32）",
        "backbone": "ZipVoice Flow Matching + Vocos 24 kHz 声码器",
        "dir_name": "sherpa-onnx-zipvoice-distill-fp32-zh-en-emilia",
        "archive": GH_TTS + "sherpa-onnx-zipvoice-distill-fp32-zh-en-emilia.tar.bz2",
        "size_mb": round(455.7 + VOCODER_MB + EN_LEX_MB, 1),
        "size_text": "约 513 MB（模型 456 MB + 声码器 52 MB + 英文词典 6 MB）",
        "sr": "24 kHz", "speakers": "克隆音色（参考音 + 逐字文本）",
        "license": "Apache-2.0", "stars": 1127,
        "repo": "k2-fsa/ZipVoice", "repo_url": "https://github.com/k2-fsa/ZipVoice",
        "weight_url": "https://github.com/k2-fsa/sherpa-onnx/releases/tag/tts-models",
        "needs_text": True, "ref_lang": "zh",
        "positioning": "蒸馏版的 fp32 原始权重，音质细节比 int8 略好",
        "shortcoming": "体积是 int8 的 4 倍多，CPU 推理慢 1.5～2 倍",
        "deploy_note": "同 ZipVoice int8，可用来做 int8 / fp32 同文对比",
        "rtf4": 0.95,
    },
    {
        "id": "cv-zipvoice-distill-fp32b", "name": "ZipVoice 蒸馏（全精度）", "lang": "mix",
        "engine_type": "zipvoice", "engine": "ZipVoice（Flow Matching 蒸馏）",
        "backbone": "ZipVoice Flow Matching + Vocos 24 kHz 声码器",
        "dir_name": "sherpa-onnx-zipvoice-distill-zh-en-emilia",
        "archive": GH_TTS + "sherpa-onnx-zipvoice-distill-zh-en-emilia.tar.bz2",
        "size_mb": round(605.4 + VOCODER_MB + EN_LEX_MB, 1),
        "size_text": "约 663 MB（模型 605 MB + 声码器 52 MB + 英文词典 6 MB）",
        "sr": "24 kHz", "speakers": "克隆音色（参考音 + 逐字文本）",
        "license": "Apache-2.0", "stars": 1127,
        "repo": "k2-fsa/ZipVoice", "repo_url": "https://github.com/k2-fsa/ZipVoice",
        "weight_url": "https://github.com/k2-fsa/sherpa-onnx/releases/tag/tts-models",
        "needs_text": True, "ref_lang": "zh",
        "positioning": "完整蒸馏权重（非 fp32/fp16 标注版），适合做音质上限参照",
        "shortcoming": "约 663 MB；CPU 合成较慢，日常试听建议 int8",
        "deploy_note": "sherpa-onnx 官方 ONNX 导出",
        "rtf4": 1.35,
    },
    {
        "id": "cv-zipvoice-base", "name": "ZipVoice 基础版", "lang": "mix",
        "engine_type": "zipvoice", "engine": "ZipVoice（Flow Matching 原版）",
        "backbone": "ZipVoice Flow Matching + Vocos 24 kHz 声码器",
        "dir_name": "sherpa-onnx-zipvoice-zh-en-emilia",
        "archive": GH_TTS + "sherpa-onnx-zipvoice-zh-en-emilia.tar.bz2",
        "size_mb": round(605.3 + VOCODER_MB + EN_LEX_MB, 1),
        "size_text": "约 663 MB（模型 605 MB + 声码器 52 MB + 英文词典 6 MB）",
        "sr": "24 kHz", "speakers": "克隆音色（参考音 + 逐字文本）",
        "license": "Apache-2.0", "stars": 1127,
        "repo": "k2-fsa/ZipVoice", "repo_url": "https://github.com/k2-fsa/ZipVoice",
        "weight_url": "https://github.com/k2-fsa/sherpa-onnx/releases/tag/tts-models",
        "needs_text": True, "ref_lang": "zh",
        "positioning": "ZipVoice 原版非蒸馏（32 步），自然度上限最高，速度最慢",
        "shortcoming": "非蒸馏步数多，CPU 上明显慢于蒸馏版（RTF 约 3+）",
        "deploy_note": "sherpa-onnx 官方 ONNX 导出",
        "rtf4": 3.2,
    },
    {
        "id": "cv-pocket-int8", "name": "Pocket TTS int8", "lang": "en",
        "engine_type": "pocket", "engine": "Pocket TTS（Kyutai int8）",
        "backbone": "Pocket TTS（LM + Flow + Vocoder 多 ONNX）",
        "dir_name": "sherpa-onnx-pocket-tts-int8-2026-01-26",
        "archive": GH_TTS + "sherpa-onnx-pocket-tts-int8-2026-01-26.tar.bz2",
        "size_mb": 93.8,
        "size_text": "约 94 MB 压缩包（解压后约 198 MB）",
        "sr": "24 kHz", "speakers": "克隆音色（参考音，不需文本）",
        "license": "MIT（权重 CC-BY-4.0）", "stars": 10676,
        "repo": "kyutai-labs/pocket-tts", "repo_url": "https://github.com/kyutai-labs/pocket-tts",
        "weight_url": "https://github.com/k2-fsa/sherpa-onnx/releases/tag/tts-models",
        "needs_text": False, "ref_lang": "en",
        "positioning": "Kyutai 出品的 CPU 实时克隆，只要参考音频、不需要文本，英文效果最好",
        "shortcoming": "只读英文；中文基本读不了；参考音换成中文时英文口音会漂",
        "deploy_note": "现有英文/混合页签已收录；克隆页共用同一个已下载目录",
        "rtf4": 0.45,
    },
    {
        "id": "cv-pocket-fp32", "name": "Pocket TTS fp32", "lang": "en",
        "engine_type": "pocket", "engine": "Pocket TTS（Kyutai fp32）",
        "backbone": "Pocket TTS（LM + Flow + Vocoder 多 ONNX）",
        "dir_name": "sherpa-onnx-pocket-tts-2026-01-26",
        "archive": GH_TTS + "sherpa-onnx-pocket-tts-2026-01-26.tar.bz2",
        "size_mb": 160.4,
        "size_text": "约 160 MB 压缩包（解压后约 330 MB）",
        "sr": "24 kHz", "speakers": "克隆音色（参考音，不需文本）",
        "license": "MIT（权重 CC-BY-4.0）", "stars": 10676,
        "repo": "kyutai-labs/pocket-tts", "repo_url": "https://github.com/kyutai-labs/pocket-tts",
        "weight_url": "https://github.com/k2-fsa/sherpa-onnx/releases/tag/tts-models",
        "needs_text": False, "ref_lang": "en",
        "positioning": "Pocket TTS 的 fp32 原始权重，音质比 int8 细腻一点",
        "shortcoming": "体积约 160 MB；只读英文",
        "deploy_note": "sherpa-onnx 官方 ONNX 导出",
        "rtf4": 0.8,
    },
]

# ---------------- 仅档案 · 听不了（sherpa-onnx 跑不了的克隆模型） ----------------
def _po(name, lang, repo, url, stars, license_, size, kind, why, score, note="", extra=False):
    return {"name": name, "lang": lang, "lang_label": LANG_LABEL.get(lang, "中英混合克隆"),
            "repo": repo, "url": url, "stars": stars, "license": license_, "size": size,
            "kind": kind, "why": why, "score": score, "note": note, "extra": extra}


ARCHIVE_ONLY = [
    _po("GPT-SoVITS", "mix", "bilibili/GPT-SoVITS", "https://github.com/bilibili/GPT-SoVITS", 64671, "MIT",
        "整套预训练约 2.7 GB", "PyTorch 工程（GPT + SoVITS）", "需要 torch 环境，未提供 sherpa-onnx ONNX 权重", 86,
        "中文社区最火的少样本克隆，1 分钟数据可微调；CPU 推理慢"),
    _po("CosyVoice", "mix", "FunAudioLLM/CosyVoice", "https://github.com/FunAudioLLM/CosyVoice", 24784, "Apache-2.0",
        "0.5B 约 2 GB（整仓 4.9 GB）", "PyTorch 工程（LLM + Flow Matching）", "大模型依赖 torch / 显存，无轻量 ONNX 运行时", 85,
        "多语言大模型、可流式；CosyVoice 2 / 3 体积更大"),
    _po("CosyVoice 2 / 3", "mix", "FunAudioLLM/CosyVoice", "https://github.com/FunAudioLLM/CosyVoice", 24784, "Apache-2.0",
        "0.5B～1.5B 约 2～4 GB", "PyTorch 工程（LLM + CFM）", "需要显卡；sherpa-onnx 未支持", 84,
        "CosyVoice 2 同仓库分支，3 为更新代际"),
    _po("IndexTTS / 1.5 / 2.5", "mix", "index-tts/index-tts", "https://github.com/index-tts/index-tts", 25605, "未声明（需核对权重协议）",
        "约 2 GB（仓库含判别器更大）", "PyTorch 工程（GPT + BigVGAN）", "推理链路长、依赖多，未导出 sherpa ONNX", 84,
        "工业级零样本，中文韵律稳；2.5 支持情感与时长控制"),
    _po("F5-TTS", "mix", "SWivid/F5-TTS", "https://github.com/SWivid/F5-TTS", 15779, "MIT",
        "约 1.35 GB", "PyTorch 工程（Flow Matching + DiT）", "需要 torch；社区 ONNX 非 sherpa 结构", 82,
        "流式克隆自然度高，英文表现尤其好"),
    _po("Chatterbox / 多语种 / Turbo", "mix", "resemble-ai/chatterbox", "https://github.com/resemble-ai/chatterbox", 28944, "MIT",
        "0.5B 约 1 GB（Turbo 350M 约 0.7 GB；社区 ONNX 约 1.43–8.39 GB）", "PyTorch 工程（社区有 ONNX 导出）",
        "sherpa-onnx 不支持该结构；社区 ONNX 体积 1.4 GB 起，CPU 很慢", 81,
        "Resemble AI 开源，情感夸张、英文克隆表现强"),
    _po("Spark-TTS", "mix", "SparkAudio/Spark-TTS", "https://github.com/SparkAudio/Spark-TTS", 10969, "Apache-2.0",
        "0.5B 约 1.8 GB", "PyTorch 工程（LLM 式 BiCodec）", "需要 torch + 显卡，未导出 sherpa ONNX", 79,
        "0.5B 可控克隆，音质好但 CPU 不现实"),
    _po("Fish-Speech / OpenAudio", "mix", "fishaudio/fish-speech", "https://github.com/fishaudio/fish-speech", 34224, "未声明（需核对权重协议）",
        "约 1.5 GB", "PyTorch 工程（LLM + 双码本声码器）", "必须 GPU 后端；权重协议需单独确认", 78,
        "SOTA 级自然度，零样本克隆"),
    _po("VoxCPM / VoxCPM2", "mix", "OpenBMB/VoxCPM", "https://github.com/OpenBMB/VoxCPM", 44301, "Apache-2.0",
        "2B 约 5 GB（1.5 版 0.6B 约 1.6 GB）", "PyTorch 工程（Tokenizer-Free TTS）", "参数 0.6B～2B，要 6 GB+ 显存", 77,
        "无分词器端到端克隆，中文创意音色强"),
    _po("OpenVoice", "mix", "myshell-ai/OpenVoice", "https://github.com/myshell-ai/OpenVoice", 38455, "MIT",
        "约 1.5 GB（含 tone color converter）", "PyTorch 工程（VITS + 音色转换）", "需要 torch；两步式流程未接入 sherpa", 74,
        "MyShell 即时音色克隆，先合成再换音色"),
    _po("XTTS v2（Coqui TTS）", "mix", "coqui-ai/TTS", "https://github.com/coqui-ai/TTS", 46346, "MPL-2.0（XTTS 权重 CPML 非商用）",
        "467M 约 1.8 GB", "PyTorch 工程", "需要 torch；权重许可禁止商用", 73,
        "跨语种克隆经典方案，中文一般"),
    _po("Bark", "mix", "suno-ai/bark", "https://github.com/suno-ai/bark", 39414, "MIT",
        "约 1.7 GB", "PyTorch / Transformers 工程", "GPT 式音频生成，CPU 极慢", 65,
        "Suno 开源，音效丰富但克隆可控性差"),
    _po("Tortoise TTS", "en", "neonbjb/tortoise-tts", "https://github.com/neonbjb/tortoise-tts", 14899, "Apache-2.0",
        "约 1.5 GB", "PyTorch 工程", "自回归扩散，CPU 每句要数分钟", 65,
        "高保真英文多音色，速度极慢"),
    _po("Zonos", "en", "Zyphra/Zonos", "https://github.com/Zyphra/Zonos", 7255, "Apache-2.0",
        "约 2～3 GB", "PyTorch 工程", "需要显卡；未导出 sherpa ONNX", 68,
        "Zyphra 开源高表现力多语模型"),
    _po("OmniVoice", "mix", "", "https://github.com/k2-fsa", 0, "以仓库为准",
        "社区 ONNX 体积较大", "PyTorch / 社区 ONNX 工程", "sherpa-onnx 暂无官方 ONNX 导出", 66,
        "k2-fsa 社区零样本克隆方向，关注后续官方导出"),
    _po("MOSS-TTS / dots.tts", "mix", "", "https://github.com/OpenMOSS", 0, "以仓库为准",
        "0.5B～数 GB", "PyTorch 工程", "sherpa-onnx 不支持；需要 torch 环境", 64,
        "开源语音大模型方向，仅作调研记录"),
]

# ---------------- 克隆调研榜（网上公开资料 + GitHub 星标整理，不是本机实测） ----------------
# score：调研分（自然度 / 音色还原 / 中文表现 / 轻量可跑 / 社区热度 / 许可 的综合参考）
RESEARCH_UPDATED = "2026-12-19"
RESEARCH_SOURCES = [
    ("sherpa-onnx 官方模型列表（ZipVoice / Pocket TTS ONNX）", "https://k2-fsa.github.io/sherpa/onnx/tts/index.html"),
    ("ZipVoice 官方仓库", "https://github.com/k2-fsa/ZipVoice"),
    ("Pocket TTS 官方仓库", "https://github.com/kyutai-labs/pocket-tts"),
    ("Kokoro / GPT-SoVITS / CosyVoice / F5-TTS / IndexTTS 等 GitHub 星标（2026-12-19 实测）", "https://github.com/bilibili/GPT-SoVITS"),
    ("TTS Arena 公开盲听榜（自然度参考）", "https://huggingface.co/spaces/TTS-AGI/TTS-Arena-V2"),
]


def tag_of(entry: dict) -> str:
    return TAG.get(entry.get("lang", "mix"), "[克隆·混合]")


def tagged_name(entry: dict) -> str:
    return f"{tag_of(entry)} {entry['name']}"


def by_id(eid: str):
    for e in DOWNLOADABLE:
        if e["id"] == eid:
            return e
    return None


def local_dir(entry: dict) -> str:
    from . import config
    return os.path.join(config.models_dir(), entry["dir_name"])


def is_downloaded(entry: dict) -> bool:
    """本地是否已经下载完（目录存在且有 onnx 主权重 + 关键文件）。"""
    d = local_dir(entry)
    if not os.path.isdir(d):
        return False
    try:
        from . import detect
        spec = detect.detect(d)
    except Exception:
        return False
    if not spec.get("variants"):
        return False
    if entry["engine_type"] == "zipvoice":
        return bool(spec.get("type") == "zipvoice" and spec.get("encoder") and spec.get("decoder")
                    and spec.get("tokens") and spec.get("vocoder"))
    return spec.get("type") == entry["engine_type"]


def status_text(entry: dict) -> str:
    return "✅已下载" if is_downloaded(entry) else "未下载"


def all_models() -> list:
    """克隆页浏览用：可下载 6 条（带状态）+ 仅档案（听不了）条目。"""
    rows = []
    for e in DOWNLOADABLE:
        r = dict(e)
        r["downloadable"] = True
        r["downloaded"] = is_downloaded(e)
        r["status"] = "✅已下载" if r["downloaded"] else "未下载"
        r["research_score"] = RESEARCH_SCORE.get(e["id"], 70)
        rows.append(r)
    for e in ARCHIVE_ONLY:
        r = dict(e)
        r["downloadable"] = False
        r["downloaded"] = False
        r["status"] = "仅档案·听不了"
        rows.append(r)
    return rows