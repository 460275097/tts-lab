"""生成英文 IPA 词典 app/assets/en_lexicon.txt.gz（给 sherpa-onnx 2.x 的 vits lexicon 用）。

sherpa-onnx >= 2.0 已经移除 espeak-ng，英文 Piper VITS 模型只带 tokens.txt 不带 lexicon.txt
时无法音素化。这里把 CMUdict 的 ARPAbet 读音转成 Piper tokens.txt 里的 IPA 符号，
输出 sherpa-onnx 认的 lexicon.txt 格式：  word  ipa_phonemes
"""
import gzip
import os
import re
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WHEEL = os.path.join(ROOT, "build_tmp", "cmudict-1.1.3-py3-none-any.whl")
OUT = os.path.join(ROOT, "app", "assets", "en_lexicon.txt.gz")

VOWELS = {
    "AA": "ɑ", "AE": "æ", "AH": "ʌ", "AO": "ɔ", "AW": "aʊ", "AY": "aɪ",
    "EH": "ɛ", "ER": "ɜɹ", "EY": "eɪ", "IH": "ɪ", "IY": "i", "OW": "oʊ",
    "OY": "ɔɪ", "UH": "ʊ", "UW": "u",
}
CONS = {
    "B": "b", "CH": "tʃ", "D": "d", "DH": "ð", "F": "f", "G": "ɡ", "HH": "h",
    "JH": "dʒ", "K": "k", "L": "l", "M": "m", "N": "n", "NG": "ŋ", "P": "p",
    "R": "ɹ", "S": "s", "SH": "ʃ", "T": "t", "TH": "θ", "V": "v", "W": "w",
    "Y": "j", "Z": "z", "ZH": "ʒ",
}

# 常用缩写 / 科技词（CMUdict 里没有或读法不合适）
EXTRA = {
    "tts": "t i t i ɛ s", "ai": "eɪ aɪ", "api": "eɪ p i aɪ", "ui": "j u aɪ",
    "url": "j u ɑ ɹ ɛ l", "ssd": "ɛ s ɛ s d i", "gpu": "dʒ i p i j u",
    "cpu": "s i p i j u", "ram": "ɹ æ m", "app": "æ p", "apps": "æ p s",
    "pdf": "p i d i ɛ f", "json": "dʒ eɪ s ə n", "html": "eɪ tʃ t i ɛ m ɛ l",
    "css": "s i ɛ s ɛ s", "onnx": "ɑ n ɪ k s", "llm": "ɛ l ɛ l ɛ m",
    "gpt": "dʒ i p i t i", "wifi": "w aɪ f aɪ", "ok": "oʊ k eɪ",
    "ipad": "aɪ p æ d", "iphone": "aɪ f oʊ n", "macos": "m æ k oʊ ɛ s",
    "windows": "w ɪ n d oʊ z", "linux": "l ɪ n ə k s", "android": "æ n d ɹ ɔɪ d",
    "wechat": "w i tʃ æ t", "github": "ɡ ɪ t h ʌ b", "python": "p aɪ θ ɑ n",
    "javascript": "dʒ æ v ə s k ɹ ɪ p t", "chatgpt": "tʃ æ t dʒ i p i t i",
    "deepseek": "d i p s i k", "kokoro": "k oʊ k oʊ ɹ oʊ", "sherpa": "ʃ ɛ ɹ p ə",
    "melo": "m ɛ l oʊ", "piper": "p aɪ p ɚ", "matcha": "m æ tʃ ə",
    "espeak": "i s p i k", "vits": "v ɪ t s", "neural": "n ʊ ɹ ə l",
    "vocoder": "v oʊ k oʊ d ɚ", "codec": "k oʊ d ɛ k", "latency": "l eɪ t ə n s i",
    "benchmark": "b ɛ n tʃ m ɑ ɹ k", "prompt": "p ɹ ɑ m p t",
    "token": "t oʊ k ə n", "tokens": "t oʊ k ə n z", "model": "m ɑ d ə l",
    "models": "m ɑ d ə l z", "framework": "f ɹ eɪ m w ɜ ɹ k",
    "startup": "s t ɑ ɹ t ʌ p", "podcast": "p ɑ d k æ s t",
    "webinar": "w ɛ b ɪ n ɑ ɹ", "zoom": "z u m", "slack": "s l æ k",
    "notion": "n oʊ ʃ ə n", "figma": "f ɪ ɡ m ə", "chrome": "k ɹ oʊ m",
    "netflix": "n ɛ t f l ɪ k s", "starbucks": "s t ɑ ɹ b ʌ k s",
    "youtube": "j u t u b", "tiktok": "t ɪ k t ɑ k",
    # 单位 / 技术词 / 常见缩写
    "mb": "ɛ m b i", "gb": "dʒ i b i", "kb": "k eɪ b i", "tb": "t i b i",
    "hz": "h ɜ ɹ t s", "khz": "k eɪ ɛ tʃ z ɛ d", "mhz": "ɛ m ɛ tʃ z ɛ d",
    "ghz": "dʒ i ɛ tʃ z ɛ d", "pc": "p i s i", "os": "oʊ ɛ s", "exe": "i ɡ z i",
    "apk": "eɪ p i k eɪ", "ide": "aɪ d i i", "sdk": "ɛ s d i k eɪ",
    "cli": "s i ɛ l aɪ", "git": "ɡ ɪ t", "http": "eɪ tʃ t i t i p i",
    "https": "eɪ tʃ t i t i p i ɛ s", "www": "d ʌ b əl j u", "com": "k ɑ m",
    "cn": "s i ɛ n", "nvidia": "ɛ n v ɪ d i ə", "intel": "ɪ n t ɛ l",
    "amd": "eɪ ɛ m d i", "qualcomm": "k w ɑ l k ɑ m", "meta": "m ɛ t ə",
    "openai": "oʊ p ə n eɪ aɪ", "google": "ɡ u ɡ ə l", "microsoft": "m aɪ k ɹ oʊ s ɑ f t",
    "apple": "æ p ə l", "amazon": "æ m ə z ɑ n", "tesla": "t ɛ s l ə",
    "int8": "ɪ n t eɪ t", "fp16": "ɛ f p i s ɪ k s t i n",
    "fp32": "ɛ f p i θ ɜ ɹ t i t u", "runtime": "ɹ ʌ n t aɪ m",
    "quantized": "k w ɑ n t aɪ z d", "transformer": "t ɹ æ n s f ɔ ɹ m ɚ",
    "inference": "ɪ n f ɚ ə n s", "offline": "ɔ f l aɪ n",
    "online": "ɑ n l aɪ n", "text": "t ɛ k s t", "speech": "s p i tʃ",
    "english": "ɪ n ɡ l ɪ ʃ", "chinese": "tʃ aɪ n i z",
}


def arpa_to_ipa(phones):
    out = []
    for ph in phones:
        m = re.match(r"^([A-Z]+)([0-2]?)$", ph)
        if not m:
            continue
        base, stress = m.group(1), m.group(2)
        if base in VOWELS:
            sym = VOWELS[base]
            if base == "AH" and stress == "0":
                sym = "ə"
            elif base == "ER" and stress == "0":
                sym = "ɚ"
            mark = {"1": "ˈ", "2": "ˌ"}.get(stress, "")
            out.append(mark + sym)
        elif base in CONS:
            out.append(CONS[base])
    return "".join(out)


def main():
    z = zipfile.ZipFile(WHEEL)
    raw = z.read("cmudict/data/cmudict.dict").decode("utf-8", "ignore")
    entries = {}
    for line in raw.splitlines():
        line = line.strip()
        if not line or line.startswith(";;;"):
            continue
        parts = line.split()
        if len(parts) < 2:
            continue
        w = re.sub(r"\(\d+\)$", "", parts[0]).lower()
        if not re.match(r"^[a-z][a-z'\-]*$", w):
            continue
        if w in entries:
            continue          # 同一个词多条读音，取第一条
        ipa = arpa_to_ipa(parts[1:])
        if ipa:
            entries[w] = ipa
    for w, ipa in EXTRA.items():
        entries.setdefault(w, ipa.replace(" ", ""))
    # 有些 Piper 模型 tokens.txt 不含个别符号：用本机 amy-low 的 tokens 校验，不在词表里的音节去掉该词
    tokens_path = os.path.join(ROOT, "models", "vits-piper-en_US-amy-low", "tokens.txt")
    allowed = None
    if os.path.exists(tokens_path):
        allowed = set()
        with open(tokens_path, "r", encoding="utf-8") as f:
            for line in f:
                if line.strip():
                    allowed.add(line.split()[0])
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    kept, dropped = 0, 0
    with gzip.open(OUT, "wt", encoding="utf-8") as f:
        for w in sorted(entries):
            chars = list(entries[w])
            if allowed is not None and any(c not in allowed for c in chars):
                dropped += 1
                continue
            # sherpa-onnx 2.x 的 vits lexicon 按单个码点做 token，必须空格分开
            f.write(w + " " + " ".join(chars) + "\n")
            kept += 1
    print("entries", kept, "dropped", dropped, "gz bytes", os.path.getsize(OUT))
    for w in ("hello", "world", "today", "weather", "speech", "synthesis", "artificial", "intelligence"):
        print(" ", w, entries.get(w))


if __name__ == "__main__":
    main()