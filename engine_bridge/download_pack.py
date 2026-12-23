# -*- coding: utf-8 -*-
"""引擎包权重下载（由安装脚本用底座 Python 调用）。

用法：
    download_pack.py f5tts         <pack_dir>
    download_pack.py indextts2     <pack_dir>
    download_pack.py indextts2-aux <pack_dir>

只用 huggingface_hub + HF_ENDPOINT=https://hf-mirror.com（国内直连快），失败信息直接打到 stdout，
安装脚本会把关键行写进 install.log。
"""
import json
import os
import sys
import threading
import time

os.environ.setdefault("HF_ENDPOINT", "https://hf-mirror.com")
os.environ.setdefault("HF_HUB_DISABLE_XET", "1")
os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")

START_PCT = {"f5tts": 40, "indextts2": 40, "indextts2-aux": 85}
END_PCT = {"f5tts": 95, "indextts2": 84, "indextts2-aux": 97}
EXPECT_MB = {"f5tts": 1450, "indextts2": 3600, "indextts2-aux": 2900}


def dir_mb(path):
    total = 0
    for root, _d, files in os.walk(path):
        for f in files:
            try:
                total += os.path.getsize(os.path.join(root, f))
            except Exception:
                pass
    return total / (1024.0 * 1024.0)


def write_state(pdir, stage, pct, msg):
    try:
        p = os.path.join(pdir, "state.json")
        tmp = p + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump({"stage": stage, "pct": int(pct), "msg": msg,
                       "updated": time.strftime("%Y-%m-%d %H:%M:%S")}, f, ensure_ascii=False)
        os.replace(tmp, p)
    except Exception:
        pass


def progress_watcher(pdir, mode, watch_dir, stop_evt):
    start, end = START_PCT[mode], END_PCT[mode]
    expect = float(EXPECT_MB[mode])
    while not stop_evt.is_set():
        got = dir_mb(watch_dir)
        frac = 0.0 if expect <= 0 else min(0.99, got / expect)
        write_state(pdir, "下载权重", start + (end - start) * frac,
                    f"已下载 {got:.0f} MB / 约 {int(expect)} MB")
        stop_evt.wait(6)


def run(mode, pdir):
    from huggingface_hub import hf_hub_download, snapshot_download

    if mode == "f5tts":
        ckpt = os.path.join(pdir, "ckpt")
        voc = os.path.join(ckpt, "vocos")
        os.makedirs(voc, exist_ok=True)
        stop = threading.Event()
        threading.Thread(target=progress_watcher, args=(pdir, mode, ckpt, stop), daemon=True).start()
        try:
            print(">> F5TTS_v1_Base/model_1250000.safetensors (1.35 GB)")
            hf_hub_download(repo_id="SWivid/F5-TTS", filename="F5TTS_v1_Base/model_1250000.safetensors",
                            local_dir=ckpt)
            src = os.path.join(ckpt, "F5TTS_v1_Base", "model_1250000.safetensors")
            dst = os.path.join(ckpt, "model_1250000.safetensors")
            if os.path.exists(src) and not os.path.exists(dst):
                os.replace(src, dst)
            print(">> vocos-mel-24khz config.yaml / pytorch_model.bin")
            for fn in ("config.yaml", "pytorch_model.bin"):
                hf_hub_download(repo_id="charactr/vocos-mel-24khz", filename=fn, local_dir=voc)
        finally:
            stop.set()
        need = [os.path.join(ckpt, "model_1250000.safetensors"), os.path.join(voc, "config.yaml"),
                os.path.join(voc, "pytorch_model.bin")]
        for p in need:
            if not os.path.exists(p):
                print("MISSING:", p)
                return 6
        write_state(pdir, "下载权重", END_PCT[mode], f"F5-TTS 权重就绪（{dir_mb(ckpt):.0f} MB）")
        return 0

    if mode == "indextts2":
        ckpt = os.path.join(pdir, "checkpoints")
        os.makedirs(ckpt, exist_ok=True)
        stop = threading.Event()
        threading.Thread(target=progress_watcher, args=(pdir, mode, ckpt, stop), daemon=True).start()
        try:
            print(">> IndexTeam/IndexTTS-2 →", ckpt)
            snapshot_download(
                repo_id="IndexTeam/IndexTTS-2", local_dir=ckpt, max_workers=4,
                ignore_patterns=["*.md", "*.png", "*.jpg", "*.gif", "examples/*", ".gitattributes"],
            )
        finally:
            stop.set()
        cfg = os.path.join(ckpt, "config.yaml")
        if not os.path.exists(cfg):
            print("MISSING:", cfg)
            return 7
        write_state(pdir, "下载权重", END_PCT[mode], f"IndexTTS2 主权重就绪（{dir_mb(ckpt):.0f} MB）")
        return 0

    if mode == "indextts2-aux":
        # 复用 index-tts 自带的 ensure_models_available（会下 w2v-bert / MaskGCT / campplus / BigVGAN）
        src = os.path.join(pdir, "src", "index-tts")
        if src not in sys.path:
            sys.path.insert(0, src)
        ckpt = os.path.join(pdir, "checkpoints")
        stop = threading.Event()
        threading.Thread(target=progress_watcher, args=(pdir, mode, ckpt, stop), daemon=True).start()
        try:
            from indextts.utils.model_download import ensure_models_available
            paths = ensure_models_available(ckpt)
            print(">> aux paths:", json.dumps(paths, ensure_ascii=False))
        finally:
            stop.set()
        write_state(pdir, "预载辅助模型", END_PCT[mode], "辅助模型就绪")
        return 0

    print("unknown mode", mode)
    return 2


def main():
    if len(sys.argv) < 3:
        print("usage: download_pack.py <mode> <pack_dir>")
        return 2
    mode, pdir = sys.argv[1], sys.argv[2]
    os.makedirs(pdir, exist_ok=True)
    try:
        return run(mode, pdir)
    except Exception as e:
        import traceback
        traceback.print_exc()
        write_state(pdir, "失败", START_PCT.get(mode, 0), f"下载失败：{type(e).__name__}: {e}")
        return 5


if __name__ == "__main__":
    sys.exit(main())
