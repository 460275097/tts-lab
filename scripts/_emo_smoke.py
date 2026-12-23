"""情绪脚本实测：用已下载的中/英模型合成「原声 vs 情绪脚本」，检查时长、峰值、移调是否生效。"""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import config, detect, emotion, engine  # noqa: E402

CASES = [
    ("zh", os.path.join(config.models_dir(), "vits-piper-zh_CN-xiao_ya-medium-int8"), 0,
     "太好了！我们终于赶上了。"),
    ("en", os.path.join(config.models_dir(), "vits-piper-en_US-amy-medium"), 0,
     "Good night, my dear. Take care of yourself!"),
]


def run():
    out_dir = os.path.join(config.outputs_dir(), "情绪样例")
    os.makedirs(out_dir, exist_ok=True)
    for tag, root, sid, text in CASES:
        spec = detect.detect(root)
        err = engine.ensure_ready(root, spec)
        if err:
            print("NOT READY", root, err)
            continue
        tts = engine.get_tts(root, spec, spec["variants"][0], 2)
        segs = emotion.analyze(text)
        print(f"\n[{tag}] {text}")
        for s in segs:
            print("  seg:", s, "params:", emotion.effective_params(s, 0.8))
        for mode, neutral in (("neutral", True), ("emotion", False)):
            t0 = time.time()
            samples, sr, infos = emotion.synthesize_script(
                tts, segs, sid, base_speed=1.0, strength=0.8, neutral=neutral, lang=tag)
            dt = time.time() - t0
            p = os.path.join(out_dir, f"emo_{tag}_{mode}.wav")
            engine.save_wav(samples, sr, p)
            print(f"  {mode}: {len(samples) / sr:.2f}s peak={engine.peak_level(samples):.3f} "
                  f"gen={dt:.2f}s rtf={dt / max(len(samples) / sr, 0.01):.2f} -> {p}")
            if not neutral:
                print("   infos:", infos)
    print("\nEMO SMOKE DONE")


if __name__ == "__main__":
    run()