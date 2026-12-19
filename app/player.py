"""音频播放与声卡自检。

播放通道按可靠性排三级：
  ① MCI（winmm.mciSendStringW）：能查「是否真的在播」，打不开/播不了会返回错误码 →
     立刻走下一级，不会出现「界面说正在播、实际没声」；
  ② winsound.PlaySound（异步）；
  ③ 系统默认播放器（os.startfile）。
每次播放的通道、wav 参数、失败原因记在 last_info() 里，界面写入 outputs\\运行日志.txt。
"""
import ctypes
import os
import wave
from ctypes import wintypes

import winsound

_ALIAS = "ttslab_play"
_LAST = {"engine": "", "path": "", "err": "", "wav": {}}
_WINMM = None


def _winmm():
    global _WINMM
    if _WINMM is None:
        try:
            d = ctypes.WinDLL("winmm", use_last_error=True)
            d.mciSendStringW.argtypes = [wintypes.LPCWSTR, wintypes.LPWSTR, wintypes.UINT,
                                         wintypes.HANDLE]
            d.mciSendStringW.restype = wintypes.UINT
            d.mciGetErrorStringW.argtypes = [wintypes.DWORD, wintypes.LPWSTR, wintypes.UINT]
            d.mciGetErrorStringW.restype = wintypes.BOOL
            _WINMM = d
        except Exception:
            _WINMM = False
    return _WINMM or None


def _mci(cmd: str) -> tuple:
    """发一条 MCI 命令，返回 (错误码, 输出或错误说明)；错误码 0 = 成功。"""
    d = _winmm()
    if d is None:
        return -1, "winmm 不可用"
    try:
        buf = ctypes.create_unicode_buffer(512)
        rc = int(d.mciSendStringW(cmd, buf, 511, 0))
        if rc:
            eb = ctypes.create_unicode_buffer(512)
            try:
                d.mciGetErrorStringW(rc, eb, 511)
            except Exception:
                pass
            return rc, (eb.value or f"MCI 错误码 {rc}")
        return 0, buf.value
    except Exception as e:
        return -1, str(e)


def devices() -> int:
    """系统能用的音频输出设备数。-1 表示查询失败，0 表示一个都没有（远程桌面常见）。"""
    try:
        d = _winmm()
        if d is None:
            return -1
        return int(d.waveOutGetNumDevs())
    except Exception:
        return -1


def wav_info(path: str) -> dict:
    """读 wav 头：采样率 / 声道 / 位数 / 时长。读不了返回 error。"""
    out = {"size": os.path.getsize(path) if path and os.path.exists(path) else 0}
    if not path or not os.path.exists(path):
        out["error"] = "文件不存在"
        return out
    try:
        with wave.open(path, "rb") as w:
            sr = w.getframerate()
            frames = w.getnframes()
            out.update({"sr": sr, "channels": w.getnchannels(), "sampwidth": w.getsampwidth(),
                        "frames": frames, "dur": (frames / sr) if sr else 0.0})
        if not out.get("frames"):
            out["error"] = "wav 里没有音频帧（0 个采样点）"
    except Exception as e:
        out["error"] = f"wav 文件损坏或不是标准 PCM：{e}"
    return out


def last_info() -> dict:
    return dict(_LAST)


def last_engine() -> str:
    return _LAST.get("engine", "")


def stop():
    try:
        _mci(f"stop {_ALIAS}")
        _mci(f"close {_ALIAS}")
    except Exception:
        pass
    try:
        winsound.PlaySound(None, winsound.SND_PURGE)
    except Exception:
        pass


def is_playing() -> bool:
    rc, mode = _mci(f"status {_ALIAS} mode")
    return rc == 0 and mode.strip().lower() == "playing"


def play(path: str) -> bool:
    """播放 wav，成功返回 True；三种通道都失败返回 False（原因见 last_info()['err']）。"""
    path = os.path.abspath(path or "")
    stop()
    info = wav_info(path)
    _LAST.update({"engine": "", "path": path, "err": "", "wav": info})

    def fail(msg):
        _LAST["err"] = (_LAST["err"] + "；" + msg) if _LAST["err"] else msg

    if info.get("error"):
        fail(info["error"])

    # ① MCI：可校验是否进入 playing
    rc, msg = _mci(f'open "{path}" type waveaudio alias {_ALIAS}')
    if rc == 0:
        rc2, msg2 = _mci(f"play {_ALIAS}")
        if rc2 == 0:
            _, mode = _mci(f"status {_ALIAS} mode")
            m = (mode or "").strip().lower()
            if m == "playing" or (not m and info.get("dur", 0) < 0.3):
                _LAST["engine"] = "mci"
                return True
            fail(f"MCI 没有进入播放状态（状态：{mode or '空'}）")
        else:
            fail(f"MCI play 失败：{msg2}")
        _mci(f"close {_ALIAS}")
    else:
        fail(f"MCI open 失败：{msg}")

    # ② winsound
    try:
        winsound.PlaySound(path, winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_NODEFAULT)
        _LAST["engine"] = "winsound"
        return True
    except Exception as e:
        fail(f"winsound 失败：{e}")

    # ③ 系统默认播放器
    try:
        os.startfile(path)
        _LAST["engine"] = "shell"
        return True
    except Exception as e:
        fail(f"系统播放器失败：{e}")

    _LAST["engine"] = ""
    return False


def play_external(path: str) -> bool:
    stop()
    try:
        os.startfile(path)
        _LAST.update({"engine": "shell", "path": os.path.abspath(path), "err": "", "wav": wav_info(path)})
        return True
    except Exception as e:
        _LAST.update({"engine": "", "err": str(e)})
        return False


def exists(path: str) -> bool:
    return bool(path) and os.path.exists(path)


def device_desc() -> str:
    n = devices()
    if n < 0:
        return "无法查询音频设备（系统调用失败）"
    if n == 0:
        return "系统里没有可用的音频输出设备"
    return f"系统检测到 {n} 个音频输出设备"