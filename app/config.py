"""全局路径与配置。"""
import json
import os
import sys

APP_NAME = "中文朗读模型试听台"
APP_VERSION = "1.3"

PRESET_ENDPOINTS = [
    "https://hf-mirror.com",
    "https://hf-mirror.net",
    "https://huggingface.co",
]

DEFAULT_SETTINGS = {
    "endpoint": "https://hf-mirror.com",
    "threads": 4,
    "last_model": "",
    "last_source": "",
}


def app_root() -> str:
    """程序所在目录：打包后为 exe 所在目录，源码运行时为项目根目录。"""
    if getattr(sys, "frozen", False):
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def models_dir() -> str:
    return os.path.join(app_root(), "models")


def outputs_dir() -> str:
    return os.path.join(app_root(), "outputs")


def shared_dir() -> str:
    return os.path.join(models_dir(), "_shared")


def settings_path() -> str:
    return os.path.join(app_root(), "settings.json")


def ensure_dirs():
    for d in (models_dir(), outputs_dir(), shared_dir()):
        os.makedirs(d, exist_ok=True)


def load_settings() -> dict:
    s = dict(DEFAULT_SETTINGS)
    try:
        with open(settings_path(), "r", encoding="utf-8") as f:
            s.update(json.load(f))
    except Exception:
        pass
    return s


def save_settings(s: dict):
    try:
        with open(settings_path(), "w", encoding="utf-8") as f:
            json.dump(s, f, ensure_ascii=False, indent=2)
    except Exception:
        pass
