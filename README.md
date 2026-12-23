# 朗读模型试听台（中文 / 英文 / 中英混合 / 克隆 / 情绪 / 原生情绪引擎）v1.8.0

一个 Windows 桌面工具，用来**实际听**本地 ONNX 朗读模型、并把它们的差别**量化测出来**：

输入公开模型库地址 → 自动下载 → 自动识别引擎（VITS / Piper / Matcha / Kokoro / KittenTTS / Supertonic / Pocket TTS / MeloTTS ONNX / **ZipVoice 克隆**）与语言 → 选文本试听 → 批量客观测评 → 综合排行榜 → 盲听 A/B 累加 Elo → 一键导出报告。

只针对**蒸馏或量化过的**小模型（ONNX 权重），所以体积从 16 MB 到 430 MB，普通笔记本 CPU 就能跑。v1.4.0 在原有中文功能之上**新增英文与中英混合模型**，中文的试听、测评、排行榜完全隔离、互不影响；v1.5.0 按方案 A「纯 ONNX 扩展」把共享底座与前端依赖打进 exe，新增 KittenTTS / Supertonic / Pocket TTS / MeloTTS ONNX 四类新结构模型，不需要 PyTorch、不需要显卡；**v1.6.0 新增第 7 个页签「🎙 克隆 / 声音复刻」**，接入 ZipVoice（中英双语零样本克隆）与 Pocket TTS（英文克隆），带独立的克隆模型目录、调研榜、实测榜、参考音库和克隆文本库，与中文 / 英文 / 混合原有界面完全隔离；**v1.7.0 新增第 8 个页签「🎭 情绪 / 台词」（A 档）**：逐句文本情绪分析 → 可编辑情绪脚本 → 当前 sherpa-onnx 模型的近似合成（语速 / 音高 / 重读 / 停顿 / 响度）+ 原生支持情绪模型（KittenTTS 2、IndexTTS2/2.5、CosyVoice、Qwen3-TTS、fish-speech）的标记对照预览，并把内置参考音库扩到 16 段（新增中英各 6 种情绪参考音）；**v1.8.0 在第 8 页签里新增「情绪引擎包（B/C 档 · 原生情绪）」子页签**：用「独立下载的引擎包」接入真正带情绪参数的 PyTorch 模型——B 档 IndexTTS2（情绪向量 / 情绪参考音 / 文字指令，中文最强）、C 档 F5-TTS（情绪参考音）——exe 只带几十 KB 的引擎包管理器，PyTorch 与权重全部下载到 `data\engine_packs\`，**exe 仍为 71.6 MB（< 100 MB）**；情绪页面新增 9 个情绪按键、emo_alpha 权重滑块、情绪文字指令输入框和「情绪引擎实测榜」，**只有真实下载并成功出声的包才盖「✅已过检验」并进榜**。

> v1.8.0 实测状态：**C 档 F5-TTS 已下载并真实出声，已过检验**；**B 档 IndexTTS2 的独立运行环境已装好，但 6.8 GB 权重未下载，界面如实标注「⬇未下载 · — 未验证出声」**（本机 8 GB 内存 + 2 核 CPU 跑不动它）。

## v1.8.0 新增（2026-12-23）—— 第 8 页签拆出「情绪引擎包」（B/C 档 · 原生情绪）

**边界**：A 档是「近似效果」，B/C 档才是真的把情绪参数喂给模型。B/C 档不塞进 exe，而是做成**独立下载的「情绪引擎包」**：exe 内只新增 `app/engine_pack.py`（包注册 / 状态 / 安装脚本生成 / 子进程桥 / 实测榜接口）+ `engine_bridge/`（worker 与后端，共几十 KB）；PyTorch、transformers 和权重全部放在 exe 同目录的 `data\engine_packs\` 下。

**1. 两个子页签（互不干扰）**

第 8 页签「🎭 情绪 / 台词」现在是两个子页签：

- **① 情绪脚本（A 档 · 近似合成，已装 ONNX 模型）**：v1.7.0 的全部功能原样保留（分析 → 可编辑脚本 → 全部句 / 当前句 / A/B 对照 → 原生标记预览），回归 50 项全部 PASS。
- **② 情绪引擎包（B/C 档 · 原生情绪，需单独下载）**：
  - ⓪ **共享底座**：便携 Python 3.11.10 + CPU 版 PyTorch / torchaudio，一次装好所有包共用（本机实测约 1.87 GB，界面显示 ✅ 已装好 + 版本号 + 安装时间；可「安装 / 修复共享底座」）。
  - ① **引擎包列表**：两行（B 档 IndexTTS2、C 档 F5-TTS），列 = 档位 / 引擎包 / 预计体积 / 实占 / 状态 / 检验；按钮 = ⬇下载并安装、✔运行自检、📄看安装日志、📂打开包目录、🌐厂商仓库。状态徽标：`✅已下载` / `⏳安装中 N%` / `⬇未下载` / `⬇未下载（需先装底座）`；检验列：`✅已过检验 <时间>` 或 `— 未验证出声`。
  - ② **情绪按键**：9 个按键（平静 / 开心 / 兴奋 / 悲伤 / 生气 / 惊讶 / 温柔 / 紧张 / 沉思），先在「① 情绪脚本」点中一句，再点按键即套用；**emo_alpha 滑块 0.0–1.2**（0 = 只留音色、1.0 = 标准、>1 = 夸张；模型内部对情绪向量按 0~1 裁剪）；**情绪文字指令**输入框（如「温柔地说」）与「套用到选中句 + 文字指令」。
  - ③ **情绪引擎实测榜**：档位 / 引擎 / 实测语言 / 支持语言 / 情绪方式 / 权重 / 时长 / 耗时 / RTF / 检验 / 时间，按 RTF 从快到慢；**只有真实下载 + 真实出声（时长 > 0.25 秒）才会写入并盖「已过检验」**。

**2. C 档 F5-TTS（情绪参考音 · 轻量克隆）—— 已实测通过 ✅**

- 权重：`SWivid/F5-TTS` 的 `F5TTS_v1_Base\model_1250000.safetensors`（1,286 MB）+ `charactr/vocos-mel-24khz` 声码器（54 MB），合计约 1.34 GB。
- 情绪方式：**参考音决定一切**——音色和情绪都来自参考音；想「同一把嗓子换情绪」就换同一说话人的另一段情绪参考音（本软件内置 12 段：中英各 6 种情绪，同一个说话人）。选了某句的情绪后，界面会自动按「同语言 + 同性别优先」匹配到对应的那段情绪参考音。
- 本机实测（i5-6200U 2 核 / 8 GB / 纯 CPU）：中文「太好了！我们终于赶上了这班车。」→ 输出 24 kHz、3.08 秒、峰值 0.679、RMS 0.091（真人声，非静音）；`nfe_step=24` 时耗时 367 秒（RTF 119），之后**后端默认 `nfe_step` 降到 8**（约 3 倍快，短句仍可用）。已写入实测榜：`C 档 · F5-TTS · 中文 · 情绪参考音 · 3.08s / 367.16s / RTF 119.10 · ✅真实出声`。
- 兼容补丁：torchaudio 2.11 的音频 I/O 改走 torchcodec，需要系统 FFmpeg 7 的 DLL；后端里把 `torchaudio.load/save` 换成 `soundfile` 实现（只读参考音、写结果 wav），不必再拖 100 MB 的 FFmpeg。

**3. B 档 IndexTTS2（原生情绪 · 中文最强）—— 环境已就位，权重未下载（如实标注）**

- 能力（对照 `indextts/infer_v2.py` 源码）：情绪向量 `emo_vector`（8 维：高兴 / 愤怒 / 悲伤 / 恐惧 / 反感 / 低落 / 惊讶 / 平静）、情绪权重 `emo_alpha`（0~1.2，向量分支内部按 0~1 裁剪）、情绪参考音 `emo_audio_prompt`、情绪文字指令 `emo_text`（需额外加载 Qwen 情绪模型）；参考音定音色，情绪向量 / 情绪参考音定情绪，即「同一把嗓子按内容变情绪」。
- 已就位：源码 `data\engine_packs\indextts2\src\index-tts`（227 个文件、2.42 MB，`indextts\infer_v2.py`、`gpt\model_v2.py`、`checkpoints\pinyin.vocab` 均在；走 jsDelivr 逐文件下载，避开 codeload 27 KB/s 的龟速）；**独立 venv** `data\engine_packs\indextts2\venv`（torch 2.8.0+cpu、torchaudio 2.8.0、transformers 4.52.1，与共享底座隔离，不与 F5 的 torch 2.16 + transformers 5.24 打架；`engine_pack.pack_python(pid)` 会优先用包内 venv）。
- **未完成**：主权重（约 3.6 GB）+ 辅助模型 w2v-bert-2.0 / MaskGCT / campplus / BigVGAN（约 2.9 GB）共约 6.8 GB **没有下载**；本机 8 GB 内存（光加载 F5 的 1.35 GB 权重就一度 0xC0000005 崩溃，关掉无关进程腾出 2 GB 才成功）+ 2 核 CPU 基本跑不动 IndexTTS2。所以界面上它显示 `⬇未下载`、`— 未验证出声`，**不进实测榜、不盖已过检验章**；有 16 GB 内存或独显的机器在面板里点「下载并安装」即可继续。

**4. 共享底座与体积**

- 共享底座 `data\engine_packs\runtime`：便携 Python 3.11.10 + `torch 2.16.0+cpu` + `torchaudio 2.11.1+cpu` + numpy / scipy / soundfile / librosa / huggingface_hub / modelscope，本机实测 1,867 MB（全部在 exe 外）。镜像：`pypi.tuna.tsinghua.edu.cn`（约 2.2 MB/s）、`hf-mirror.com`（约 2.2 MB/s）。
- **exe 体积**：v1.7.0 的 75,013,029 字节 → v1.8.0 **75,062,084 字节（71.6 MB，MD5 `3F38AD96F093B3DCD7F8E7E8436ED33D`）**，只增加 49 KB（`engine_bridge/` 的 Python 脚本 + 引擎包面板代码），**远低于 100 MB 上限**；`TTS-Lab.spec` 只多打了 `engine_bridge` 一个 datas。

**5. 验证与踩过的坑**

- 自动化巡检 `scripts\_emo_ui_test.py` 全部 PASS，新增 6 项断言：两个子页签、引擎包列表 2 行、实测榜 ≥1 条真实出声记录、情绪按键能查到同说话人的情绪参考音（`happy` → `emo-zh-happy.wav`）、F5-TTS 出现在情绪页模型下拉、底座状态文字正常。
- `scripts\_pack_f5_test.py`：端到端子进程链路（自检 → 起 worker → 加载 1.35 GB 权重 → 合成 → 存 wav → 校验非静音）。
- 修掉的 3 个真 bug：① `check_ready()` / `badge()` 把 `state()["runtime"]` 当字典用（它实际是 bool）→ 一直报「底座没装好」；② F5 权重实际落在 `ckpt\F5TTS_v1_Base\` 子目录而自检 / 后端按扁平路径找 → 加了双路径兼容；③ torchaudio 2.11 音频 I/O 依赖 FFmpeg 7 DLL → 用 soundfile 顶替。
- 环境提醒：`data\emotion_bench.json` 记录实测榜；`data\engine_packs\<pack>\installed.json` 记录「已安装 / 已过检验」。

## v1.7.0 新增（2026-12-23）—— 第 8 页签「🎭 情绪 / 台词」（A 档）

**先说清楚边界**：环境变量只能保存默认值，不能让原本没有情绪能力的模型自动变得有感情。当前 sherpa-onnx 底座里的 VITS / Piper / Matcha / Kokoro / KittenTTS 0.8 / Supertonic / Pocket / ZipVoice **都没有情绪输入参数**，所以本版做的是「先分析文本 → 把情绪和重读标记写进脚本 → 不支持的模型用**近似效果**，原生支持的模型给出可直接复制的标记 / 参数对照」；界面每个位置都明确标注「⚠ 近似效果，不是原生情绪」。

**1. 文本情绪分析（app/emotion.py，纯规则、0 新增依赖）**

- 把一段文字按句末标点（。！？!?…换行）拆成朗读小段，长句（>44 字）再按逗号 / 分号拆；逐句输出结构化脚本（字段与示例一致）：
  `{"text": "太好了！", "emotion": "happy", "intensity": 0.74, "emphasis": [], "rate": 1.04, "pitch": 1.6}`
  `{"text": "我们终于赶上了。", "emotion": "happy", "intensity": 0.5, "emphasis": ["终于"], "rate": 1.03, "pitch": 1.1}`
- 9 种情绪：平静 `neutral`、开心 `happy`、兴奋 `excited`、悲伤 `sad`、生气 `angry`、惊讶 `surprised`、温柔 `gentle`、紧张 `nervous`、沉思 `contemplative`；依据中英关键词词典 + 强情绪词加权 + 标点线索（！！、？？、……）+ 程度副词 + 英文全大写词；带「！」也不会把「快躲起来！」这类危险句误判成开心（强情绪词额外 +1.2）。
- 重读词自动挑：引号里的词 + 「终于 / 一定 / 真的 / 竟然 / 必须 / 千万 / never / really…」等，最多 3 个；**界面逐句可改**：情绪下拉、强度、重读词（逗号分隔）、语速、音高，点「应用修改到选中句」；另有「重置单句为平静 / 全部重置为平静 / 删除选中句」。
- 脚本 JSON 可导出、导入、一键复制；内置 8 条预设台词（中文 6 + 英文 2）。

**2. 模型适配层：近似合成（sherpa-onnx 通用）**

- `rate` → 合成语速（0.5–2.0）；`pitch` → 按半音做重采样移调，同时反向补偿语速保持时长（会连带改变共振峰，属近似，限制 ±4 半音）；**重读词单独切出来慢读 0.8x + 升高 1 个半音 + 响度 ×1.32 + 前后 35 ms 小停顿**，再拼回整句，能明显听出重音；情绪响度增益 0.86–1.16；句间停顿按句末标点 × 情绪停顿倍率（悲伤 ×1.35、兴奋 ×0.75、紧张 ×0.70…）。
- 「▶ 试听情绪脚本（全部句子）」「▶ 仅试听选中句」「**A/B 对照（原声 vs 情绪脚本）**」三种模式；结果写入独立的「情绪听感记录」，不污染原试听台的听感记录；双击任意一行重播，A/B 会依次连播两条。
- 环境变量只作默认值：`TTS_EMOTION=0/1`（默认启用）、`TTS_EMOTION_STRENGTH=0.0~1.0`（默认 0.8）；界面上的「启用情绪脚本」勾选框与「总强度」滑块为准。关闭后按中性原声合成。
- 选了 ZipVoice 克隆模型时，本页右上「克隆参考音」可直接挑内置情绪参考音（如「情绪·中文·开心」）来表达情绪，参考文本随参考音自带。

**3. 原生支持情绪 / 重读的模型对照（A 档只做预览，B 档再做独立引擎包）**

点「原生标记预览 / 支持对照」打开对照窗口，左侧 5 个后端，右侧把**当前脚本**实时转成各自的标记 / 参数并可复制：

| 后端 | 原生能力 | 核对状态 |
|---|---|---|
| KittenTTS 2（kittenml） | `[joyful]` 等 10 种情绪标签、`<laugh>` 等 10 种语气动作、`(((重点词)))` 重读；中文用 `voice="Chinese"` + `normalize=False` | 已对照仓库 docs/voices-and-expression.md；与现有 KittenTTS 0.8 ONNX 不是同一套运行方式 |
| IndexTTS2 / 2.5 | 8 维情绪向量 `emo_vector=[happy, angry, sad, afraid, disgusted, melancholic, surprised, calm]`、`emo_alpha`、`emo_text`、`use_emo_text`、语速 `duration_factor`、情绪参考音 `emo_audio_prompt` | 已对照仓库 README；PyTorch，需 B 档独立引擎包 |
| CosyVoice / CosyVoice3 | instruct 自然语言指令控制情绪 / 语速 / 方言 | 仓库公开能力，本机未实测 |
| Qwen3-TTS | 自然语言指令控制音色、情绪与节奏（中英） | 参考项目，本机未实测 |
| fish-speech / OpenAudio S1 | 括号标记 `(angry)` `(sad)` `(excited)` `(whispering)` 等 | 仓库公开语法，具体标签以仓库为准 |

**4. 情绪参考音库（新增 12 段，内置共 16 段）**

- 用软件自己的模型 + 上面的情绪近似层合成：中文 6 段（小雅 int8）、英文 6 段（Piper amy），每种语言各 平静 / 开心 / 生气 / 悲伤 / 惊讶 / 温柔，4.2–6.2 秒，22.05 kHz 单声道 PCM16，共约 2.3 MB，随 exe 打包；在「克隆 / 声音复刻 → 参考音库」里以「情绪·中文·开心」等名字显示（✅内置，不可删），每段 `.wav` 与 `.txt` 逐字对应，ZipVoice 可直接拿去当参考音。
- 生成脚本：`scripts/_make_emotion_refs.py`（可单独重做某段）。

**5. 隔离与回归验证**

- 情绪页签完全独立：自己的模型下拉、参考音下拉、文本、脚本、结果显示；不改动原有 7 个页签的文本库、推荐目录、模型档案、排行榜、克隆数据。
- 自动化巡检 `scripts/_emo_ui_test.py` 全部 PASS（8 页签、16 段内置参考音、分析 2 句、脚本 6 字段、「终于」被标重读、逐句编辑 / 重置、JSON 往返与导入导出、5 个原生后端预览与复制、中文全部句 / 当前句 / A/B 合成出声非静音、TTS_EMOTION 关闭走中性原声、英文 amy 情绪合成、ZipVoice + 情绪参考音合成、原听感记录未被污染）。
- 回归：`scripts/_clone_ui_test.py` 全部 PASS（基线从 7 页签 / 4 段内置更新为 8 页签 / 16 段）；`scripts/_fullbot.py` 全按钮巡检 `ERRORS: 0`；打包后 exe 实测 `--ui-smoke`、`--selftest`、新增的 `--emo-auto`（冻结态下分析 + 合成 + 16 段参考音检查）全部 exit 0。
- 体积：v1.6.0 的 72.6 MB → v1.7.0 **75.0 MB（75,013,029 字节，MD5 `1D3219FC680E7BBC50CF3C8F8C88D261`）**，只增加约 2.4 MB（12 段情绪参考音 WAV 约 2.3 MB + emotion.py），**没有引入 torch / jieba / tokenizers 等新依赖**；原生情绪模型（IndexTTS2、KittenTTS 2 等）仍是可选独立引擎包（B 档），不塞进 exe。

## v1.6.0 新增（2026-12-19）—— 第 7 页签「🎙 克隆 / 声音复刻」

**1. 克隆为什么要「参考音频 + 对应文字」**

GPT-SoVITS、CosyVoice、F5-TTS、IndexTTS、Spark-TTS、Chatterbox 这些克隆类模型要让它们出声，必须同时给「一段参考音频 wav + 这段音频的逐字文本」；只加载模型是合成不了的。本软件里能直接听的一档是 sherpa-onnx 的纯 ONNX 克隆结构：**ZipVoice**（中英双语，约 1127★，Apache-2.0）和 **Pocket TTS**（英文，软件内置一段参考音，下载完直接听）。软件自带 4 段内置参考音（用软件自己的模型合成），也可以自己导入 / 现场录音。

**2. 新增引擎：ZipVoice（中英双语克隆，纯 CPU ONNX）**

- 识别规则：目录里有 `encoder` + `decoder` + `tokens.txt`、没有 `lm_main` / `text_conditioner` → `zipvoice`，语言标为「中英混合」；词典自动合并 `lexicon-en-us.txt` 与 `lexicon.txt`。
- 下载：在「克隆目录（可下载）」里点下载，从 GitHub release 拉压缩包（int8 约 104 MB）解压，再自动补齐共享文件 `vocos_24khz.onnx`（约 52 MB 声码器）与 `lexicon-en-us.txt`（约 6 MB 英文词典），解压后约 161.7 MB；压缩包内自带 `espeak-ng-data`，**不额外打进 exe**。
- 合成：`engine.ZipVoiceTTS` 把「读当前参考音频 + 它的文字 → 生成」包装成普通 `generate()` 调用，克隆页签选哪段参考音就用哪段；没有参考音或文字为空时给出中文提示，不会静默失败。
- 「修复模型文件」对 ZipVoice 单独走共享文件校验补齐（GitHub release 不走 HF 校验，不会误报「找不到仓库」）。
- 实测（ZipVoice 蒸馏 int8，本机 i5-6200U / 2 线程，3 句：中文 / 英文 / 混合）：平均 RTF 3.82，首字约 6.8 秒，音色相似近似分 99.1，缺口分 100，内存峰约 713 MB，综合分 79.7 —— 克隆类里第一。老双核笔记本上偏慢，4 核以上会明显更快。

**3. 克隆模型目录：可下载 6 档 + 仅档案 16 条**

| 分类 | 模型 | 体积（解压后） | 说明 |
|---|---|---|---|
| 克隆·混合 | ZipVoice 蒸馏 int8（首推） | 161.7 MB | 104 MB 压缩包 + 声码器 + 英文词典；已实测可听 |
| 克隆·混合 | ZipVoice 蒸馏 fp32 | 513.3 MB | 音质档，体积较大 |
| 克隆·混合 | ZipVoice 蒸馏（全精度） | 663.0 MB | 全精度权重 |
| 克隆·混合 | ZipVoice 基础版 | 662.9 MB | Flow Matching 原版 |
| 克隆·英 | Pocket TTS int8 | 93.8 MB | 已实测可听，软件内置参考音；权重 CC-BY-4.0（可商用需署名） |
| 克隆·英 | Pocket TTS fp32 | 160.4 MB | 音质档 |

- 目录里每条都带语言标签与分类前缀：`[克隆·混合]` / `[克隆·英]`，不会和中文 / 英文 / 混合档案混在一起（克隆模型不进原「模型档案」与原「模型排行榜」）。
- 另 16 条是 PyTorch 源码工程（GPT-SoVITS、CosyVoice、F5-TTS、IndexTTS、Spark-TTS、Chatterbox、XTTS、Bark、Tortoise、Zonos、OpenVoice 等），只作调研档案，标「仅档案·听不了」，不提供下载按钮，避免下载了却跑不起来的坑。

**4. 克隆排行榜（独立，不与中文 / 英文榜混排）**

- 「克隆排行榜」子页分两张表：**克隆实测榜**（只列本机真实下载、真实合成过的模型，6 行里 2 行有实测分：ZipVoice 蒸馏 int8 79.7、Pocket TTS int8 71.8；含速度、缺口分、**音色相似（近似）**、内存、综合分）和**克隆调研榜**（22 行，按 GitHub 星标、开源许可、CPU 可跑性、依赖体积给推荐分，标出「已实测 / 仅档案·听不了」）。
- 「音色相似（近似）」算法：合成音频与参考音分别算对数 Mel 谱的均值 + 标准差向量做余弦相似度（0–100，自己和自己比 = 100）。只作为「像不像同一个人」的近似参考，不是训练过的说话人验证模型。
- 克隆榜可一键导出 CSV。

**5. 参考音库（内置 4 段 + 导入 / 录音 / 转换 / 校验）**

- 内置 4 段（软件自己的模型合成，22.05 kHz 单声道 PCM16，共约 0.7 MB，随 exe 携带）：`builtin-zh-female`（小雅 int8，6.90 秒）、`builtin-zh-male`（朝文 medium，6.72 秒）、`builtin-en-female`（Piper amy，4.15 秒）、`builtin-en-male`（Piper ryan，3.97 秒）；中文两段文字相同，英文两段文字相同且都是 19 词。
- 导入：支持 WAV / FLAC / MP3 / OGG（新增 soundfile 库，约 3 MB 已打进 exe）；M4A / AAC 需要系统装有 ffmpeg，没有会给出中文说明。导入后自动去首尾静音、超过 20 秒截到 15 秒、自动判断中英文、转成 22.05 kHz 单声道标准 WAV。
- 录音：软件内现场录音，上限 15 秒（Windows MCI，16 kHz / 16 bit / 单声道），录完自动保养成参考音。
- 体检：给出时长、采样率、是否静音 / 削波、字数或词数与语速是否匹配的警告；对应文本可随时修改（改过会标「已手改」）。
- 参考音数据存在 `data/clone_refs/`（`<id>.wav`、`<id>.txt`、`index.json`），可在列表里删除自己导入或录的，内置 4 段保护不可删。

**6. 克隆文本库（独立于原文本库）**

- 克隆试听新增 3 个分类共 12 条：`克隆·中文` 4 条、`克隆·英文` 4 条、`克隆·中英混合` 4 条；原 14 个分类（新闻、小说、演讲、绕口令、英文、混合……）一条没动；克隆文本也支持自定义保存。

**7. 全界面「是否已下载」标识**

- 左栏「推荐模型」、「模型档案」中文表、英文 / 混合档案表、「克隆目录」全部新增「状态」列：`✅已下载` / `未下载` / `仅档案·听不了`；模型下拉框里已下载的模型名字前加 `✅已下载 · `。
- 顶部提示改为三段计数：`中文 x ｜ 英文/混合 y ｜ 克隆 z`；选中克隆模型会自动切到「🎙 克隆」页签并选好语种。
- 「支持范围」弹窗更新为**七类**，补上 ZipVoice（含参考音与共享文件说明）和克隆数量。

**8. 回归验证（不动老功能）**

- 克隆页签自动化巡检：全部 PASS（页签 7、克隆子页 5、内置参考音 4、克隆目录 22 行、克隆实测榜 6 行、克隆调研榜 22 行、克隆文本 4/4/4、OOV 缺口字标红、FLAC 导入 → 转 WAV → 删除、Pocket 克隆试听出声、支持范围弹窗、CSV 导出）。
- 原有全按钮巡检机器人：`ERRORS: 0`；中文榜 21 行 / 4 个实测分（华言 93.2、Matcha 91.8、小雅 85.5、繁宸 77.4）、英文实测榜 50 行、英文调研榜 24 行、推荐模型 44 条、中文档案 21 行、英文档案 49 行、环境档案 70 条，均与 v1.5.0 基线一致。
- 打包后体积：v1.5.0 的 70.5 MB → v1.6.0 约 72.6 MB（72,599,625 字节，比 v1.5.0 多约 2.1 MB；增量主要来自 soundfile / libsndfile 与 4 段内置参考音，未包含未下载的 ZipVoice 模型与 espeak-ng-data 副本）。

## v1.5.0 新增（2026-12-19）—— 方案 A：纯 ONNX 扩展

**1. 新增 7 个模型（全部真实下载、真实合成、真实测评入库）**

| 分类 | 模型（仓库） | 引擎 | 体积 | 采样率 / 音色 | 默认线程实测 RTF | 综合分 | 许可 |
|---|---|---|---|---|---|---|---|
| 英文·超轻量 | `csukuangfj2/kitten-nano-en-v0_8-int8` | KittenTTS（ONNX） | 28 MB | 24 kHz / 8 音色 | 0.63 | 89.4 | Apache-2.0 可商用 |
| 英文·轻量 | `csukuangfj2/kitten-micro-en-v0_8` | KittenTTS（ONNX） | 45 MB | 24 kHz / 8 音色 | 0.65 | 88.7 | Apache-2.0 可商用 |
| 英文·音质档 | `csukuangfj2/kitten-mini-en-v0_8` | KittenTTS（ONNX） | 82 MB | 24 kHz / 8 音色 | 1.33 | 83.2 | Apache-2.0 可商用 |
| 英文·高速 | `csukuangfj2/sherpa-onnx-supertonic-tts-int8-2026-03-06` | Supertonic（ONNX） | 96 MB | 44.1 kHz / 10 音色 | 0.14（首字约 1.4 秒） | 94.0 | MIT 可商用 |
| 英文·高音质 | `csukuangfj2/sherpa-onnx-supertonic-3-tts-int8-2026-05-11` | Supertonic 3（ONNX） | 145 MB | 44.1 kHz / 10 音色 | 0.34（首字约 3.5 秒） | 89.3 | MIT 可商用 |
| 英文·克隆式 | `csukuangfj2/sherpa-onnx-pocket-tts-int8-2026-01-26` | Pocket TTS（ONNX） | 198 MB | 24 kHz / 1 音色 | 0.70（首字约 3.5 秒） | 83.8 | 代码 MIT / 权重 CC-BY-4.0，可商用需署名 |
| 中英混合 | `MiaoMint/MeloTTS-ONNX#onnx_exports/zh` | VITS（MeloTTS ONNX 导出） | 177 MB（模型 170 + 词典 7） | 44.1 kHz / 1 音色 | 0.83（首字约 5 秒） | 78.2（缺口分 93.1） | MIT 可商用 |

- 7 个模型全部写入：试听台左栏「推荐模型」（英文 35 + 中文 9 = 44 个）、「英文 / 混合 · 模型档案」（49 条）、「英文 / 混合 · 实测榜」（50 行中 29 个有实测分）、「英文 / 混合 · 调研榜」（24 行，新增 Supertonic、Pocket TTS 两行）、「环境要求」共 70 条（新增 7 条均为「开箱即用 / 内置」）。
- 英文实测榜当前前 6 仍是 Inflect Nano 96.5、Piper kathleen-low 95.8、danny-low 95.7、ryan-medium 95.6、amy-low 95.5、amy-medium 95.3；Supertonic v1.6 以 94.0 排第 12、Kitten Nano 89.4 排第 16、Supertonic 3 89.3 排第 17、Kitten Micro 88.7 排第 18、Pocket 83.8 排第 25、Kitten Mini 83.2 排第 26、MeloTTS zh 78.2 排第 27。中文榜保持 21 行 / 4 个实测分不变（华言 93.2、Matcha 91.8、小雅 85.5、繁宸 77.4）。
- 没有可靠公开 ONNX 导出的 PaddleSpeech VITS、ChatTTS ONNX 没有加入；试听台仍只收「下载完就能听」的模型。

**2. 共享底座与前端依赖已打进 exe，不用另装任何环境**

- 已打包进单文件 exe：sherpa-onnx 2.0.2（含新结构 Kitten / Supertonic / Pocket 与 VITS / Matcha / Kokoro 支持）、`onnxruntime.dll`（约 17 MB）、numpy、onnx、`espeak-ng-data`（约 18 MB，解压后）、CMU 英文词典（压缩约 0.86 MB）、Pocket 内置参考音 `pocket_en_ref.wav`。
- 不包含 Torch / CUDA / 显卡驱动，纯 CPU 即可运行；exe 体积约 67 MB（70,538,007 字节），比 v1.4.3 的 61.5 MB 只增加约 9 MB。
- `TTS-Lab.spec` 已补 `app/assets/espeak-ng-data` 与 `app/assets/refs` 两个资源目录；已用打包后的 exe 对 Kitten / Supertonic / Pocket / MeloTTS 各实际合成一次，WAV 均非静音、时长正常。

**3. 引擎识别与装配扩展**

- `detect.py` 新增 KittenTTS（`voices.bin` + 目录/文件名含 kitten）、Supertonic（`tts.json` + `unicode_indexer` / `voice.bin` + 4 个 ONNX 分片）、Pocket TTS（`lm_main` / `lm_flow` / `text_conditioner` / `decoder` / `encoder` + `vocab.json` / `token_scores.json`）三类识别；MeloTTS ONNX 导出按 VITS + 词典判定为中英混合。
- `engine.py` 新增 `kitten` / `supertonic` / `pocket` 三个配置分支：Kitten 首次试听自动把内置 `en_lexicon.txt.gz` 释放成 `lexicon.txt`；Pocket 使用内置参考音与固定提示文本 `This is a reference voice for testing.` 包装成普通 `generate()` 调用；英文/混合模型缺少 espeak 数据时回退到 exe 内置 `espeak-ng-data`。
- 新增 `app/assets/refs/pocket_en_ref.wav`（50,220 字节，16 kHz / 1.568 秒，由内置 Piper 英文音色合成）。

**4. 下载器支持仓库子目录**

- 支持三种写法：`作者/仓库#子目录`（如 `MiaoMint/MeloTTS-ONNX#onnx_exports/zh`）、`作者/仓库/子目录`、Hugging Face `/tree/main/子目录` 链接。
- 只下载指定子目录文件并平铺到 `models/<仓库名>-<子目录>`（MeloTTS 只下中文版 177 MB，不再整仓下载 1 GB+）；自动跳过 `espeak-ng-data/` 与 `test_wavs/`；「修复模型文件」同样支持子目录源。
- hf-mirror API 返回 429 限流时，自动按 `Retry-After` 退避重试（最多 4 次：6 / 12 / 18 / 24 秒）。

**5. 支持范围说明更新为六类**

- 弹窗说明已更新：能听 = VITS/Piper（含 Coqui / Inflect / MeloTTS ONNX）、Matcha-icefall、Kokoro、KittenTTS、Supertonic / Supertonic 3、Pocket TTS 六类纯 CPU ONNX 结构；共享底座已打进 exe；原先“KittenTTS 暂未装配”等旧话术已移除。
- 体积范围：约 16 MB（Inflect nano）～ 430 MB（Kokoro 多语种 fp32）；A 档新结构 28 MB（Kitten Nano）～ 198 MB（Pocket）。

**6. 回归验证**

- 全按钮巡检机器人：`ERRORS: 0`；覆盖 35 个已下载模型、全部推荐项、网址点击、调研榜、线程提示、英文测评。
- 界面全链路（选模型 → 等加载 → 点「试听当前模型」→ 生成 wav → 播放）：Kitten Nano / Micro / Mini、Supertonic、Supertonic 3、Pocket、MeloTTS zh 共 7 个全部 `ALL_OK`。
- 打包后 exe 验证：`--ui-smoke` 退出码 0、`--ui-auto`（界面选模型→合成→写入结果）退出码 0；`--selftest` 对 Kitten / Supertonic / Pocket / MeloTTS 四个模型合成 WAV 峰值分别为 23839 / 7923 / 18098 / 8803（16-bit PCM，非静音）。

## v1.4.3 新增（2026-12-19）

**1. 英文 / 中英混合推荐列表扩充：9 → 28 个，每个都真实下载并合成验证过「试听台能出声」**
只加能听的技术结构（sherpa-onnx 的 ONNX 包：VITS/Piper、Matcha、Kokoro），不能听的 PyTorch 工程一律不加。新增 19 个：

| 类型 | 新增模型（仓库 `csukuangfj/…`） | 实测采样率 / 音色 | 下载体积 | 默认线程 RTF |
|---|---|---|---|---|
| 英文·超轻蒸馏 | `vits-inflect-en-nano-v2`（Inflect 3.96M，Apache-2.0） | 24 kHz / 1 | 16 MB（+词典 4 MB） | 0.13 |
| 英文·超轻蒸馏 | `vits-inflect-en-micro-v2`（Inflect 9.36M，Apache-2.0） | 24 kHz / 1 | 38 MB（+词典 4 MB） | 0.34 |
| 英文 Piper 女声 | `vits-piper-en_US-amy-medium` | 22.05 kHz / 1 | 63 MB | 0.12 |
| 英文 Piper 男声 | `vits-piper-en_US-ryan-medium`（非商用条款） | 22.05 kHz / 1 | 63 MB | 0.11 |
| 英文 Piper 女声 | `vits-piper-en_US-lessac-high` | 22.05 kHz / 1 | 114 MB | 0.84 |
| 英文 Piper 男声 | `vits-piper-en_US-danny-low` | 16 kHz / 1 | 63 MB | 0.10 |
| 英文 Piper 女声 | `vits-piper-en_US-kathleen-low` | 16 kHz / 1 | 63 MB | 0.10 |
| 英文 Piper 女声 | `vits-piper-en_US-hfc_female-medium` | 22.05 kHz / 1 | 63 MB | 0.14 |
| 英文 Piper 玩梗音色 | `vits-piper-en_US-glados-high`（GLaDOS 机械女声） | 22.05 kHz / 1 | 114 MB | 0.94 |
| 英文 Piper 女声 | `vits-piper-en_US-ljspeech-high` | 22.05 kHz / 1 | 114 MB | 0.82 |
| 英音 Piper 男声 | `vits-piper-en_GB-alan-medium` | 22.05 kHz / 1 | 63 MB | 0.14 |
| 英音 Piper 女声 | `vits-piper-en_GB-jenny_dioco-medium` | 22.05 kHz / 1 | 63 MB | 0.15 |
| 英音 Piper 女声 | `vits-piper-en_GB-cori-high` | 22.05 kHz / 1 | 114 MB | 0.93 |
| 英音 Piper 多说话人 | `vits-piper-en_GB-vctk-medium` | 22.05 kHz / **109 音色** | 77 MB | 0.17 |
| 英文 Piper 多说话人 | `vits-piper-en_US-arctic-medium` | 22.05 kHz / **18 音色** | 77 MB | 0.14 |
| 英文 Coqui VITS | `vits-coqui-en-ljspeech` | 22.05 kHz / 1 | 114 MB | 0.84（首字约 8 秒） |
| 英文 Coqui VITS | `vits-coqui-en-vctk` | 22.05 kHz / **109 音色** | 122 MB | 0.85（首字约 5 秒） |
| 中英混合·蒸馏 | `matcha-icefall-zh-en`（Matcha + 16 kHz 声码器） | 16 kHz / 1 | 77 MB + 声码器 54 MB | 0.12 |
| 中英混合·量化 | `kokoro-int8-multi-lang-v1_1`（Kokoro v1.1 int8，Apache-2.0） | 24 kHz / **103 音色** | 197 MB | 3.23（首字约 8 秒） |

- 以上 19 个全部写入：试听台左栏「推荐模型」（【英】蓝 /【中英】紫）、「模型档案（英文 / 混合）」（完整档案列：语言、引擎、环境要求、底座、体积、采样率、音色、三端、商用、星标、网址、短板）、「英文/混合 · 实测榜」（真实跑完 3 条英文新闻/中英混合文本，写入 `data/bench_results.json`，当前实测榜 22 个模型有实测分）、「调研榜」（新增 Inflect v2、Coqui VITS 两行，共 22 行；Piper / Kokoro / Matcha 行同步更新了软件内可试听条目）。
- 实测榜当前前 6（默认线程、Elo 未打分时权重占位）：Inflect Nano 96.5、Piper kathleen-low 95.8、danny-low 95.7、ryan-medium 95.6、amy-low 95.5、amy-medium 95.3；中英混合：Matcha zh-en 93.4（缺口分 97.8）、Kokoro v1.1 int8 71.0（缺口分 94.7）、Melo zh_en 66.6。
- 候选里**实测不合格或不能听**的没有加入：`vits-piper-en_US-libritts-high` 合成时长异常偏短（约 1.5 秒，疑似只读了半句）；`kokoro-en-v0_19` 仓库无 ONNX；`ncnn-*` 为 ncnn 权重不能跑；其余 PyTorch 工程不在试听台能力内。

**2. 修掉一个中英混合模型的坑：16 kHz Matcha 声码器自动匹配**
Matcha 中英混读 `matcha-icefall-zh-en` 是 16 kHz 模型，以前软件只会配 22.05 kHz 声码器，加载直接报「Vocoder sample rate (22050 Hz) does not match the TTS model sample rate (16000 Hz)」。现在软件会读 Matcha onnx 元数据里的 `sample_rate`：≤16 kHz 自动下载 `vocos-16khz-univ.onnx`（54 MB，hf-mirror 优先、ModelScope/GitHub 兜底），22.05 kHz 照旧用原来的声码器，两者都缓存在 `models/_shared/`，中/英文共用不重复下载。同时自动识别：仓库名带 `zh-en` 或 Matcha 元数据语言为 Chinese+English 的模型直接标为「中英混合」，不会误进中文榜。

**3. 新增「试听台能听哪些模型 / 听不了哪些」说明（三个入口）**
- 入口：试听台左栏 ① 下方蓝色链接「❓ 试听台能听哪些模型？哪些听不了？点这里看说明」；「模型档案」中文页标题下方；「英文 / 混合」页标题下方。点开是完整清单：
  - **能听**（开箱即用）：sherpa-onnx 结构的 ONNX 包（目录有 `*.onnx` + `tokens.txt`），结构属于 VITS/Piper（含 Coqui VITS、Inflect、MeloTTS）、Matcha-icefall（自动配 22.05k / 16k 声码器）、Kokoro 三类；带 lexicon 直接用，英文 Piper/Coqui/Inflect 无词典用内置 CMU 词典自动释放；体积约 16 MB～430 MB。
  - **听不了**：PyTorch 源码工程未导出 ONNX（GPT-SoVITS、ChatTTS、Fish-Speech、CosyVoice、F5-TTS、IndexTTS、Spark-TTS、Bert-VITS2、EmotiVoice、MegaTTS3、PaddleSpeech、StyleTTS2、原版 VITS、XTTS v2 / Bark、Chatterbox、VibeVoice、VoxCPM、Qwen3-TTS、Dia、Orpheus-TTS、KittenTTS 等）；0.5B～3B 大模型/克隆类（要 6～16 GB 显存）；`ncnn-*` 权重仓库；仓库没有 `.onnx`（如 kokoro-en-v0_19）；缺 lexicon/音素数据的（如 huayan-medium）；单贴 `.onnx` 直链缺 tokens.txt；sherpa-onnx 2.0.2 新支持的 Kitten / ZipVoice / Pocket / Supertonic 结构本软件暂未装配。
  - 三秒判断法：看档案「环境要求」列（开箱即用=能听；需转 ONNX / 需显卡环境=听不了）；hf-mirror 看 Files 有没有 `.onnx` + `tokens.txt`。
- 模型档案两个页的标题提示也加了「环境要求：开箱即用=能听；需转 ONNX/需显卡=仅作档案参考」。

**4. 其它**
- 试听台左栏「推荐模型」列宽微调（名称 / 体积 / 网址），新增长名字不再挤成一团；版本号 1.4.3。
- 回归：全按钮巡检机器人 0 错误；网址/调研榜/线程/英文测评专项全通过；中文实测榜仍是原来 4 个模型、分数不变（华言 93.2 / Matcha 91.8 / 小雅 85.5 / 繁宸 77.4），中文功能未被影响。

## v1.4.2 新增与修复（2026-12-19）

**新功能**
1. **模型网址可点击**：「推荐模型」「模型档案（中文 / 英文混合）」「中文排行榜」「英文混合实测榜」「英文混合调研榜」都加了「网址」列（蓝色，点这列直接打开浏览器），推荐区说明里也有完整网址；模型档案卡底部新增「打开仓库页面」「复制地址」。GitHub 项目跳到 github.com，HF 模型跳到 hf-mirror.com（国内可直开）。只识别了网址的模型（如归档仓库）会落到可达页面，不会点了没反应。
2. **新增「英文 / 混合 · 调研榜」**：在「英文 / 混合」→「排行榜（英文 / 混合）」里，分两个子页签——
   - **调研榜（GitHub 网络口碑 · 英文 / 混合）**：22 个模型（v1.4.3 新增 Inflect v2、Coqui VITS；纯英文 9 个、中英混合 13 个），基于 2026-12-19 网上调研与 GitHub API 实测星标打分：自然度 40 + 中文/混读 15 + 轻量 CPU 20 + 社区热度 15 + 许可 10，可按「全部 / 只看英文 / 只看中英混合」筛选；点「评分口径与数据来源」可看完整方法与参考链接。
   - **实测榜（本机测评 · 英文 / 混合）**：本机测评过的英文 / 混合模型单独排名，不再和中文模型混排。
   - 两个榜都带 GitHub 网址列，双击行看完整档案与短板说明。
3. **线程改为自动**：默认「0 = 自动」，按本机**物理核心数**（上限 8）取线程，设置里可手动填；测评台线程输入框会实时显示「自动 → 本机 2 线程（2 物理核，推荐）」，填得比本机建议多时会提示「反而更慢」。详见下文「线程怎么设」。
4. **改了对口提示**：纯中文模型选英文文本（或英文模型选中文文本）时，词表覆盖提示下方会追加「当前是纯中文/纯英文模型，另一语种可能读不准或不读」提醒。
5. **自选仓库模型也能上实测榜**：不在内置档案里、自己粘贴仓库下载并跑过测评的模型（如 `vits-piper-en_US-lessac-low`），会按下载来源找回仓库网址补进实测榜，双击可看实测详情卡，不再出现「测了却没上榜」。

**修掉的问题（巡检全部按钮后逐项确认）**
- 推荐模型说明把「体积」误写成「下载量」→ 已改回体积并附完整网址；
- 非推荐清单下载的模型（如 lessac-low、keqing）明明带 ONNX 却被标「需转 ONNX」→ 改为按「是否已有 ONNX」判定，统一显示「开箱即用」；
- 快速切换模型时，加载完成的采样率/说话人数会串到新模型上 → 回调带上模型身份，过期的直接丢弃；
- 点了「停止」后，已合成完的条目仍会自动播放 → 取消后只提示「已停止（已完成 N 条，未自动播放）」；
- 「全部对比」把中文、英文、混合模型混在一起喂同一段文本 → 改为按当前模型语种筛选（同语种 + 混合）；
- 测评的「首段延迟」以前恒等于整句耗时 → 进度回调真正接入，华言 x_low 首段从整句降到约 0.28 秒（VITS 类模型的耗时按首段音频回调计时）；
- 测评首段回调参数写错，真跑测评时会抛异常中止 → 已修（v1.4.2 实测英文 amy / lessac-low 与 MeloTTS zh_en 写入实测榜）；
- 粘贴 GitHub `/releases/`、`/blob/`、`/raw/`、`/archive/` 链接或 `.onnx` 直链时被当成整包仓库 → 改判为压缩包直链；
- 「清空测评结果」后排行榜不刷新、下载完成后排行榜不刷新 → 已补；
- 模型档案/英文档案没选中行就点按钮时没有任何反应 → 改为弹窗提示；档案卡里的仓库地址变为蓝色可点；
- 测评台表格里额外行的行号可能和已有行冲突 → 已加后缀去重；
- 盲听窗口关掉后定时回调仍会调到已销毁控件 → 已检查窗口是否存在；盲听挑不到相同变体时会自动回退；
- 评测中途取消会报错并把半截数据入库 → 取消时直接返回「已取消」，不入库不报错；
- 修正后已用真实测评写入英文/混合实测榜：Piper 英文 amy-low、lessac-low 与 MeloTTS zh_en（中英混合）。

## v1.4.1 修复与改进（2026-12-19）

针对「别人机器上声卡自检能听到滴滴两声、模型也下载了，但点试听没声音」和「找不到修复/自检按钮」两个反馈：

1. **播放通道换成可校验的三级回退**：先用 MCI（能查是否真的进入 playing 状态，失败有错误码）→ 不行退 winsound → 再不行直接调系统默认播放器。任何一级失败都会在界面弹窗写明原因，并把音频文件路径给出来（双击就能听），不再出现「状态栏说在播、实际没声」。
2. **播放按钮/合成结果全程写日志**：`outputs/运行日志.txt` 记录每次启动（exe 路径、屏幕尺寸、音频设备数）、合成（变体、采样率、时长、耗时、原始峰值、是否自动增益）、播放（用的哪条通道、wav 参数、失败原因）。顶部「查看运行日志」可直接打开，遇到问题把这份日志发回来就能定位。
3. **自动增益**：模型原生输出峰值低于 0.25（偏小声、听起来像没声）时自动放大到 0.9 峰值，听感记录下方会写「已自动放大 N 倍」；原本够响的模型不做任何处理。
4. **多变体自动回退**：模型目录里同时有 int8 / fp16 / fp32 时，首选变体如果加载失败或合成出空音频/静音，自动换下一个变体再试，成功后在状态栏提示「首选模型文件没出声，已自动改用 xxx 并继续合成」。
5. **消息队列防崩**：以前队列里任何一条消息处理出错（或取消下载）都会让轮询循环停掉，界面表现为「按钮点了没反应、试听永远不出声」；现在每条消息独立容错，出错写日志并继续跑。
6. **「修复模型文件」「声卡自检」放进顶部常驻工具栏**：在所有 6 个页签、任何窗口尺寸下都看得到；左栏 ③ 的按键行改为优先布局，窗口变矮时自动收紧推荐列表行数，保证按键不被裁掉；窗口尺寸按屏幕大小自适应（小屏笔记本/高 DPI 不再把按钮挤出屏幕）。
7. **下载提速**：sherpa-onnx 2.x 已经不用 `espeak-ng-data`，下载时自动跳过该目录的 350+ 个碎文件（约 18 MB），英文 Piper 模型从 360 多次请求降到 7 次，国内镜像下快很多；已下载目录里的旧文件不受影响。
8. **地址识别补漏**：`https://hf-mirror.net/...` 链接以前会被当成压缩包直链，现已正确识别为 HF 仓库。
9. **非推荐列表模型实测通过**：`csukuangfj/vits-zh-hf-keqing`（中文 VITS，804 说话人，138 MB）与 `csukuangfj/vits-piper-en_US-lessac-low`（英文 Piper，63 MB）点「下载并自动识别」→ 试听，均能识别、出声、自动切对文本库。

## 八个页签（v1.7.0 新增第 8 个「🎭 情绪 / 台词」）

### ⑧ 情绪 / 台词（v1.7.0 新增，与中文 / 英文 / 混合 / 克隆隔离）
- 页内从上到下：选试听模型 + 文本 →「① 分析文本 → 情绪脚本」→ 脚本表（每句可编辑情绪 / 强度 / 重读词 / 语速 / 音高，颜色区分情绪）→ 总开关（`TTS_EMOTION`）、总强度（`TTS_EMOTION_STRENGTH`）、基础语速、说话人 →「试听情绪脚本（全部句子）」「仅试听选中句」「A/B 对照（原声 vs 情绪脚本）」「原生标记预览 / 支持对照」→ 情绪听感记录。
- 当前 sherpa-onnx 模型没有原生情绪参数，本页效果是**近似**（语速 / 移调 / 重读词单独慢读加重 / 句间停顿 / 响度），界面与结果显示都明确标注；真正的原生情绪控制见「原生标记预览」里的 KittenTTS 2、IndexTTS2/2.5、CosyVoice、Qwen3-TTS、fish-speech 对照表。
- 脚本 JSON 格式：`[{"text","emotion","intensity","emphasis","rate","pitch"}, ...]`，可导出 / 导入 / 复制。
- 克隆页「参考音库」同步内置 16 段（4 段普通 + 12 段中英情绪参考音），ZipVoice 在情绪页可直接选情绪参考音朗读。

### ⑦ 克隆 / 声音复刻（v1.6.0 新增，与中文 / 英文 / 混合隔离）
- 页签内 5 个子页：**克隆试听**（选克隆模型 → 选参考音 → 选克隆文本 → 试听，试听结果显示 RTF、缺口字标色、音色相似近似分、时长）、**克隆目录（可下载）**（6 档 ZipVoice / Pocket + 16 条仅档案，带 `[克隆·混合]` / `[克隆·英]` 分类前缀和状态列）、**克隆排行榜**（实测榜 + 调研榜 + CSV 导出）、**参考音库**（内置 4 段 + 导入 / 录音 / 改文本 / 体检 / 删除）、**克隆文本库**（中文 / 英文 / 混合各 4 条 + 自定义）。
- 克隆模型不进原「模型档案」「模型排行榜」「推荐模型」列表；原中文、英文 / 混合页面完全不受影响。

### ⑥ 英文 / 混合（v1.4.0 新增，与中文隔离）
- 左栏推荐 28 个英文 / 中英混合模型（v1.4.3 由 9 个扩充而来），带语言标签：**【英】蓝底 = 纯英文**，**【中英】紫底 = 中英混合**；已下载模型列表新增「语言」列，同样蓝/紫标色，中文模型不标色。
- 模型档案、测评台、排行榜各自带语言维度：档案卡第一行标「语言」，测评台顶部有单选「中文模型（原功能）/ 英文·中英混合模型」，排行榜只列本页范围内的模型，不和中文混排。
- 英文 / 混合专用文本库 6 类：EN·新闻标题、EN·小说叙事、EN·朗读·诗歌、EN·演讲致辞、EN·绕口令·数字、EN·长文本，加「中英混合」8 条（如「AI 语音合成 TTS 模型的 benchmark 怎么看？」）。选中英文/混合模型时文本分类会自动切到对应库；选回中文模型自动回「新闻标题」。
- OOV 按**英文单词**统计：红/橙标色最小单位是一个单词而不是单个字母，缺口分同中文口径。数字（5.2、1,280.50、2026、121%）在合成前自动转写成英文读法，避免整串被词表跳过。
- 「导出报告」生成独立的 `outputs/英文混合朗读模型评测报告.html` 与 `outputs/英文混合朗读模型排行榜.csv`；盲听 A/B 在英文页用英文多音词句。

### 体积说明（为什么加英文没让 exe 暴涨）
继续用 sherpa-onnx 的 ONNX 纯 CPU 路径，**不把 18 MB 的 espeak-ng-data 打进 exe**（sherpa-onnx 2.x 已移除 espeak-ng）。英文音素化改为随包带两个压缩小文件：
- `app/assets/en_lexicon.txt.gz` ≈ 0.86 MB：CMUdict 126k 词转成 Piper tokens 的单字符 IPA 词典，首次试听英文 Piper VITS 时解压到模型目录 `lexicon.txt`（约 3.7 MB）；
- `app/assets/cmudict_words.txt.gz` ≈ 0.35 MB：英文词表，用于单词级 OOV 统计与试听标色。

两者合计 1.2 MB，exe 相比 v1.3.1 只增加约 1 MB。

### ① 试听台
1. 左栏「推荐」里挑模型 →「下载选中的推荐模型」；或在 ① 直接粘贴仓库名（`csukuangfj/vits-zh-hf-fanchen-C`）、HF/GitHub 链接、`.tar.bz2`/`.zip` 直链。
2. 下载完成后在「已下载模型」里点它，右上显示引擎、采样率、说话人数，**并在第一行标出环境要求**（见下）。
3. 文本库分 7 类：新闻标题 11 条、小说 4 段、散文诗歌 6 段、演讲 5 段、绕口令/多音字/数字 6 条、长文本 2 段、自定义。
4. **▶ 试听当前模型** 合成完自动播放；**全部模型同文对比** 用同一段文字跑所有模型并连播。
5. 「评分」记 1～5 分 + 备注，写进 `outputs/听感评分.csv`。
6. 模型文件下拉可切 int8 / fp16 / fp32，直接对比量化前后；187 说话人的模型可改编号或「随机音色」。
7. **文本随便改**：编辑框里的字任意替换，改完直接点试听就是新内容；想留下来点「保存为自定义文本」，它会进「自定义」分类，可删。
8. **选中模型后，编辑框会当场标出这个模型读不全的字**：红底=词表里没有、会被丢掉；橙底=有词条但音素不被识别、会读残；编辑框下方一行给出受影响字与缺口分。改字后 0.45 秒自动重标。

**没声音怎么办（v1.4.1 更新）**
- 顶部常驻工具栏（任何页签都可见）从左到右：**▶ 试听当前模型 ｜ ■ 停止 ｜ 修复模型文件 ｜ 声卡自检 ｜ 打开输出 ｜ 查看运行日志**；左栏 ③ 底部也有「修复模型文件」。
- 排查顺序：① 点「声卡自检」，听到两声滴滴说明声卡与播放通道正常（弹窗会写用的是 MCI 还是 winsound）；② 仍无声就点「修复模型文件」，等提示「修复完成」后再点「▶ 试听当前模型」；③ 还是没动静就点「查看运行日志」，把 `outputs/运行日志.txt` 发回来。
- 播放走 MCI → winsound → 系统默认播放器三级回退；三条都不行会弹窗给出 wav 路径，双击那个 wav 就能用系统播放器听。
- 「修复模型文件」按原仓库校验大小并补齐缺失文件（下载中断、0 字节的 .fst 都能补齐，只下坏掉的那几个）。
- 模型加载失败时会弹出提示并可直接点「自动修复」；`date/number/phone.fst` 损坏时先跳过规则文件把模型跑起来（数字日期可能读成英文），再提示修复。
- 下载时逐个文件核对字节数，不对就删掉重下，避免把半截文件当成功。

### ② 模型档案
44 个模型的完整档案卡（中文 21 条、英文 16 条、中英混合 7 条；含 GitHub 高星源码项目档案 + 可直接下载的 ONNX 权重模型）：

体积 · 底座 · 参数量 · 采样率 · 音色数 · **环境要求** · 语言（中文/英文/中英混合）· 三端可部署性（EXE/APK/WEB）· 商用许可与是否付费 · GitHub 星标 · 中文定位与短板 · 仓库地址。

英文 / 混合可下载模型（csukuangfj 源，均在 HF 镜像可拉）：vits-piper-en_US-amy-low 81 MB、lessac-medium / lessac-low 81 MB、ryan-low 81 MB（CC-BY-NC 禁商用）、en_GB-alba-medium 81 MB、en_US-libritts_r-medium 97 MB（904 音色）、matcha-icefall-en_US-ljspeech 92 MB（共用中文 Matcha 的 vocos 声码器）、vits-melo-tts-en 175 MB、vits-melo-tts-zh_en 245 MB（中英混合）、kokoro-multi-lang-v1_0 401 MB（中英混合）；GitHub 源码项目上架了 coqui-ai/TTS、rhasspy/piper、OHF-Voice/piper1-gpl、yl4579/StyleTTS2、jaywalnut310/vits、hexgrad/kokoro、myshell-ai/MeloTTS（档案参考，不能直接在本软件推理）。

**环境要求**这一列专门解决「最怕配环境」：

| 档 | 标识 | 含义 |
| --- | --- | --- |
| 开箱即用 | 绿 · 内置 | 本软件自带 ONNX Runtime，下载完点试听就能出声，不用装 Python、不用配 CUDA |
| 导出后可用 | 蓝 · 导出 | 需先在原理仓库里导出 ONNX（PyTorch + 依赖），本软件只负责跑导出后的文件 |
| 需 GPU 工程 | 灰 · GPU | 官方实现要 CUDA / 大显存，本软件跑不了，仅作档案参考 |

- 选中一行，下方显示完整说明；「复制仓库地址」「打开仓库页面」直接用；表格里的「网址」列点一下也能直接打开浏览器。
- v1.4.2 新增档案条目（GitHub 源码项目，PyTorch 工程档案参考）：Chatterbox（Resemble-AI，2.89 万★）、KittenTTS（1.73 万★）、VibeVoice（微软，5.79 万★）、VoxCPM（面壁，4.43 万★）、Qwen3-TTS（阿里，1.52 万★）、Dia（Nari Labs，1.94 万★）、Orpheus-TTS（6.4 千★）；同时按 GitHub API 2026-12-19 实测更新了各项目星标，并把 GPT-SoVITS 仓库改为迁移后的 `bilibili/GPT-SoVITS`（6.47 万★）。
- HF 那几行点「下载到试听台」就能回到页签①下载（GitHub 源码仓库不能直接在本软件跑，会弹出部署建议）。
- 参数量的算法：ONNX 字节数估算（int8 ≈ 字节数，fp32 ≈ 字节数/4），已下载模型显示实测值。

### ③ 测评台
选模型（可多选）+ 选文本组合（阶梯 5 级 / 新闻 3 条 / 小说 / 散文 / 演讲）+ 线程与重复次数 → **开始测评**。

测评台顶部有「测评范围：中文模型（原功能）/ 英文·中英混合模型」单选；切换后模型列表、文本组合、结果表都只显示对应语种，中英文结果互不混排。

勾选「自定义文本（可改写）」可以用自己写的句子测评；「从试听台同步」把编辑框里的内容搬过来。

线程默认填 0 = 自动（按物理核心数，上限 8），右侧实时显示本机推荐值；手动填的值会保存。

测量项：

| 指标 | 含义 |
| --- | --- |
| RTF | 合成耗时 / 音频时长，<1 表示比实时快；实测时的线程数记在结果里（默认自动，也可在测评台改） |
| 首段 ms | 第一段音频回调出来的时间（非流式 VITS 模型接近整句延迟，具体以引擎回调为准） |
| 参数量 M | 由 ONNX 权重字节估算 |
| OOV % | 词表覆盖缺口：字不在 lexicon，或音素里含 tokens.txt 不认识的符号（会被悄悄丢掉 → 吞字/怪音），括号里列出具体字 |
| 缺口分 | 由 OOV 换算的 100 分制：A ≥ 99.5、B ≥ 97、C ≥ 92、D < 92 |
| 截断 | 时长明显短于「应得时长」且句尾仍有满幅能量（被硬切） |
| 抖动 % | 同一句合成多次的时长相对标准差，越小越稳 |
| 内存 MB | 进程内存峰值 |
| 综合分 | 速度 25% + 准确(OOV) 25% + 稳定 15% + 轻量 15% + 盲听 Elo 20% |

结果自动存 `data/bench_results.json`，双击行看逐条文本明细。**导出报告**同时生成：
`outputs/中文朗读模型评测报告.html`、`outputs/中文朗读模型排行榜.csv`、`outputs/读音缺口对照报告.html`。

#### 被吞的字会标色（v1.3 新增）

测评台下方「读音缺口对照」把每段测试文本按字铺开着色：

- **红底**= 该字不在模型词表，引擎直接丢掉（听不出来但字没了，比如华言 x_low 丢「子、次、字」）
- **橙底**= 字在词表，但音素里有 tokens.txt 不认识的符号，读出来是残音/怪音
- 正常字保持黑色，一眼能看出「听感差」是缺字还是音质差

「导出缺口报告」生成 `outputs/读音缺口对照报告.html`，逐模型逐段列出丢字、读残字与该项得分。

### ④ 排行榜
把档案与实测合并成一张表：排名、模型、引擎、采样率、体积、参数、RTF、音色、三端、商用、星标、缺口分、综合分、Elo、**网址**。网址列蓝色，点一下直接打开模型页（GitHub 项目→github.com，HF 模型→hf-mirror.com）。

- **🎧 盲听 A/B**：随机挑两个模型、同一句多音字文本，随机顺序播放，先听 A、听 B，再投「A 更好 / B 更好 / 差不多」，投票后公布名字并按 Elo 累加（存 `data/elo.json`）。听不出区别的越多，说明这两个模型对你这套文本越接近。
- 双击任意行看完整档案卡（卡内仓库地址可点击）。
- 未测评的模型只展示档案，不给综合分。
- 本页只排中文模型；英文 / 混合模型请到「英文 / 混合」→「排行榜（英文 / 混合）」，那里分「调研榜」和「实测榜」两页签，各自独立。
- **英文/混合 · 调研榜**：不依赖本机测评，基于公开资料 + GitHub 星标（2026-12-19 实测）给出参考分；**实测榜**：只列本机跑过测评的英文/混合模型，评分口径同中文实测榜，OOV 按英文单词统计。

### ⑤ 镜像与加速（v1.3 新增）

国内直连 huggingface.co 基本会超时，这一页把「下载慢」这件事摊开处理：

- 11 条下载源清单（hf-mirror.com / hf-mirror.net / ModelScope / GitCode / gh-proxy 系 / ghfast.top 等），每条给用途、协议、备注与是否失效。
- 「测速全部」对每条拉 256 KB 实测延迟与速度，绿色=可用，灰色=不可用。
- 「复制地址」拿到手就能贴进浏览器或别的工具；「设为下载源」把它填进试听台的下载源下拉。
- 「生成模型链接」把选中的模型名按每条镜像拼出可直接复制的完整下载地址。
- 下载器本身也升级了：**4 线程 Range 分片**（大文件通常比单连接快数倍），HF 主镜像失败会**自动换下一条镜像**重试，不用人守着。

本机 2026-12-01 实测（256 KB 抽样，仅代表当时这条网络）：hf-mirror.net 96 KB/s、hf-mirror.com 74 KB/s 可用；huggingface.co 超时；gh-proxy.com 可用但只有 14 KB/s，ghfast.top 403、ghproxy.net 500、hub.gitmirror.com 域名解析失败、gh.llkk.cc 连接被重置。所以 GitHub 侧默认顺序改成 gh-proxy.com → ghfast.top → ghproxy.net → 直连。

## 线程怎么设：8 线程好还是 16 线程好？

**结论：不设 8，也不设 16，默认「自动」最好。** 软件默认 `线程 = 0（自动）`，按本机**物理核心数**取线程、上限 8；设置里手动填的数字仍然有效，但超过物理核心数时测评台会提示「超过本机建议 N，反而更慢，建议填 0」。

sherpa-onnx 的 CPU 推理在超过物理核心数之后不会更快，反而因为线程抢核/同步开销明显变慢。在本机（i5-6200U，2 物理核 4 逻辑线程）实测同一段文本的合成耗时：

| 线程数 | 华言 x_low | 小雅 int8 | Matcha 烘焙师 | Melo zh_en（中英混读） |
| --- | --- | --- | --- | --- |
| 1 | 1.29 s | 8.10 s | 2.98 s | 约 56 s |
| **2（本机自动）** | **1.04 s（最快）** | **7.39 s（最快）** | **1.58 s（最快）** | **27.8 s（3.6 s 音频，单跑）** |
| 4 | 1.49 s | 12.12 s | 2.24 s | — |
| 8 | 3.00 s | 31.48 s | 6.68 s | — |
| 16 | 5.26 s | 42.02 s | 13.60 s | — |

即：**16 线程比 2 线程慢 3～8 倍**，8 线程也已经明显变慢；物理核心越多（4 核、8 核 CPU）自动值会跟着变大，4 核机器自动用 4 线程、8 核及以上自动用 8 线程。所以问「8 还是 16」——两个都不用选，保持默认自动即可。

（表格里的数据只代表 i5-6200U 这台机器，不同 CPU 的绝对值会变，但「超过物理核数后变慢」的趋势一致。）

## 许可证与商用（表里的「商用」列）

| 结论 | 含义 |
| --- | --- |
| 可商用 | MIT / Apache-2.0 / BSD 等，免费，保留声明即可 |
| 可商用但需开源 | AGPL / GPL：通过网络提供服务也算分发，闭源商用风险高 |
| 禁止商用 | CC-BY-NC 系列：商用需单独向作者申请 |
| 需人工确认 | 仓库没给标准 SPDX 标识或未声明，默认按「保留所有权利」，商用前必须读 LICENSE 与权重卡 |

星标与许可数据来自 GitHub 公开信息（2026-11 采集），会随仓库变化，正式商用请以原文为准。

## 输出

- 合成音频：`outputs/*.wav`（16bit PCM，模型原始采样率）
- 运行日志：`outputs/运行日志.txt`（v1.4.1 新增，排障用；超 400 KB 自动转存 `.old`）
- 听感评分：`outputs/听感评分.csv`
- 测评数据：`data/bench_results.json`；盲听 Elo：`data/elo.json`；自定义文本：`data/custom_texts.json`
- 报告：`outputs/中文朗读模型评测报告.html`、`outputs/中文朗读模型排行榜.csv`、`outputs/读音缺口对照报告.html`
- 英文/混合报告：`outputs/英文混合朗读模型评测报告.html`、`outputs/英文混合朗读模型排行榜.csv`
- 试听样例：`outputs/试听样例/`（`试听样例.html` 可在浏览器直接点播，不依赖本软件）
- 模型：`models/<仓库名>/`，可整体拷给别人

## 常见问题

**提示「该仓库里没有 .onnx」或识别不出来？**
那是代码仓库（PyTorch 源码），不是可直接推理的权重。换一个带 `.onnx` 的仓库，或用推荐列表里的。

**Matcha 报声码器错误？**
删掉 `models/_shared/vocos-22khz-univ.onnx` 重新选该模型，软件会重新下载并补齐 sherpa 需要的元数据。

**合成很慢？**
CPU 推理。先看测评台线程是不是填多了——保持 0（自动）最快，填 8/16 反而慢好几倍。小雅 int8 在 x86 上比 fp32 版还慢是 int8 量化的常见现象；MeloTTS zh_en 在本机（i5-6200U）上最慢（3～4 秒音频要二三十秒），只适合短句试听，不适合长文测评。

**下载卡住、速度只有几十 KB？**
去「镜像与加速」页点「测速全部」，把最快的 HF 端点设为下载源。大文件默认 4 线程 Range 分片，HF 端点失败会自动回退到下一镜像，不需要守着。

**英文模型第一次试听要做什么？**
什么都不用做。英文 Piper VITS 仓库只带 `tokens.txt` 不带 `lexicon.txt`，软件会在第一次试听/测评时把内置的英文 IPA 词典自动解压到模型目录（约 3.7 MB，几秒完成），之后识别为 `lexicon=lexicon.txt` 直接可用。若想强制重写词典，删除模型目录下的 `lexicon.txt` 再试听即可（或设环境变量 `TTSLAB_REWRITE_LEX=1`）。

**听不出哪个字丢了？**
测评台下方「读音缺口对照」里，红底是词表里没有、被引擎静默丢掉的字，橙底是读音会残的字；每段同时给出缺口分与 A/B/C/D 等级。

**不知道自己电脑要不要配环境？**
模型档案页的「环境」列写着「开箱即用 / 导出后可用 / 需 GPU 工程」，绿色那档下载完直接能试听，不需要 Python 或 CUDA。

**想加更多模型？**
直接粘贴 `作者/仓库名`，只要仓库里有 sherpa-onnx 结构的 ONNX 权重（`*.onnx` + `tokens.txt`，可选 `lexicon.txt`、`voices.bin`）就能跑。sherpa-onnx 2.x 已不需要 `espeak-ng-data/`，下载时会自动跳过。已实测非推荐列表模型：`csukuangfj/vits-zh-hf-keqing`（中文 VITS）、`csukuangfj/vits-piper-en_US-lessac-low`（英文 Piper）都能直接下载→识别→试听。
注意：少数仓库（如 `csukuangfj/vits-piper-zh_CN-huayan-medium`）既没有 `lexicon.txt` 也没有 sherpa 2.x 可用的音素数据，属于仓库本身跑不了的类型，软件会提示模型文件问题。

**模型网址在哪里点？**
推荐列表、模型档案、排行榜都有「网址」列（蓝色、鼠标移上去变小手），点一下就用默认浏览器打开；推荐区说明里的完整网址同样可点；档案卡底部有「打开仓库页面」「复制地址」。GitHub 项目跳 github.com，HF 模型跳 hf-mirror.com（国内可直接打开）。

**英文/混合模型的排行榜在哪？**
「英文 / 混合」页签 →「排行榜（英文 / 混合）」，里面分两页：
- **调研榜**：网上调研 + GitHub 实测星标打分，20 个模型（英文 7、中英混合 13），可按语言筛选，附评分口径与数据来源（TTS Arena 盲听汇总、第三方 MOS/评测文章、GitHub API 2026-12-19 星标），是「选型参考分」；
- **实测榜**：本机跑过测评的英文/混合模型才有分数，评分口径和中文实测榜一致（速度 25% + 准确 25% + 稳定 15% + 轻量 15% + 盲听 Elo 20%）。目前已有 Piper amy-low、lessac-low、MeloTTS zh_en 的实测数据。中文排行榜只排中文模型，两边不混在一起。

**v1.4.1 在别人电脑上还是没声音，怎么反馈？**
让对方点顶部「查看运行日志」，把 `outputs/运行日志.txt` 最后 20 行发回来即可：里面有每次合成的变体/时长/峰值、每次播放用的通道（mci / winsound / shell）和具体错误码，能直接看出卡在哪一步。

## 从源码运行 / 重新打包

```powershell
python -m venv .venv313
.\.venv313\Scripts\pip install sherpa-onnx huggingface_hub numpy requests tqdm onnx pyinstaller soundfile

.\.venv313\Scripts\python main.py                    # 图形界面
.\.venv313\Scripts\python main.py --selftest models\vits-zh-hf-fanchen-C "测试一句话" out.wav
.\.venv313\Scripts\python main.py --selftest models\sherpa-onnx-zipvoice-distill-int8-zh-en-emilia "测试一句中英混合的话" out.wav [参考音.wav "参考音对应文字"]
.\.venv313\Scripts\python main.py --ui-smoke         # 建界面自检
.\.venv313\Scripts\python main.py --ui-auto          # 选模型→试听→验证成片
.\.venv313\Scripts\python main.py --bench-auto       # 测评台→排行榜自检

# 打包（单文件，使用仓库里的 TTS-Lab.spec；内含英文词典、espeak-ng-data、Pocket 参考音、
# 16 段克隆内置参考音（4 普通 + 12 情绪），以及 soundfile / _soundfile_data）
.\.venv313\Scripts\pyinstaller.exe TTS-Lab.spec --noconfirm --clean
```

打包产物在 `dist\`，复制为 `朗读模型试听台v1.8.0.exe` 后放到本目录；把 `models/`、`data/`、`outputs/` 放在 exe 同一目录即可继续用已有模型与数据（B/C 档引擎包在 `data/engine_packs/`，不进 exe）。旧版 exe（`中文朗读模型试听台.exe` v1.3.1、`中英文朗读模型试听台v1.4.0.exe`、`朗读模型试听台v1.4.1/1.4.2/1.4.3/1.5.0/1.6.0/1.7.0.exe`）保留未覆盖，可随时对照。
