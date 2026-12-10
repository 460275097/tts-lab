# 中文朗读模型试听台 v1.3

![version](https://img.shields.io/badge/version-1.3-2f6feb)
![platform](https://img.shields.io/badge/platform-Windows%2010%2F11-0078d4)
![python](https://img.shields.io/badge/python-3.10%2B-3776ab)
![runtime](https://img.shields.io/badge/inference-ONNX%20Runtime%20%C2%B7%20CPU-15803d)

一个 Windows 桌面工具，用来**真的听**中文朗读模型，并把它们的差别**量化测出来**。

输入公开模型仓库地址 → 自动下载 → 自动识别引擎（VITS / Piper / Matcha / Kokoro）→ 选文本试听 → 批量客观测评 → 综合排行榜 → 盲听 A/B 累加 Elo → 一键导出报告。

只针对**蒸馏或量化过的中文**小模型（ONNX 权重），体积从 20 MB 到 400 MB，普通笔记本 CPU 就能跑，不需要显卡、不需要配 Python 环境（用打包版的话）。

**下载**：[GitHub Releases](https://github.com/460275097/tts-lab/releases) ｜ [百度网盘（国内更快）](https://pan.baidu.com/s/5TFZIR8ifAsQIIMlYcl2KWQ)

---

## 目录

- [它能干什么](#它能干什么)
- [截图](#截图)
- [快速开始](#快速开始)
- [测评指标怎么算](#测评指标怎么算)
- [许可证与商用](#许可证与商用)
- [从源码运行 / 重新打包](#从源码运行--重新打包)
- [常见问题](#常见问题)
- [实测记录](#实测记录)

---

## 它能干什么

- **不用配环境就能听**：内置 ONNX Runtime，模型下载完点一下就能出声。
- **同一段文字横向对比**：一个模型、一句话、一次点击，所有已下载模型排队合成并连播。
- **不只是「听着还行」**：RTF、首段延迟、参数量、OOV 丢字率、截断、抖动、内存峰值，全部量化。
- **丢的字会被标出来**：同一个字在哪个模型里被静默吞掉，红底标出，不用靠耳朵猜。
- **盲听 A/B 打 Elo**：随机顺序播放两个模型，投票后按 Elo 累加，主观偏好也变成数字。
- **国内网络能下动**：11 条镜像清单 + 实测测速 + 4 线程分片下载 + 失败自动换源。

---

## 截图

### ① 试听台

![试听台](docs/screenshots/01-tingting.png)

左侧「推荐」里挑一个模型下载，或在①直接粘仓库名（`csukuangfj/vits-zh-hf-fanchen-C`）、HF/GitHub 链接、`.tar.bz2` / `.zip` 直链。下载完成后在「已下载模型」里点它，右上角就显示出引擎、采样率、说话人数和环境要求。

文本库分 7 类：新闻标题 11 条、小说 4 段、散文诗歌 6 段、演讲 5 段、绕口令/多音字/数字 6 条、长文本 2 段，外加自定义。编辑框里的字随便改，改完直接点试听就是新内容。

### ② 模型档案

![模型档案](docs/screenshots/02-catalog.png)

25 个模型的完整档案卡（14 个 GitHub 高星项目 + 11 个可直接下载的 ONNX 模型）：体积、底座、参数量、采样率、音色数、**环境要求**、三端可部署性（EXE/APK/WEB）、商用许可与是否付费、GitHub 星标、中文定位与短板、仓库地址。

选中一行，下方给出完整说明，可「复制仓库地址」「打开仓库页面」；HF 那几行点「下载到试听台」就能回到①下载。

「环境要求」这一列专门解决「最怕配环境」：

| 档 | 标识 | 含义 |
| --- | --- | --- |
| 开箱即用 | 绿 · 内置 | 本软件自带 ONNX Runtime，下载完点试听就能出声，不用装 Python、不用配 CUDA |
| 导出后可用 | 蓝 · 导出 | 需先在原理仓库里导出 ONNX（PyTorch + 依赖），本软件只负责跑导出后的文件 |
| 需 GPU 工程 | 灰 · GPU | 官方实现要 CUDA / 大显存，本软件跑不了，仅作档案参考 |

### ③ 测评台

![测评台](docs/screenshots/03-bench.png)

选模型（可多选）+ 选文本组合（阶梯 5 级 / 新闻 3 条 / 小说 / 散文 / 演讲）+ 线程数与重复次数 → **开始测评**。结果自动存 `data/bench_results.json`，双击行看逐条明细。

下方「读音缺口对照」把每段测试文本按字铺开着色：**红底** = 该字不在模型词表，引擎直接丢掉；**橙底** = 字在词表，但音素里有 tokens.txt 不认识的符号，读出来是残音。一眼能分清「听感差」到底是缺字还是音质差。

### ④ 排行榜

![排行榜](docs/screenshots/04-ranking.png)

把档案与实测合并成一张表：排名、模型、引擎、采样率、体积、参数、RTF、音色、三端、商用、星标、综合分、Elo、缺口分。

点「盲听 A/B（累加 Elo）」随机挑两个模型、同一句多音字文本，随机顺序播放，投票后公布名字并按 Elo 累加（存 `data/elo.json`）。听不出区别的越多，说明这两个模型对这套文本越接近。

### ⑤ 镜像与加速

![镜像与加速](docs/screenshots/05-mirrors.png)

国内直连 `huggingface.co` 基本会超时，这一页把「下载慢」摊开处理：

- 11 条下载源清单（hf-mirror.com / hf-mirror.net / ModelScope / GitCode / gh-proxy 系 / ghfast.top 等），每条给用途、协议、备注与是否失效。
- 「测速全部」对每条拉 256 KB 实测延迟与速度，绿色可用、灰色不可用。
- 「复制地址」直接能贴进浏览器或别的工具；「设为下载源」填进①的下载源下拉。
- 「生成模型链接」把选中的模型名按每条镜像拼出可复制的完整下载地址。
- 下载器本身也是 **4 线程 Range 分片**，HF 主镜像失败会自动换下一条镜像重试。

---

## 快速开始

### 方式一：直接跑打包版

1. 到 [Releases](https://github.com/460275097/tts-lab/releases) 下载 `TTS-Lab-v1.3.exe`（单文件，约 54 MB，无需安装）。
2. 双击运行。首次启动会在 exe 同目录建 `models/`、`outputs/`、`data/`。
3. 在「推荐」里选一个模型（推荐先试 `Piper 华言 x_low`，约 21 MB）→「下载选中的推荐模型」→ 下完点试听。

> 打包版把 `models/`、`data/`、`outputs/` 放在 exe 同一目录即可继续使用已有模型与数据。

### 方式二：百度网盘（国内下载更快）

链接：https://pan.baidu.com/s/5TFZIR8ifAsQIIMlYcl2KWQ

GitHub 打不开或下载慢的话走网盘，里面是同一份 `TTS-Lab-v1.3.exe` 与试听样例。

### 方式三：从源码跑

```powershell
git clone https://github.com/460275097/tts-lab.git
cd tts-lab

python -m venv .venv
.\.venv\Scripts\pip install -r requirements.txt

.\.venv\Scripts\python main.py
```

环境要求：Windows 10/11 + Python 3.10 及以上（开发与实测用 3.13），CPU 即可。

---

## 测评指标怎么算

| 指标 | 含义 |
| --- | --- |
| RTF | 合成耗时 / 音频时长，< 1 表示比实时快；4 线程实测 |
| 首段 ms | 第一段音频出来的时间；VITS 这类非流式模型等于整句延迟 |
| 参数量 M | 由 ONNX 权重字节估算（int8 ≈ 字节数，fp32 ≈ 字节数 / 4） |
| OOV % | 词表覆盖缺口：字不在 lexicon，或音素里含 `tokens.txt` 不认识的符号（会被静默丢掉 → 吞字/怪音） |
| 缺口分 | 由 OOV 换算的 100 分制：A ≥ 99.5、B ≥ 97、C ≥ 92、D < 92 |
| 截断 | 时长明显短于「应得时长」，且句尾仍有满幅能量（被硬切） |
| 抖动 % | 同一句合成多次的时长相对标准差，越小越稳 |
| 内存 MB | 进程内存峰值 |
| 综合分 | 速度 25% + 准确（OOV）25% + 稳定 15% + 轻量 15% + 盲听 Elo 20% |

导出的报告：

- `outputs/中文朗读模型评测报告.html`
- `outputs/中文朗读模型排行榜.csv`
- `outputs/读音缺口对照报告.html`

仓库里的 `docs/reports/` 放了一份**实测样例**（4 个模型），可以直接用浏览器打开看格式。

---

## 许可证与商用

排行榜和档案里的「商用」列按仓库 LICENSE 归类：

| 结论 | 含义 |
| --- | --- |
| 可商用 | MIT / Apache-2.0 / BSD 等，免费，保留声明即可 |
| 可商用但需开源 | AGPL / GPL：通过网络提供服务也算分发，闭源商用风险高 |
| 禁止商用 | CC-BY-NC 系列：商用需单独向作者申请 |
| 需人工确认 | 仓库没给标准 SPDX 标识或未声明，默认按「保留所有权利」，商用前必须读 LICENSE 与权重卡 |

星标与许可数据来自 GitHub 公开信息（2026-11 采集），会随仓库变化，正式商用请以原文为准。

**本仓库只包含工具代码，不包含任何模型权重**；模型由工具从 Hugging Face / GitHub 下载，各自遵循原作者的许可。

---

## 从源码运行 / 重新打包

```powershell
python -m venv .venv
.\.venv\Scripts\pip install -r requirements.txt

.\.venv\Scripts\python main.py                    # 图形界面
.\.venv\Scripts\python main.py --selftest models\vits-zh-hf-fanchen-C "测试一句话" out.wav
.\.venv\Scripts\python main.py --ui-smoke         # 只建界面，自检布局
.\.venv\Scripts\python main.py --ui-auto          # 选模型 → 试听 → 验证成片
.\.venv\Scripts\python main.py --bench-auto       # 测评台 → 排行榜自检
```

打包成单文件 exe：

```powershell
.\.venv\Scripts\pyinstaller --onefile --windowed --name TTS-Lab `
  --collect-all sherpa_onnx --collect-all onnx `
  --collect-submodules huggingface_hub `
  --hidden-import numpy --hidden-import requests main.py
```

> 打包版体积约 54 MB，主要是 ONNX Runtime 与 numpy。

---

## 常见问题

**提示「该仓库里没有 .onnx」或识别不出来？**
那是代码仓库（PyTorch 源码），不是可直接推理的权重。换一个带 `.onnx` 的仓库，或用推荐列表里的。

**Matcha 报声码器错误？**
删掉 `models/_shared/vocos-22khz-univ.onnx`，重新选该模型，软件会重新下载并补齐 sherpa 需要的元数据。

**合成很慢？**
CPU 推理。400 字长文在 4 线程下 15～40 秒；RTF 一栏就是「合成耗时 / 音频时长」。小雅 int8 在 x86 上反而比 fp32 版慢，这是 int8 量化的常见现象。

**下载卡住、速度只有几十 KB？**
去「镜像与加速」点「测速全部」，把最快的 HF 端点设为下载源。大文件默认 4 线程 Range 分片，HF 端点失败会自动回退到下一镜像。

**听不出哪个字丢了？**
测评台下方的「读音缺口对照」：红底是词表里没有、被引擎静默丢掉的字，橙底是读音会残的字，每段同时给出缺口分与 A/B/C/D 等级。

**不知道自己电脑要不要配环境？**
模型档案页的「环境」列写着「开箱即用 / 导出后可用 / 需 GPU 工程」，绿色那档下载完直接能试听，不需要 Python 或 CUDA。

**想加更多模型？**
直接粘贴 `作者/仓库名`。只要仓库里有 sherpa-onnx 结构的权重（`*.onnx` + `tokens.txt`，可选 `lexicon.txt`、`espeak-ng-data/`、`voices.bin`）就能跑。

---

## 实测记录

2026-12-01 本机（x86 CPU，4 线程，256 KB 抽样，仅代表当时这条网络）：

| 下载源 | 结果 |
| --- | --- |
| hf-mirror.net | 96 KB/s 可用 |
| hf-mirror.com | 74 KB/s 可用 |
| huggingface.co | 超时 |
| gh-proxy.com | 可用，14 KB/s |
| ghfast.top | 403 |
| ghproxy.net | 500 |
| hub.gitmirror.com | 域名解析失败 |
| gh.llkk.cc | 连接被重置 |

所以 GitHub 侧默认顺序是：gh-proxy.com → ghfast.top → ghproxy.net → 直连。

合成的音频统一为 16bit PCM、模型原始采样率，落在 `outputs/*.wav`；听感评分写 `outputs/听感评分.csv`；自定义文本存 `data/custom_texts.json`。

---

## 说明

- 仅支持 Windows（用到 `winsound` 播放、`os.startfile` 打开目录）。
- 工具本身只是「模型试听与评测的工作台」，不对任何模型的效果、商用许可做担保。
- 如果这个工具帮你少踩了配环境和下模型的坑，点个 Star 就好。