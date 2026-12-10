"""推荐的中文蒸馏 / 量化朗读模型（均可直接从 hf-mirror 拉取）。"""

# name, repo, type, size, note
PRESETS = [
    ("Piper 华言 x_low（极轻量）", "csukuangfj/vits-piper-zh_CN-huayan-x_low", "VITS/Piper", "约 21 MB",
     "蒸馏小模型，下载最快，适合先试听"),
    ("小雅 int8（量化女声）", "csukuangfj2/vits-piper-zh_CN-xiao_ya-medium-int8", "int8 量化", "约 21 MB",
     "int8 量化，女声，速度与体积平衡"),
    ("朝文 medium", "csukuangfj2/vits-piper-zh_CN-chaowen-medium", "VITS/Piper", "约 66 MB",
     "男声，音质比 x_low 更稳"),
    ("Matcha 烘焙师（蒸馏）", "csukuangfj/matcha-icefall-zh-baker", "Matcha 蒸馏", "约 92 MB + 声码器 54 MB",
     "扩散蒸馏架构，自然度较高，声码器自动下载"),
    ("繁宸 187 音色", "csukuangfj/vits-zh-hf-fanchen-C", "VITS 多说话人", "约 138 MB",
     "187 个说话人，方便快速挑音色"),
    ("Theresa 女声", "csukuangfj/vits-zh-hf-theresa", "VITS 单说话人", "约 139 MB",
     "单女声，语气较柔"),
    ("Eula 女声", "csukuangfj/vits-zh-hf-eula", "VITS 单说话人", "约 139 MB",
     "单女声，偏播音腔"),
    ("中文大语料 VITS", "csukuangfj/sherpa-onnx-vits-zh-ll", "VITS 多说话人", "约 136 MB",
     "多人声，吐字清晰"),
    ("AISHELL3 int8 量化", "csukuangfj/vits-zh-aishell3", "VITS 174 说话人", "约 344 MB（含 fp32）",
     "自带 int8 版本，可与 fp32 对比"),
    ("Kokoro 多语种量化", "csukuangfj/kokoro-multi-lang-v1_0", "Kokoro 量化", "约 401 MB",
     "中英混读强，体积偏大"),
]
