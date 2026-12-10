import json
import urllib.request
from huggingface_hub import HfApi

gh = ["RVC-Boss/GPT-SoVITS", "2noise/ChatTTS", "fishaudio/fish-speech", "index-tts/index-tts",
      "FunAudioLLM/CosyVoice", "k2-fsa/sherpa-onnx", "SWivid/F5-TTS", "PaddlePaddle/PaddleSpeech",
      "SparkAudio/Spark-TTS", "hexgrad/kokoro", "FishAudio/Bert-VITS2",
      "netease-youdao/EmotiVoice", "myshell-ai/MeloTTS", "bytedance/MegaTTS3"]


def get(url):
    req = urllib.request.Request(url, headers={"Accept": "application/vnd.github+json",
                                               "User-Agent": "tts-lab"})
    with urllib.request.urlopen(req, timeout=15) as f:
        return json.load(f)


out = {}
for r in gh:
    d = get(f"https://api.github.com/repos/{r}")
    lic = (d.get("license") or {}).get("spdx_id") or "NOASSERTION"
    out[r] = {"stars": d["stargazers_count"], "license": lic,
              "desc": (d.get("description") or "")[:80], "lang": d.get("language")}
print(json.dumps(out, ensure_ascii=False, indent=1))

api = HfApi(endpoint="https://hf-mirror.com")
hf = ["csukuangfj/vits-piper-zh_CN-huayan-x_low", "csukuangfj2/vits-piper-zh_CN-xiao_ya-medium-int8",
      "csukuangfj2/vits-piper-zh_CN-chaowen-medium", "csukuangfj/matcha-icefall-zh-baker",
      "csukuangfj/vits-zh-hf-fanchen-C", "csukuangfj/vits-zh-hf-theresa", "csukuangfj/vits-zh-hf-eula",
      "csukuangfj/sherpa-onnx-vits-zh-ll", "csukuangfj/vits-zh-aishell3",
      "csukuangfj/kokoro-multi-lang-v1_0"]
for r in hf:
    try:
        info = api.model_info(r)
        print(r, "license=", (info.cardData or {}).get("license"), "tags=", (info.cardData or {}).get("tags"))
    except Exception as e:
        print(r, "ERR", e)
