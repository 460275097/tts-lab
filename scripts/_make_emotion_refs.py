"""生成 v1.7.0 情绪参考音库：中英各 6 种情绪（平静 / 开心 / 生气 / 悲伤 / 惊讶 / 温柔）共 12 段。

用软件自己的模型合成（中文：vits-piper-zh_CN-xiao_ya-medium-int8；英文：vits-piper-en_US-amy-medium），
通过 app/emotion.py 的情绪近似适配层（语速 / 移调 / 响度 / 句间停顿）把同一段文字合成出不同情绪，
每段 3–10 秒、PCM16 单声道 wav，txt 为逐字对应文本（ZipVoice 可直接当参考音 + 参考文本使用）。
用法：python scripts/_make_emotion_refs.py [emo-zh-happy emo-en-sad ...]
"""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from app import clone, config, detect, emotion, engine  # noqa: E402

OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "app", "assets", "clone_refs")
MODEL = {"zh": "vits-piper-zh_CN-xiao_ya-medium-int8", "en": "vits-piper-en_US-amy-medium"}


def _seg_for(text: str, emo: str, intensity: float = 0.85) -> dict:
    e = emotion.EMOTIONS[emo]
    k = intensity / 0.7
    return emotion.normalize_segment({
        "text": text, "emotion": emo, "intensity": intensity, "emphasis": [],
        "rate": 1.0 + (float(e["rate"]) - 1.0) * k,
        "pitch": float(e["pitch"]) * k,
    })


def main():
    os.makedirs(OUT, exist_ok=True)
    want = set(sys.argv[1:])
    tts_cache = {}
    for rid, name, lang, _gender, emo, label, text in clone.EMOTION_REF_SPECS:
        if want and rid not in want:
            continue
        root = os.path.join(config.models_dir(), MODEL[lang])
        if not os.path.isdir(root):
            print(f"[skip] {rid}: 模型不存在 {root}")
            continue
        if lang not in tts_cache:
            spec = detect.detect(root)
            err = engine.ensure_ready(root, spec)
            if err:
                print(f"[fail] {rid}: {err}")
                continue
            tts_cache[lang] = (engine.get_tts(root, spec, spec["variants"][0], config.threads_of()),
                               spec.get("lang") or lang)
        tts, mlang = tts_cache[lang]
        seg = _seg_for(text, emo, 0.85)
        t0 = time.time()
        samples, sr, _infos = emotion.synthesize_script(tts, [seg], 0, base_speed=0.82 if lang == "en" else 1.0,
                                                        strength=1.0, neutral=False, lang=mlang)
        q = engine.synth_quality(samples, sr)
        if q:
            print(f"[fail] {rid}: {q}")
            continue
        samples, _g, _p = engine.boost_loudness(samples)
        samples = clone._trim_silence(samples, sr)
        dur = len(samples) / float(sr)
        wav = os.path.join(OUT, rid + ".wav")
        engine.save_wav(samples, sr, wav)
        with open(os.path.join(OUT, rid + ".txt"), "w", encoding="utf-8") as f:
            f.write(text)
        ck = clone.validate(samples, sr, text, lang)
        flag = "" if clone.MIN_SEC <= dur <= clone.GOOD_MAX + 0.5 else "  ⚠ 时长不在 3–10.5 秒舒适区"
        print(f"[ok] {rid}（{label}）: {dur:.2f}s @ {sr}Hz {os.path.getsize(wav) / 1024:.0f} KB "
              f"gen={time.time() - t0:.2f}s warnings={ck['warnings']}{flag}")


if __name__ == "__main__":
    main()