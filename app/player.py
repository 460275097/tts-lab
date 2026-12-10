"""极简音频播放（Windows winsound）与播放列表。"""
import os
import winsound


def play(path: str):
    winsound.PlaySound(path, winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_NODEFAULT)


def stop():
    winsound.PlaySound(None, winsound.SND_PURGE)


def exists(path: str) -> bool:
    return bool(path) and os.path.exists(path)
