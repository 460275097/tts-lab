"""克隆 / 声音复刻：参考音库（内置 4 段 + 导入 / 录音 / 校验 / 格式转换）+ 音色相似近似分。

目录约定（用户数据放在 app_root/data/clone_refs，可写、可替换）：
    data/clone_refs/<id>.wav     标准 PCM16 单声道 WAV（参考音）
    data/clone_refs/<id>.txt     逐字对应的参考文本（ZipVoice 必需，Pocket 可留空）
    data/clone_refs/index.json   {"refs": [ {id, name, lang, gender, source, builtin, duration, sr, text, created} ]}

内置 4 段参考音（中文女声 / 中文男声 / 英文女声 / 英文男声）随 exe 打包在 assets/clone_refs，
首次打开克隆页时自动复制到 data/clone_refs；用户可自己导入 WAV / MP3 / FLAC，或现场录音替换。

本模块不依赖 UI；录音用 Win32 MCI（ctypes，0 MB），导入 MP3/FLAC 用 soundfile（约 3 MB）。
"""
import json
import os
import re
import shutil
import time

import numpy as np

from . import config, engine

BUILTIN_META = [
    {"id": "builtin-zh-female", "name": "内置·中文女声", "lang": "zh", "gender": "女声", "source": "内置（小雅 int8 合成）",
     "text": "大家好，这是一段用于声音复刻的中文参考音频，请保持自然平稳的语速。"},
    {"id": "builtin-zh-male", "name": "内置·中文男声", "lang": "zh", "gender": "男声", "source": "内置（朝文 / 繁宸 合成）",
     "text": "大家好，这是一段用于声音复刻的中文参考音频，请保持自然平稳的语速。"},
    {"id": "builtin-en-female", "name": "内置·英文女声", "lang": "en", "gender": "女声", "source": "内置（Piper amy 合成）",
     "text": "Hello, this is a reference voice for speech cloning. Please keep your tone natural and steady, and speak clearly."},
    {"id": "builtin-en-male", "name": "内置·英文男声", "lang": "en", "gender": "男声", "source": "内置（Piper ryan 合成）",
     "text": "Hello, this is a reference voice for speech cloning. Please keep your tone natural and steady, and speak clearly."},
]

# v1.7.0 情绪参考音库（A 档）：中英各 6 种情绪（平静 / 开心 / 生气 / 悲伤 / 惊讶 / 温柔）。
# 用软件自己的模型（小雅 int8 / Piper amy）按情绪脚本近似合成，供 ZipVoice 等克隆模型「用参考音表达情绪」，
# 也可在情绪页签里当「情绪对照参考音」。文本与 wav 逐字对应，可直接被 ZipVoice 使用。
EMOTION_REF_SPECS = [
    ("emo-zh-neutral", "情绪·中文·平静", "zh", "zh_female", "neutral", "平静",
     "大家好，这是一段用于情绪参考的中文音频，请保持自然平稳的语速。"),
    ("emo-zh-happy", "情绪·中文·开心", "zh", "zh_female", "happy", "开心",
     "太好了，今天真是开心的一天！希望你也像我一样，心里装满快乐。"),
    ("emo-zh-angry", "情绪·中文·生气", "zh", "zh_female", "angry", "生气",
     "你这样做真的太过分了！请你立刻停止，不要再找任何借口！"),
    ("emo-zh-sad", "情绪·中文·悲伤", "zh", "zh_female", "sad", "悲伤",
     "对不起，我来晚了。有些话还没来得及说，你就已经离开了。"),
    ("emo-zh-surprised", "情绪·中文·惊讶", "zh", "zh_female", "surprised", "惊讶",
     "天哪，真没想到会在这里遇见你！这简直太让人意外了！"),
    ("emo-zh-gentle", "情绪·中文·温柔", "zh", "zh_female", "gentle", "温柔",
     "晚安，亲爱的。别怕，我就在这里陪着你，好好休息吧。"),
    ("emo-en-neutral", "情绪·英文·平静", "en", "en_female", "neutral", "平静",
     "Hello, this is an emotional reference voice for speech cloning. Please keep your tone natural and steady, and read every word clearly."),
    ("emo-en-happy", "情绪·英文·开心", "en", "en_female", "happy", "开心",
     "I am so happy today, because everything is going so well! I just want to share this joy with everyone I meet."),
    ("emo-en-angry", "情绪·英文·生气", "en", "en_female", "angry", "生气",
     "That is absolutely unacceptable! Stop what you are doing right now, and do not make any more excuses for this mistake!"),
    ("emo-en-sad", "情绪·英文·悲伤", "en", "en_female", "sad", "悲伤",
     "I am so sorry. There are so many things I never got to say to you, and now that you are already gone, I miss you every single day."),
    ("emo-en-surprised", "情绪·英文·惊讶", "en", "en_female", "surprised", "惊讶",
     "Oh my goodness, I cannot believe it is really you! What a wonderful and unexpected surprise to see you here today! I had no idea you were coming back this week!"),
    ("emo-en-gentle", "情绪·英文·温柔", "en", "en_female", "gentle", "温柔",
     "Good night, my dear. Do not worry, I am right here with you. Just close your eyes and rest now, everything will be fine."),
]

for _rid, _name, _lang, _gender, _emo, _label, _text in EMOTION_REF_SPECS:
    BUILTIN_META.append({
        "id": _rid, "name": _name, "lang": _lang, "gender": "女声",
        "source": "内置（情绪近似合成：小雅 int8 / Piper amy）",
        "text": _text, "emotion": _emo, "emotion_label": _label,
    })

ACCEPT_EXTS = (".wav", ".mp3", ".flac", ".ogg")
FFMPEG_EXTS = (".m4a", ".aac", ".mp4", ".wma", ".amr")
MIN_SEC, GOOD_MIN, GOOD_MAX, MAX_SEC, HARD_CUT = 2.0, 3.0, 10.0, 15.0, 20.0
REC_RATE = 16000
REC_MAX_SEC = 15


def refs_dir() -> str:
    return os.path.join(config.app_root(), "data", "clone_refs")


def builtin_dir() -> str:
    return os.path.join(config.assets_dir(), "clone_refs")


def _index_path() -> str:
    return os.path.join(refs_dir(), "index.json")


def ref_path(rid: str) -> str:
    return os.path.join(refs_dir(), rid + ".wav")


def ref_text_path(rid: str) -> str:
    return os.path.join(refs_dir(), rid + ".txt")


def load_index() -> dict:
    try:
        with open(_index_path(), "r", encoding="utf-8") as f:
            d = json.load(f)
        if isinstance(d, dict) and isinstance(d.get("refs"), list):
            return d
    except Exception:
        pass
    return {"refs": []}


def save_index(data: dict):
    os.makedirs(refs_dir(), exist_ok=True)
    with open(_index_path(), "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)


def _read_text(rid: str) -> str:
    try:
        with open(ref_text_path(rid), "r", encoding="utf-8") as f:
            return f.read().strip()
    except Exception:
        return ""


def _write_text(rid: str, text: str):
    os.makedirs(refs_dir(), exist_ok=True)
    with open(ref_text_path(rid), "w", encoding="utf-8") as f:
        f.write((text or "").strip())


def _wav_info(path: str) -> tuple:
    """返回 (时长秒, 采样率)；读不了返回 (0, 0)。"""
    try:
        import wave
        with wave.open(path, "rb") as w:
            sr = w.getframerate() or 0
            return (w.getnframes() / sr if sr else 0.0), sr
    except Exception:
        return 0.0, 0


def ensure_builtin() -> int:
    """把随 exe 打包的 4 段内置参考音复制到 data/clone_refs（已存在的不动，不覆盖用户替换的内容）。"""
    os.makedirs(refs_dir(), exist_ok=True)
    idx = load_index()
    by_id = {r.get("id"): r for r in idx["refs"] if isinstance(r, dict)}
    changed = False
    bdir = builtin_dir()
    for meta in BUILTIN_META:
        rid = meta["id"]
        dst_wav, dst_txt = ref_path(rid), ref_text_path(rid)
        src_wav, src_txt = os.path.join(bdir, rid + ".wav"), os.path.join(bdir, rid + ".txt")
        asset_size = os.path.getsize(src_wav) if os.path.exists(src_wav) else 0
        bundled_text = meta["text"]
        if os.path.exists(src_txt):
            try:
                with open(src_txt, "r", encoding="utf-8") as f:
                    bundled_text = f.read().strip() or bundled_text
            except Exception:
                pass
        entry = by_id.get(rid)
        edited = bool(entry and entry.get("edited_text"))
        # 随 exe 打包的内置 wav 换了（升级版本）且用户没改过文本 → 同步覆盖为新的内置参考音
        need_copy = os.path.exists(src_wav) and (
            not os.path.exists(dst_wav) or entry is None or entry.get("asset_size") != asset_size)
        if need_copy:
            try:
                shutil.copyfile(src_wav, dst_wav)
                changed = True
                if not edited:
                    _write_text(rid, bundled_text)
            except Exception:
                pass
        if not os.path.exists(dst_txt):
            _write_text(rid, bundled_text)
            changed = True
        dur, sr = _wav_info(dst_wav) if os.path.exists(dst_wav) else (0.0, 0)
        fresh = {
            "id": rid, "name": meta["name"], "lang": meta["lang"], "gender": meta["gender"],
            "source": meta["source"], "builtin": True, "duration": round(dur, 2), "sr": sr,
            "text": _read_text(rid) or bundled_text, "created": time.strftime("%Y-%m-%d %H:%M"),
            "asset_size": asset_size, "emotion": meta.get("emotion", ""),
            "emotion_label": meta.get("emotion_label", ""),
        }
        if not entry:
            idx["refs"].append(fresh)
            changed = True
        else:
            # 内置段：补齐/同步元信息，但保留用户自己改过的文本与名称
            for k in ("lang", "gender", "builtin", "sr", "asset_size", "emotion", "emotion_label"):
                if entry.get(k) != fresh[k]:
                    entry[k] = fresh[k]
                    changed = True
            if not entry.get("text"):
                entry["text"] = fresh["text"]
                changed = True
            elif not edited and entry.get("text") != fresh["text"] and src_txt and os.path.exists(src_txt):
                entry["text"] = fresh["text"]
                changed = True
            if abs(float(entry.get("duration") or 0) - dur) > 0.05 and dur > 0:
                entry["duration"] = round(dur, 2)
                changed = True
    # 清理 index 里已经没有 wav 的条目（只清用户条目；内置段 wav 丢了保留提示）
    keep = []
    for r in idx["refs"]:
        if not isinstance(r, dict) or not r.get("id"):
            continue
        if r.get("builtin") or os.path.exists(ref_path(r["id"])):
            keep.append(r)
        else:
            changed = True
    idx["refs"] = keep
    if changed or not os.path.exists(_index_path()):
        save_index(idx)
    return len(idx["refs"])


def list_refs(lang: str = "") -> list:
    """列出参考音；lang 可为 zh / en / ''（全部）。"""
    ensure_builtin()
    idx = load_index()
    out = []
    for r in idx["refs"]:
        p = ref_path(r["id"])
        if not os.path.exists(p):
            continue
        r = dict(r)
        r["path"] = p
        if not r.get("text"):
            r["text"] = _read_text(r["id"])
        out.append(r)
    if lang:
        out = [r for r in out if r.get("lang") == lang]
    # 内置在前、用户导入/录音在后
    out.sort(key=lambda x: (0 if x.get("builtin") else 1, x.get("created", "")))
    return out


def get_ref(rid: str) -> dict:
    for r in list_refs():
        if r["id"] == rid:
            return r
    return {}


def get_ref_by_path(path: str) -> dict:
    try:
        ap = os.path.abspath(path)
    except Exception:
        return {}
    for r in list_refs():
        if os.path.abspath(r.get("path", "")) == ap:
            return r
    return {}


def best_ref(lang: str = "", prefer_id: str = "") -> dict:
    """挑一段参考音：优先指定的，其次同语种内置段，再其次任意一段。"""
    refs = list_refs()
    if prefer_id:
        for r in refs:
            if r["id"] == prefer_id:
                return r
    if lang:
        for r in refs:
            if r.get("lang") == lang:
                return r
        if lang == "mix":
            for r in refs:
                if r.get("lang") == "zh":
                    return r
    return refs[0] if refs else {}


def _new_id(prefix="user") -> str:
    base = f"{prefix}-{time.strftime('%m%d%H%M%S')}"
    rid, n = base, 1
    while os.path.exists(ref_path(rid)):
        n += 1
        rid = f"{base}-{n}"
    return rid


def update_text(rid: str, text: str):
    """修改某段参考音的逐字文本（ZipVoice 必须和音频逐字对应）。"""
    _write_text(rid, text)
    idx = load_index()
    for r in idx["refs"]:
        if r.get("id") == rid:
            r["text"] = (text or "").strip()
            r["edited_text"] = True
            r["edited"] = time.strftime("%Y-%m-%d %H:%M")
    save_index(idx)


def rename_ref(rid: str, name: str):
    idx = load_index()
    for r in idx["refs"]:
        if r.get("id") == rid and name.strip():
            r["name"] = name.strip()
    save_index(idx)


def save_ref(samples, sr: int, text: str, name: str, lang: str = "zh", source: str = "导入",
             prefix: str = "user", gender: str = "", rid: str = None) -> dict:
    """把处理好的参考音写入参考音库，返回校验结果与条目。"""
    samples = np.asarray(samples, dtype=np.float32).reshape(-1)
    samples = np.clip(samples, -1.0, 1.0)
    rid = rid or _new_id(prefix)
    engine.save_wav(samples, int(sr), ref_path(rid))
    _write_text(rid, text)
    dur = len(samples) / float(sr) if sr else 0.0
    idx = load_index()
    entry = {
        "id": rid, "name": (name or "").strip() or time.strftime("我的参考音 %m%d-%H%M"),
        "lang": lang or "zh", "gender": gender, "source": source, "builtin": rid.startswith("builtin-"),
        "duration": round(dur, 2), "sr": int(sr), "text": (text or "").strip(),
        "created": time.strftime("%Y-%m-%d %H:%M"),
    }
    idx["refs"] = [r for r in idx["refs"] if r.get("id") != rid] + [entry]
    save_index(idx)
    return {"ok": True, "entry": entry, "check": validate(samples, sr, text, lang)}


def delete_ref(rid: str) -> bool:
    """只能删除用户自己的参考音（内置段可覆盖文本，但不删除）。"""
    if (rid or "").startswith("builtin-"):
        return False
    idx = load_index()
    have = any(r.get("id") == rid for r in idx["refs"])
    if not have:
        return False
    idx["refs"] = [r for r in idx["refs"] if r.get("id") != rid]
    save_index(idx)
    for p in (ref_path(rid), ref_text_path(rid)):
        try:
            if os.path.exists(p):
                os.remove(p)
        except Exception:
            pass
    return True


# ---------------- 音频读取 / 转换 ----------------
def _resample_linear(x, sr: int, target: int):
    if not sr or sr == target or len(x) == 0:
        return x
    n = max(1, int(round(len(x) * target / float(sr))))
    src_idx = np.linspace(0, len(x) - 1, num=n, dtype=np.float64)
    return np.interp(src_idx, np.arange(len(x)), x).astype(np.float32)


def _read_wave_fallback(path: str):
    import wave
    with wave.open(path, "rb") as w:
        sr = w.getframerate()
        ch = w.getnchannels()
        sw = w.getsampwidth()
        raw = w.readframes(w.getnframes())
    if sw == 1:
        pcm = (np.frombuffer(raw, dtype=np.uint8).astype(np.float32) - 128.0) / 128.0
    elif sw == 2:
        pcm = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
    elif sw == 3:
        b = np.frombuffer(raw, dtype=np.uint8).reshape(-1, 3)
        v = b[:, 0].astype(np.int32) | (b[:, 1].astype(np.int32) << 8) | (b[:, 2].astype(np.int8).astype(np.int32) << 16)
        pcm = v.astype(np.float32) / 8388608.0
    elif sw == 4:
        pcm = np.frombuffer(raw, dtype=np.int32).astype(np.float32) / 2147483648.0
    else:
        raise ValueError(f"不支持的 WAV 采样位深：{sw * 8} bit")
    if ch > 1:
        pcm = pcm.reshape(-1, ch).mean(axis=1)
    return pcm.astype(np.float32), int(sr)


def read_audio(path: str) -> tuple:
    """读取 WAV / MP3 / FLAC / OGG 为 (float32 单声道, 采样率)。M4A/AAC 仅在系统装了 ffmpeg 时转换。"""
    ext = os.path.splitext(path)[1].lower()
    if ext in FFMPEG_EXTS:
        ff = shutil.which("ffmpeg")
        if not ff:
            raise ValueError(
                f"当前版本暂不能直接导入 {ext.lstrip('.').upper()}（软件内置解码器只支持 WAV / MP3 / FLAC / OGG）。\n"
                "请先用系统自带播放器或在线工具转成 WAV 或 MP3 再导入；\n"
                "或在本机安装 ffmpeg 后重启软件即可自动支持 M4A/AAC。")
        import subprocess
        p = subprocess.run([ff, "-v", "error", "-i", path, "-f", "wav", "-ac", "1", "pipe:1"],
                           capture_output=True)
        if p.returncode != 0 or len(p.stdout) < 100:
            raise ValueError(f"ffmpeg 转码失败：{p.stderr.decode('utf-8', 'ignore')[:200]}")
        tmp = os.path.join(config.outputs_dir(), "_clone_import_tmp.wav")
        os.makedirs(config.outputs_dir(), exist_ok=True)
        with open(tmp, "wb") as f:
            f.write(p.stdout)
        try:
            return _read_wave_fallback(tmp)
        finally:
            try:
                os.remove(tmp)
            except Exception:
                pass
    try:
        import soundfile as sf
        data, sr = sf.read(path, dtype="float32", always_2d=True)
        mono = data.mean(axis=1) if data.shape[1] > 1 else data[:, 0]
        return np.asarray(mono, dtype=np.float32), int(sr)
    except Exception as e:
        if ext == ".wav":
            return _read_wave_fallback(path)
        raise ValueError(f"读取音频失败（{os.path.basename(path)}）：{e}")


def _trim_silence(x, sr: int, thr: float = 0.006, pad: float = 0.06):
    """去掉首尾多余静音（保留 60 ms 余量），太激进时退回原音频。"""
    if len(x) == 0:
        return x
    loud = np.abs(x) > thr
    if not np.any(loud):
        return x
    i0 = int(np.argmax(loud))
    i1 = len(x) - int(np.argmax(loud[::-1]))
    p = int(sr * pad)
    i0, i1 = max(0, i0 - p), min(len(x), i1 + p)
    if i1 - i0 < sr * 0.5:
        return x
    return x[i0:i1]


def validate(samples, sr: int, text: str = "", lang: str = "zh") -> dict:
    """参考音体检：时长、静音占比、削波、字数/时长是否匹配。"""
    warnings, errors = [], []
    x = np.asarray(samples, dtype=np.float32).reshape(-1)
    dur = float(len(x) / sr) if sr else 0.0
    if dur <= 0:
        errors.append("音频是空的")
    if 0 < dur < MIN_SEC:
        errors.append(f"时长只有 {dur:.1f} 秒，太短（最少 {MIN_SEC:.0f} 秒，推荐 {GOOD_MIN:.0f}–{GOOD_MAX:.0f} 秒）")
    elif dur > MAX_SEC:
        warnings.append(f"时长 {dur:.1f} 秒偏长（推荐 {GOOD_MIN:.0f}–{GOOD_MAX:.0f} 秒，保存时已截到 {MAX_SEC:.0f} 秒）")
    elif dur < GOOD_MIN or dur > GOOD_MAX:
        warnings.append(f"时长 {dur:.1f} 秒，建议 3–10 秒")
    # 静音占比
    if len(x) > 0 and sr:
        frame = max(1, int(sr * 0.02))
        n = len(x) // frame
        if n >= 2:
            rms = np.sqrt(np.mean(x[: n * frame].reshape(n, frame) ** 2, axis=1) + 1e-12)
            quiet = float(np.mean(rms < 0.01))
            if quiet > 0.5:
                warnings.append(f"静音占比 {quiet * 100:.0f}%，太多环境噪声或停顿")
        clip = float(np.mean(np.abs(x) > 0.985))
        if clip > 0.01:
            warnings.append(f"有 {clip * 100:.1f}% 采样点接近满幅，可能削波，建议调低录音音量")
    # 字数 / 时长
    t = (text or "").strip()
    if dur > 0:
        n_cjk = len(re.findall(r"[\u4e00-\u9fff]", t))
        n_en = len(re.findall(r"[A-Za-z]+(?:'[A-Za-z]+)?", t))
        if n_cjk:
            cps = n_cjk / dur
            if cps < 2.2 or cps > 7.5:
                warnings.append(f"参考文本 {n_cjk} 字 / {dur:.1f} 秒 = {cps:.1f} 字/秒，和正常朗读（约 4–5 字/秒）差得较多，请核对文本是否与音频逐字对应")
        if n_en and not n_cjk:
            wps = n_en / dur
            if wps < 1.2 or wps > 5.2:
                warnings.append(f"参考文本 {n_en} 词 / {dur:.1f} 秒 = {wps:.1f} 词/秒，和正常朗读（约 2.5–3 词/秒）差得较多，请核对文本是否与音频逐字对应")
    if not t:
        warnings.append("还没有填写参考文本：Pocket TTS 不需要，ZipVoice 必须填逐字对应的文本才能合成")
    return {"dur": round(dur, 2), "sr": sr, "ok": not errors, "errors": errors, "warnings": warnings}


def import_file(path: str, name: str = "", text: str = "", lang: str = "", auto_lang=True) -> dict:
    """导入 WAV / MP3 / FLAC / OGG（M4A 需 ffmpeg）：解码 → 单声道 → 去首尾静音 → 超长截断 → 存标准 WAV。"""
    x, sr = read_audio(path)
    if len(x) == 0:
        raise ValueError("音频里没有任何采样点")
    x = _trim_silence(x, sr)
    trimmed = ""
    if len(x) / float(sr) > HARD_CUT:
        x = x[: int(sr * MAX_SEC)]
        trimmed = f"原音频超过 {HARD_CUT:.0f} 秒，已截取前 {MAX_SEC:.0f} 秒"
    dur = len(x) / float(sr) if sr else 0
    if dur < MIN_SEC:
        raise ValueError(f"音频时长 {dur:.1f} 秒，太短（至少 {MIN_SEC:.0f} 秒，推荐 3–10 秒）")
    # 自动判语种（用户没选时）
    if auto_lang or not lang:
        n_cjk = len(re.findall(r"[\u4e00-\u9fff]", text or ""))
        n_en = len(re.findall(r"[A-Za-z]+", text or ""))
        lang = "en" if (n_en and not n_cjk) else ("mix" if (n_cjk and n_en) else "zh")
    if not name:
        name = os.path.splitext(os.path.basename(path))[0]
    res = save_ref(x, sr, text, name, lang=lang, source="导入", prefix="user")
    if trimmed:
        res["check"]["warnings"].insert(0, trimmed)
    return res


# ---------------- 现场录音（Win32 MCI，0 MB 依赖） ----------------
_MCI_ALIAS = "ttslabclone"


def _mci(cmd: str) -> str:
    import ctypes
    buf = ctypes.create_unicode_buffer(512)
    err = ctypes.windll.winmm.mciSendStringW(cmd, buf, 511, 0)
    if err:
        msg = ctypes.create_unicode_buffer(256)
        try:
            ctypes.windll.winmm.mciGetErrorStringW(err, msg, 255)
        except Exception:
            pass
        raise RuntimeError(f"录音命令失败（{err}）：{msg.value or cmd}")
    return buf.value


def _safe_mci(path: str) -> str:
    return os.path.abspath(path).replace("\\", "/")


class Recorder:
    """Windows MCI 现场录音：16 kHz / 16-bit / 单声道 WAV（clone 模型的标准参考音格式）。"""

    def __init__(self):
        self.active = False
        self.t0 = 0.0

    def start(self):
        if os.name != "nt":
            raise RuntimeError("现场录音只支持 Windows（可改用「导入」上传已录好的 WAV / MP3）")
        try:
            _mci(f"close {_MCI_ALIAS}")
        except Exception:
            pass
        try:
            _mci(f"open new type waveaudio alias {_MCI_ALIAS}")
            _mci(f"set {_MCI_ALIAS} time format ms bitspersample 16 channels 1 samplespersec {REC_RATE} "
                 f"alignment 2 bytespersec {REC_RATE * 2}")
            _mci(f"record {_MCI_ALIAS}")
        except Exception as e:
            try:
                _mci(f"close {_MCI_ALIAS}")
            except Exception:
                pass
            raise RuntimeError(f"打开麦克风失败：{e}\n请检查系统设置 → 隐私和安全性 → 麦克风 → 允许桌面应用访问麦克风，并确认有可用的输入设备。")
        self.active = True
        self.t0 = time.time()

    def elapsed(self) -> float:
        return (time.time() - self.t0) if self.active else 0.0

    def stop(self, wav_path: str) -> float:
        """停止并保存为 WAV，返回录音秒数。"""
        if not self.active:
            return 0.0
        self.active = False
        try:
            _mci(f"stop {_MCI_ALIAS}")
        except Exception:
            pass
        os.makedirs(os.path.dirname(os.path.abspath(wav_path)), exist_ok=True)
        try:
            if os.path.exists(wav_path):
                os.remove(wav_path)
        except Exception:
            pass
        try:
            _mci(f'save {_MCI_ALIAS} "{_safe_mci(wav_path)}"')
        finally:
            try:
                _mci(f"close {_MCI_ALIAS}")
            except Exception:
                pass
        x, sr = read_audio(wav_path)
        return float(len(x) / sr) if sr else 0.0

    def abort(self):
        if not self.active:
            return
        self.active = False
        try:
            _mci(f"stop {_MCI_ALIAS}")
        except Exception:
            pass
        try:
            _mci(f"close {_MCI_ALIAS}")
        except Exception:
            pass


def save_recording(wav_path: str, text: str, name: str, lang: str = "zh") -> dict:
    """把现场录好的 wav 做去静音 / 截断后存进参考音库。"""
    x, sr = read_audio(wav_path)
    if len(x) == 0:
        raise ValueError("没有录到声音（0 个采样点），请检查麦克风是否被占用或静音")
    x = _trim_silence(x, sr)
    if len(x) / float(sr) > MAX_SEC:
        x = x[: int(sr * MAX_SEC)]
    dur = len(x) / float(sr)
    if dur < MIN_SEC:
        raise ValueError(f"录制时长只有 {dur:.1f} 秒，太短（至少 {MIN_SEC:.0f} 秒，推荐 3–10 秒）")
    res = save_ref(x, sr, text, name or time.strftime("现场录音 %m%d-%H%M"), lang=lang,
                   source="现场录音", prefix="rec")
    return res


# ---------------- 音色相似（近似分） ----------------
def _mel_filter(sr=16000, n_fft=512, n_mels=40, fmin=80.0, fmax=7600.0):
    def hz2mel(f):
        return 2595.0 * np.log10(1.0 + f / 700.0)

    def mel2hz(m):
        return 700.0 * (10.0 ** (m / 2595.0) - 1.0)

    mels = np.linspace(hz2mel(fmin), hz2mel(fmax), n_mels + 2)
    hz = mel2hz(mels)
    bins = np.floor((n_fft + 1) * hz / sr).astype(int)
    fb = np.zeros((n_mels, n_fft // 2 + 1), dtype=np.float32)
    for i in range(1, n_mels + 1):
        l, c, r = bins[i - 1], max(bins[i], bins[i - 1] + 1), max(bins[i + 1], bins[i] + 1)
        c, r = min(c, n_fft // 2), min(r, n_fft // 2)
        if c > l:
            fb[i - 1, l:c] = (np.arange(l, c) - l) / float(c - l)
        if r > c:
            fb[i - 1, c:r] = (r - np.arange(c, r)) / float(r - c)
    return fb


_MEL_FB = None


def _logmel(x, sr: int, n_mels=40):
    """16 kHz 重采样后做 25 ms 窗 / 10 ms 帧的对数 Mel 谱，返回 (帧数, n_mels)。"""
    global _MEL_FB
    x = _resample_linear(np.asarray(x, dtype=np.float32).reshape(-1), sr, 16000)
    if len(x) < 400:
        x = np.pad(x, (0, 400 - len(x)))
    if _MEL_FB is None:
        _MEL_FB = _mel_filter()
    n_fft, win, hop = 512, 400, 160
    n_frames = 1 + (len(x) - win) // hop
    idx = np.arange(win)[None, :] + hop * np.arange(n_frames)[:, None]
    frames = x[idx] * np.hanning(win).astype(np.float32)[None, :]
    spec = np.abs(np.fft.rfft(frames, n=n_fft, axis=1)) ** 2
    mel = spec @ _MEL_FB.T
    return np.log(np.maximum(mel, 1e-8)).astype(np.float32)


def color_similarity(ref_samples, ref_sr: int, gen_samples, gen_sr: int) -> float:
    """音色相似（近似分）0–100：参考音与生成音的对数 Mel 谱统计量（均值+标准差）余弦相似度。

    注意：这是纯 numpy 算的声学近似指标（反映音高、共振峰与频谱包络的整体接近程度），
    不是专业说话人向量（embedding）相似度，只作参考，不代表主观听感分。
    """
    try:
        a = _logmel(ref_samples, ref_sr)
        b = _logmel(gen_samples, gen_sr)
        va = np.concatenate([a.mean(axis=0), a.std(axis=0)])
        vb = np.concatenate([b.mean(axis=0), b.std(axis=0)])
        na, nb = float(np.linalg.norm(va)), float(np.linalg.norm(vb))
        if na < 1e-9 or nb < 1e-9:
            return 0.0
        cos = float(np.dot(va, vb) / (na * nb))
        return round(max(0.0, min(1.0, cos)) * 100.0, 1)
    except Exception:
        return 0.0