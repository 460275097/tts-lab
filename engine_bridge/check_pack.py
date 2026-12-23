# -*- coding: utf-8 -*-
"""引擎包自检（不加载模型权重，只查依赖 + 关键文件），给界面「自检」按钮用。

    check_pack.py --pack indextts2 --pack-dir <dir>
退出码 0 = 可用；非 0 = 有问题（stdout/stderr 里是原因）。
"""
import argparse
import os
import sys


def human_mb(p):
    try:
        return os.path.getsize(p) / (1024.0 * 1024.0)
    except Exception:
        return 0.0


def check_indextts2(pdir):
    ok = True
    src = os.path.join(pdir, "src", "index-tts")
    need_src = [os.path.join(src, "indextts", "infer_v2.py"),
                os.path.join(src, "indextts", "gpt", "model_v2.py")]
    for p in need_src:
        if not os.path.exists(p):
            print("缺少源码文件：", p)
            ok = False
    ckpt = os.path.join(pdir, "checkpoints")
    for fn in ("config.yaml",):
        p = os.path.join(ckpt, fn)
        if not os.path.exists(p):
            print("缺少权重文件：", p)
            ok = False
    if os.path.isdir(ckpt):
        big = [f for f in os.listdir(ckpt) if f.endswith((".pth", ".pt", ".safetensors", ".bin"))]
        print("checkpoints 大文件：", ", ".join(sorted(big)) or "(无)")
        if not big:
            print("checkpoints 里没有模型权重，可能还没下完")
            ok = False
    mods = ["torch", "torchaudio", "transformers", "librosa", "omegaconf", "safetensors",
            "munch", "einops", "sentencepiece", "cn2an", "pypinyin", "jieba", "wetext"]
    for m in mods:
        try:
            __import__(m)
        except Exception as e:
            print(f"依赖缺失 {m}: {e}")
            ok = False
    if os.path.isdir(src) and os.path.exists(os.path.join(src, "indextts", "infer_v2.py")):
        sys.path.insert(0, src)
        try:
            import indextts.infer_v2  # noqa: F401
            print("indextts.infer_v2 可导入")
        except Exception as e:
            print("indextts 导入失败：", e)
            ok = False
    return 0 if ok else 1


def check_f5tts(pdir):
    ok = True
    ckpt = os.path.join(pdir, "ckpt")
    model = os.path.join(ckpt, "model_1250000.safetensors")
    if not os.path.exists(model):
        alt = os.path.join(ckpt, "F5TTS_v1_Base", "model_1250000.safetensors")
        if os.path.exists(alt):
            model = alt
    if not os.path.exists(model):
        print("缺少权重：", model)
        ok = False
    else:
        print(f"权重 {human_mb(model):.0f} MB")
    for fn in ("config.yaml", "pytorch_model.bin"):
        p = os.path.join(ckpt, "vocos", fn)
        if not os.path.exists(p):
            print("缺少声码器文件：", p)
            ok = False
    for m in ("torch", "torchaudio", "transformers", "vocos", "soundfile", "matplotlib", "pydub"):
        try:
            __import__(m)
        except Exception as e:
            print(f"依赖缺失 {m}: {e}")
            ok = False
    try:
        from f5_tts.api import F5TTS  # noqa: F401
        print("f5_tts.api 可导入")
    except Exception as e:
        print("f5_tts 导入失败：", e)
        ok = False
    return 0 if ok else 1


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pack", required=True)
    ap.add_argument("--pack-dir", required=True)
    a = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if a.pack == "indextts2":
        return check_indextts2(a.pack_dir)
    if a.pack == "f5tts":
        return check_f5tts(a.pack_dir)
    print("未知包", a.pack)
    return 2


if __name__ == "__main__":
    sys.exit(main())
