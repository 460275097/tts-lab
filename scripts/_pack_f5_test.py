# -*- coding: utf-8 -*-
"""F5-TTS 引擎包端到端测试：真实加载 → 合成一句 → 存 wav（不进 GUI）。

用法：.venv313\\Scripts\\python.exe scripts\\_pack_f5_test.py [参考音 id] ["文本"]
"""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import clone, config, engine, engine_pack  # noqa: E402


def main():
    pid = "f5tts"
    want = sys.argv[1] if len(sys.argv) > 1 else "emo-zh-calm"
    text = sys.argv[2] if len(sys.argv) > 2 else "太好了！我们终于赶上了这班车。"

    clone.ensure_builtin()
    refs = clone.list_refs()
    print(f"参考音库：{len(refs)} 段")
    ref = None
    for r in refs:
        if r.get("id") == want:
            ref = r
            break
    if ref is None:
        for r in refs:
            if (r.get("lang") == "zh") and (r.get("text") or "").strip():
                ref = r
                break
    if ref is None:
        print("没有可用的中文参考音")
        return 2
    print(f"使用参考音：{ref.get('name')} ({ref.get('id')}) {ref.get('duration')}s 文本={ref.get('text')!r}")

    st = engine_pack.state(pid)
    print(f"包状态：installed={st['installed']} mb={st['mb']} runtime={st['runtime']}")
    ok, txt = engine_pack.check_ready(pid)
    print(f"自检：ok={ok} {txt[:400]}")
    if not ok:
        return 3

    t0 = time.time()
    adapter = engine_pack.get_adapter(pid, ref["path"], ref.get("text") or "", 2)
    print(f"适配器已建（{time.time() - t0:.1f}s，含子进程加载）")
    t1 = time.time()
    audio = adapter.generate(text, 0, 1.0)
    dt = time.time() - t1
    sr = int(getattr(audio, "sample_rate", 0) or 0)
    samples = audio.samples
    dur = len(samples) / float(sr or 1)
    out = os.path.join(config.outputs_dir(), "pack_f5_test.wav")
    engine.save_wav(samples, sr, out)
    print(f"OK sr={sr} 时长={dur:.2f}s 耗时={dt:.2f}s RTF={dt / max(dur, 0.01):.2f} → {out}")
    adapter.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
