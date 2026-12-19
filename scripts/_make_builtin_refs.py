"""生成 4 段内置克隆参考音（中文女声 / 中文男声 / 英文女声 / 英文男声）到 app/assets/clone_refs。

用软件自己的引擎合成（v1.6.0 要求“内置参考音：用软件自己的模型合成”），
每段 3–10 秒，wav 为标准 PCM16 单声道，txt 为逐字对应文本。
用法：python scripts/_make_builtin_refs.py [zh-female zh-male en-female en-male]
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from app import clone, config, detect, engine  # noqa: E402

OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "app", "assets", "clone_refs")

SPECS = {
    "builtin-zh-female": ("vits-piper-zh_CN-xiao_ya-medium-int8", 0,
                          "大家好，这是一段用于声音复刻的中文参考音频，请保持自然平稳的语速。"),
    "builtin-zh-male": ("vits-piper-zh_CN-chaowen-medium", 0,
                        "大家好，这是一段用于声音复刻的中文参考音频，请保持自然平稳的语速。"),
    "builtin-en-female": ("vits-piper-en_US-amy-medium", 0,
                          "Hello, this is a reference voice for speech cloning. Please keep your tone natural and steady, and speak clearly."),
    "builtin-en-male": ("vits-piper-en_US-ryan-medium", 0,
                        "Hello, this is a reference voice for speech cloning. Please keep your tone natural and steady, and speak clearly."),
}


def main():
    os.makedirs(OUT, exist_ok=True)
    want = sys.argv[1:] or list(SPECS.keys())
    for rid in want:
        if rid not in SPECS:
            continue
        model, sid, text = SPECS[rid]
        root = os.path.join(config.models_dir(), model)
        if not os.path.isdir(root):
            print(f"[skip] {rid}: 模型不存在 {root}")
            continue
        spec = detect.detect(root)
        err = engine.ensure_ready(root, spec)
        if err:
            print(f"[fail] {rid}: {err}")
            continue
        tts = engine.get_tts(root, spec, spec["variants"][0], config.threads_of())
        samples, sr = engine.synthesize(tts, text, sid, 0.90 if rid.startswith("builtin-en") else 0.95, None, None,
                                        lang=spec.get("lang") or ("en" if rid.startswith("builtin-en") else "zh"))
        q = engine.synth_quality(samples, sr)
        if q:
            print(f"[fail] {rid}: {q}")
            continue
        samples, _g, _p = engine.boost_loudness(samples)
        samples = clone._trim_silence(samples, sr)
        dur = len(samples) / sr
        if not (clone.MIN_SEC <= dur <= clone.GOOD_MAX + 0.5):
            print(f"[warn] {rid}: 时长 {dur:.1f}s 不在 3–10 秒舒适区间")
        wav = os.path.join(OUT, rid + ".wav")
        engine.save_wav(samples, sr, wav)
        with open(os.path.join(OUT, rid + ".txt"), "w", encoding="utf-8") as f:
            f.write(text)
        ck = clone.validate(samples, sr, text, "en" if rid.startswith("builtin-en") else "zh")
        print(f"[ok] {rid}: {model} → {dur:.2f}s @ {sr}Hz, {os.path.getsize(wav) / 1024:.0f} KB, "
              f"warnings={ck['warnings']}")


if __name__ == "__main__":
    main()