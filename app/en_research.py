# -*- coding: utf-8 -*-
"""英文 / 中英混合 TTS 模型·网络调研排行榜（数据截至 2026-12-19）。

这份榜不是本机实测分，而是「网上公开资料 + GitHub 实时星标」整理出来的选型参考：
  · 自然度：TTS Arena / 盲听 Elo（pinggy.io 2026-08 汇总）、各评测文章 MOS 与口碑；
  · 中文 / 混读：能否读中文或中英混排，中文是否达到母语可用；
  · 轻量 · CPU 可跑：参数量、是否官方 ONNX、普通笔记本 CPU 能不能实时；
  · 社区热度：GitHub 星标（2026-12-19 用 api.github.com 实测，对数分档）；
  · 许可友好：MIT / Apache 满分，GPL / 非商用或未声明扣分。
软件内能直接下载试听的模型在「软件内可试听」列给出对应 HF 仓库名，可去试听台实测后与本榜对照。
"""

# 维度键、中文名、满分
DIMS = [
    ("natural", "自然度", 40),
    ("zh", "中文/混读", 15),
    ("light", "轻量·CPU", 20),
    ("stars_s", "社区热度", 15),
    ("lic", "许可", 10),
]

UPDATED = "2026-12-19"
TITLE = "英文 / 中英混合 TTS 模型 · 网络调研排行榜"

SOURCES = [
    ("盲听 Elo 与许可：Best Open Source Self-Hosted TTS Models in 2026（pinggy.io，2026-08）",
     "https://pinggy.io/amp/blog/best_open_source_self_hosted_text_to_speech_models/"),
    ("五款引擎对比：XTTS v2 / Bark / Kokoro / Fish Speech / MeloTTS（Clore.ai）",
     "https://docs.clore.ai/guides/guides_v2-zh/dui-bi/tts-comparison"),
    ("Top 5 Open Source TTS（KDnuggets，2025-10）",
     "https://www.kdnuggets.com/top-5-text-to-speech-open-source-models"),
    ("开源语音克隆项目全景与星标排行（dafei.me，2026-05）",
     "https://www.dafei.me/posts/voice-02-overview/"),
    ("VoxCPM 模型卡与版本对比（PyPI / voxcpm.space）",
     "https://pypi.org/project/voxcpm/"),
    ("Qwen3-TTS 开源发布说明（阿里云开发者社区，2026-01）",
     "https://www.alibabacloud.com/blog/qwen3-tts-family-is-now-open-sourced-voice-design-clone-and-generation_602826"),
    ("Chatterbox 多语种与盲测胜率报道（2026-03）",
     "https://aiforautomation.io/news/2026-03-18-chatterbox-tts-open-source-voice-cloning-23k-stars"),
    ("KittenTTS / Kokoro / Chatterbox 体积与语言对照（Voice Studio 文档）",
     "https://voicestudio.msrbuilds.com/docs/engines-overview"),
    ("GitHub REST API 星标 / 许可 / 最近提交（2026-12-19 实测）",
     "https://api.github.com/repos/hexgrad/kokoro"),
]

# 每条：name, repo, lang(en=纯英文 / mix=中英混合或多语含中文), kind, stars, license, size, sr,
#       dims(natural, zh, light, stars_s, lic), pros, cons, fit, local(软件内对应仓库, 空=不可直跑),
#       local_label, extra(可选说明)
_RAW = [
    dict(name="Kokoro-82M", repo="hexgrad/kokoro", lang="mix", kind="ONNX 直跑", stars=10895,
         license="Apache-2.0", size="82M（ONNX 约 80–400 MB）", sr="24 kHz",
         dims=dict(natural=34, zh=11, light=20, stars_s=13, lic=10),
         pros="82M 参数就有盲听 Elo 1060、曾登顶 TTS Arena；CPU 实时；Apache 可商用；官方 ONNX，三端都能跑",
         cons="不支持克隆；中文 v1.0 音色有但多音字错读率偏高；情感平",
         fit="英文朗读 / 配音首选性价比；中英混读可用但中文需实测缺口",
         local="csukuangfj/kokoro-int8-multi-lang-v1_1", local_label="Kokoro v1.1 int8 多语种（103 音色）+ Kokoro v1.0（试听台推荐列表）"),
    dict(name="VoxCPM2", repo="OpenBMB/VoxCPM", lang="mix", kind="PyTorch 工程", stars=44290,
         license="Apache-2.0", size="2B 约 5 GB（1.5 版 0.6B 约 1.6 GB）", sr="48 kHz",
         dims=dict(natural=37, zh=14, light=5, stars_s=15, lic=10),
         pros="无分词器端到端，30 语种 + 9 种中文方言，48 kHz 录音棚级输出，支持音色设计与克隆",
         cons="要 ~8 GB 显存；CPU 很慢；不能直接进本软件",
         fit="有显卡、追求中文/多语最高音质", local="", local_label="—"),
    dict(name="MeloTTS", repo="myshell-ai/MeloTTS", lang="mix", kind="ONNX 直跑", stars=7748,
         license="MIT", size="中文 208 MB；中英混读 245 MB（int8 53 MB）", sr="44.1 kHz",
         dims=dict(natural=26, zh=13, light=19, stars_s=12, lic=10),
         pros="CPU 上最快的一档；MIT 可商用；官方有 ONNX（sherpa-onnx 现有中英混读/英文女声包）；长文本稳定",
         cons="自然度普通、情感弱（第三方 MOS 约 3.8）；不支持克隆",
         fit="低配电脑 / 三端离线部署的中英混读", local="MiaoMint/MeloTTS-ONNX",
         local_label="MeloTTS 中文 ONNX（中英混读，v1.5.0 A 档）+ Melo 中英混读/英文 5 女声"),
    dict(name="Chatterbox 多语种", repo="resemble-ai/chatterbox", lang="mix", kind="PyTorch 工程（社区有 ONNX 导出）", stars=28936,
         license="MIT", size="0.5B 约 1 GB（Turbo 350M）", sr="24 kHz",
         dims=dict(natural=36, zh=10, light=8, stars_s=14, lic=10),
         pros="MIT 里最均衡：盲听 Elo 1020，胜 ElevenLabs Turbo 65%:24%；23 语种含中文；[laugh] 等副语言标签；支持 5 秒克隆",
         cons="输出自带 PerTh 隐形水印；CPU 慢；中文非母语级；官方包不是 ONNX",
         fit="英文/多语克隆与情感朗读，有显卡更好", local="", local_label="—"),
    dict(name="Qwen3-TTS", repo="QwenLM/Qwen3-TTS", lang="mix", kind="PyTorch 工程", stars=15193,
         license="Apache-2.0", size="0.6B 约 1.5 GB，1.7B 约 4 GB", sr="24 kHz",
         dims=dict(natural=35, zh=13, light=7, stars_s=13, lic=10),
         pros="阿里通义开源，10 语种含中英 + 多种方言；流式首包按字级延迟；0.6B/1.7B 两档，Apache 可商用",
         cons="要 GPU；发布较新，社区 ONNX 小包少，本软件暂不能直跑",
         fit="中文/多语 AI 助手语音、需要流式与指令控情绪", local="", local_label="—"),
    dict(name="CosyVoice", repo="FunAudioLLM/CosyVoice", lang="mix", kind="PyTorch 工程", stars=24786,
         license="Apache-2.0", size="0.5B 约 2 GB（整仓 4.9 GB）", sr="24 kHz",
         dims=dict(natural=33, zh=15, light=6, stars_s=14, lic=10),
         pros="阿里出品，中文/英文/日/韩/粤；韵律稳、可流式；官方 FastAPI 服务脚本",
         cons="0.5B 在 CPU 上很慢；显存 ≥8 GB",
         fit="中文为主的克隆/配音后端", local="", local_label="—"),
    dict(name="GPT-SoVITS", repo="bilibili/GPT-SoVITS", lang="mix", kind="PyTorch 工程", stars=64668,
         license="MIT", size="整套预训练约 2.7 GB", sr="32 kHz",
         dims=dict(natural=31, zh=15, light=6, stars_s=15, lic=10),
         pros="中文社区星标最高（6.4 万）；1 分钟数据就能微调克隆；中/英/日/韩/粤混读",
         cons="要参考音频；CPU 慢；权重 2.7 GB 不适合塞进本软件",
         fit="中文音色克隆与微调", local="", local_label="—"),
    dict(name="F5-TTS", repo="SWivid/F5-TTS", lang="mix", kind="PyTorch 工程", stars=15778,
         license="MIT", size="约 1.35 GB", sr="24 kHz",
         dims=dict(natural=32, zh=13, light=6, stars_s=13, lic=10),
         pros="流匹配非自回归，英文/中文都强，推理比同级 LLM 式快；持续更新（2026-12 仍有提交）",
         cons="长文本偶有漏字；中文效果依赖参考音频；权重多为 CC-BY-NC（商用必查）",
         fit="英文/中文零样本克隆（研究向）", local="", local_label="—"),
    dict(name="Fish-Speech", repo="fishaudio/fish-speech", lang="mix", kind="PyTorch 工程", stars=34221,
         license="未声明（NOASSERTION）", size="约 1.5 GB", sr="44.1 kHz",
         dims=dict(natural=35, zh=13, light=6, stars_s=15, lic=4),
         pros="第三方盲测自然度最高一档（MOS 4.4）；中英日等；SOTA 级零样本克隆",
         cons="要 GPU；权重许可协议未用标准 SPDX，商用需单独确认",
         fit="有显卡追质量与克隆", local="", local_label="—"),
    dict(name="IndexTTS", repo="index-tts/index-tts", lang="mix", kind="PyTorch 工程", stars=25598,
         license="未声明（NOASSERTION）", size="约 2 GB（仓库含判别器更大）", sr="22.05 kHz",
         dims=dict(natural=34, zh=14, light=6, stars_s=14, lic=4),
         pros="工业级零样本，中文韵律稳、控制力强（B 站开源）",
         cons="链路长、依赖多；许可需人工确认；GPU 部署为主",
         fit="中文工业级配音", local="", local_label="—"),
    dict(name="VibeVoice", repo="microsoft/VibeVoice", lang="mix", kind="PyTorch 工程", stars=57870,
         license="MIT", size="1.5B 约 5.4 GB（7B 更大）", sr="24 kHz",
         dims=dict(natural=32, zh=10, light=3, stars_s=15, lic=10),
         pros="微软开源，星标 5.8 万；超长语音（播客/多人对话）；中英双语；MIT",
         cons="体积巨大必须显卡；1.5B 主要英文，中文要 7B",
         fit="长音频/多人播客（GPU）", local="", local_label="—"),
    dict(name="Bark", repo="suno-ai/bark", lang="mix", kind="PyTorch 工程", stars=39414,
         license="MIT", size="约 1.7 GB", sr="24 kHz",
         dims=dict(natural=30, zh=8, light=4, stars_s=15, lic=10),
         pros="能生成笑声、哭声、背景音等非语音效果，MIT；多语含中文",
         cons="很慢、偶发胡言乱语；中文口音重；2024 后基本停更",
         fit="创意音效/整活，不适合正经朗读", local="", local_label="—"),
    dict(name="XTTS v2（Coqui TTS）", repo="coqui-ai/TTS", lang="mix", kind="PyTorch 工程", stars=46346,
         license="MPL-2.0（XTTS 权重 CPML 非商用）", size="467M 约 1.8 GB", sr="24 kHz",
         dims=dict(natural=31, zh=9, light=5, stars_s=15, lic=5),
         pros="17 语种、3 秒零样本克隆；第三方 MOS 4.3；生态最成熟",
         cons="权重是 CPML 非商用许可；2024-08 后停更（盲听 Elo 已跌到 920）；中文一般",
         fit="多语克隆的老牌方案，新项目更推荐 Chatterbox / Qwen3-TTS", local="", local_label="—"),
    dict(name="Piper（en_US / en_GB 音色包）", repo="rhasspy/piper", lang="en", kind="ONNX 直跑", stars=11349,
         license="MIT（继任 piper1-gpl 为 GPL-3.0）", size="单音色 60–97 MB", sr="16 / 22.05 kHz",
         dims=dict(natural=27, zh=0, light=20, stars_s=14, lic=7),
         pros="树莓派 4 都能实时；官方发 ONNX，本软件直接吃（amy / lessac / ryan / alba / libritts 904 音色 / Matcha 英文）",
         cons="韵律平、情感弱；无克隆；老仓库已归档，继任 piper1-gpl 为 GPL",
         fit="英文离线朗读、低配设备、三端部署", local="csukuangfj/vits-piper-en_US-amy-medium",
         local_label="Piper 英文 17 个音色（amy/lessac/ryan/danny/kathleen/hfc/glados/ljspeech/alan/jenny/cori/vctk/arctic 等，试听台推荐列表）"),
    dict(name="KittenTTS", repo="KittenML/KittenTTS", lang="en", kind="ONNX 直跑（官方）", stars=17310,
         license="Apache-2.0", size="约 25–80 MB", sr="24 kHz",
         dims=dict(natural=24, zh=0, light=20, stars_s=13, lic=10),
         pros="15M 参数起，纯 CPU 即跑，官方 ONNX 8 音色，Apache 可商用；sherpa-onnx 有现成 ONNX 包，本软件 v1.5.0 可直接试听",
         cons="只支持英文；音质上限一般，情感少；Nano / Micro / Mini 三档体积 28–77 MB",
         fit="极低配设备上的英文播报", local="csukuangfj2/kitten-nano-en-v0_8-int8",
         local_label="Kitten Nano int8 / Micro / Mini（试听台推荐列表，v1.5.0 A 档）"),
    dict(name="Supertonic（v1.6 / Supertonic 3）", repo="Supertone-inc/supertonic", lang="en", kind="ONNX 直跑（sherpa 导出）",
         stars=13751, license="MIT", size="v1.6 int8 约 91 MB；Supertonic 3 int8 约 139 MB", sr="44.1 kHz",
         dims=dict(natural=32, zh=0, light=20, stars_s=13, lic=10),
         pros="Supertone 开源的流匹配蒸馏 TTS，44.1 kHz、10 音色；MIT 可商用；sherpa-onnx 有 int8 ONNX 包，本软件 v1.5.0 实测 CPU 很快",
         cons="只面向英文 / 多语（非中文母语）；需要 6 个 ONNX 分片齐全；情感与韵律不如大模型",
         fit="低配 CPU 上想要 44.1 kHz 英文音质的离线朗读", local="csukuangfj2/sherpa-onnx-supertonic-3-tts-int8-2026-05-11",
         local_label="Supertonic v1.6 int8 + Supertonic 3 int8（试听台推荐列表，A 档）"),
    dict(name="Pocket TTS", repo="kyutai-labs/pocket-tts", lang="en", kind="ONNX 直跑（sherpa 导出）",
         stars=10675, license="MIT（权重 CC-BY-4.0）", size="int8 约 203 MB", sr="24 kHz",
         dims=dict(natural=30, zh=0, light=16, stars_s=13, lic=10),
         pros="Kyutai 开源的 CPU 口袋克隆 TTS，体积小、CPU 可跑；sherpa-onnx 有 int8 ONNX 包，本软件 v1.5.0 内置参考音可直接试听",
         cons="克隆式必须带参考音频和文字（本软件已内置一段）；只读英文；参考音色影响效果",
         fit="低配设备上的英文音色克隆试听", local="csukuangfj2/sherpa-onnx-pocket-tts-int8-2026-01-26",
         local_label="Pocket TTS int8（内置参考音，试听台推荐列表，A 档）"),
    dict(name="Matcha-TTS（英文 ljspeech）", repo="shivammehta25/Matcha-TTS", lang="en", kind="ONNX 直跑", stars=1377,
         license="MIT", size="92 MB + 声码器 54 MB（与中文共用）", sr="22.05 kHz",
         dims=dict(natural=28, zh=0, light=18, stars_s=10, lic=10),
         pros="ICASSP 2024 流匹配蒸馏架构，推理快；sherpa-onnx 有现成英文 ONNX，本软件可直接试听",
         cons="需外挂声码器；英文偏朗读腔；官方仓库无中文",
         fit="英文离线朗读（已在本软件内）", local="csukuangfj/matcha-icefall-en_US-ljspeech",
         local_label="Matcha 英文 ljspeech + 中英混读 zh-en（试听台推荐列表）"),
    dict(name="Coqui VITS（ljspeech / VCTK）", repo="coqui-ai/TTS", lang="en", kind="ONNX 直跑（sherpa 导出）",
         stars=46346, license="MPL-2.0（代码）；VCTK 语料 CC-BY-4.0", size="ljspeech 114 MB（单人女声）；VCTK 122 MB（109 说话人）",
         sr="22.05 kHz", dims=dict(natural=26, zh=0, light=18, stars_s=15, lic=6),
         pros="Coqui TTS 经典 VITS 结构，sherpa-onnx 有现成 ONNX 导出；单人女声与 109 人 VCTK 都有，本软件实测能听",
         cons="自然度不及 Kokoro/Chatterbox；首句加载偏慢；官方重心已停更，导出仓库未声明权重许可、商用要核对",
         fit="想对比经典 VITS 英文音色的用户", local="csukuangfj/vits-coqui-en-ljspeech",
         local_label="Coqui VITS ljspeech / vctk（试听台推荐列表）"),
    dict(name="Inflect v2（Micro / Nano）", repo="owenawsong/Inflect", lang="en", kind="ONNX 直跑",
         stars=192, license="Apache-2.0", size="Nano 3.96M 16 MB；Micro 9.36M 38 MB", sr="24 kHz",
         dims=dict(natural=25, zh=0, light=20, stars_s=6, lic=10),
         pros="最小的一档完整 TTS：3.96M 参数 16 MB，24 kHz，CPU 多倍实时，Apache-2.0 可商用；sherpa-onnx 有 ONNX 包，本软件实测能听",
         cons="仅英文、固定男声、不能克隆；社区很小（约 190★）；生僻词、缩写、数字读法比 Piper 更容易出错",
         fit="极低配设备 / 可执行文件体积敏感的英文播报", local="csukuangfj/vits-inflect-en-nano-v2",
         local_label="Inflect Nano / Micro v2（试听台推荐列表）"),
    dict(name="StyleTTS 2", repo="yl4579/StyleTTS2", lang="en", kind="PyTorch 工程", stars=6395,
         license="MIT", size="约 0.4–0.6 GB", sr="24 kHz",
         dims=dict(natural=30, zh=0, light=8, stars_s=12, lic=8),
         pros="Kokoro 的底座，英文自然度高；盲听 Elo 892",
         cons="官方只有 PyTorch 训练代码，要自己导 ONNX；权重许可比 MIT 标签含糊；2024 后停更",
         fit="研究用途；想三端用直接选 Kokoro 更省事", local="", local_label="—"),
    dict(name="Dia", repo="nari-labs/dia", lang="en", kind="PyTorch 工程", stars=19447,
         license="Apache-2.0", size="约 3.4 GB", sr="44.1 kHz",
         dims=dict(natural=30, zh=0, light=4, stars_s=14, lic=10),
         pros="一次生成两人对话 + (laughs) 等情绪标签，Apache 可商用",
         cons="只英文；显存 ≥10 GB；长文本不稳",
         fit="英文双人播客/对白", local="", local_label="—"),
    dict(name="Orpheus-TTS", repo="canopyai/Orpheus-TTS", lang="en", kind="PyTorch 工程", stars=6439,
         license="Apache-2.0", size="约 3 GB（3B）", sr="24 kHz",
         dims=dict(natural=32, zh=0, light=4, stars_s=12, lic=10),
         pros="英文拟人化朗读，支持 <sigh> <laugh> 等情绪标签与流式低延迟",
         cons="只英文；3B 模型 CPU 跑不动",
         fit="英文有感情的朗读/语音助手（GPU）", local="", local_label="—"),
    dict(name="CSM（Sesame）", repo="SesameAILabs/csm", lang="en", kind="PyTorch 工程", stars=14764,
         license="Apache-2.0", size="约 3–4 GB", sr="24 kHz",
         dims=dict(natural=30, zh=0, light=4, stars_s=13, lic=10),
         pros="对话式语音生成，上下文相关；Apache 可商用",
         cons="只英文；权重需 HF 授权门；2025-05 后更新少",
         fit="英文对话助手", local="", local_label="—"),
]

LANG_LABEL = {"en": "英文", "mix": "中英混合"}


def score_of(item: dict) -> int:
    return int(sum(item["dims"].get(k, 0) for k, _, _ in DIMS))


def rows() -> list:
    """按调研综合分排序后的榜单行（每行含 rank/score/url 等）。"""
    out = []
    for it in _RAW:
        r = dict(it)
        r["url"] = f"https://github.com/{it['repo']}"
        r["score"] = score_of(it)
        r["lang_label"] = LANG_LABEL.get(it["lang"], it["lang"])
        r["dim_text"] = " / ".join(f"{lab}{it['dims'].get(k, 0)}" for k, lab, _ in DIMS)
        out.append(r)
    out.sort(key=lambda r: (-r["score"], -r["stars"]))
    for i, r in enumerate(out, 1):
        r["rank"] = i
    return out


def detail_text(r: dict) -> str:
    lines = [
        f"第 {r['rank']} 名　{r['name']}　｜　{r['lang_label']}　｜　调研综合分 {r['score']}",
        f"GitHub：{r['url']}",
        f"仓库：{r['repo']}　｜　★ {r['stars']}　｜　许可：{r['license']}",
        f"类型：{r['kind']}　｜　体积：{r['size']}　｜　采样率：{r['sr']}",
        f"评分明细：{r['dim_text']}",
        f"优点：{r['pros']}",
        f"短板：{r['cons']}",
        f"适合：{r['fit']}",
        f"本软件内：{r['local_label']}" + (f"（仓库 {r['local']}）" if r.get("local") else ""),
        "",
        "评分口径（满分 100）：" + "，".join(f"{lab} {m} 分" for _, lab, m in DIMS),
        f"数据截至 {UPDATED}；★ 为 GitHub API 实时值；自然度参考公开盲听 Elo / MOS 文章，仅供选型参考。",
    ]
    return "\n".join(lines)