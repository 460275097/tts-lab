"""全局路径与配置。"""
import json
import os
import sys
import time

APP_NAME = "朗读模型试听台（中文 / 英文 / 中英混合 / 克隆 / 情绪 / 原生情绪引擎）"
APP_VERSION = "1.8.0"

PRESET_ENDPOINTS = [
    "https://hf-mirror.com",
    "https://hf-mirror.net",
    "https://huggingface.co",
]

# threads = 0 表示「自动」：由 auto_threads() 按 CPU 物理核心数决定（上限 8）。
# 实测（i5-6200U 2 核 4 线程）：2 线程最快，4 线程慢 20~50%，8 线程慢 2~4 倍，16 线程慢 3~6 倍。
DEFAULT_SETTINGS = {
    "endpoint": "https://hf-mirror.com",
    "threads": 0,
    "threads_ver": 2,
    "last_model": "",
    "last_source": "",
}


def physical_cores() -> int:
    """CPU 物理核心数（Windows 走 GetLogicalProcessorInformationEx，失败则按逻辑核数估算）。"""
    try:
        if sys.platform == "win32":
            import ctypes
            from ctypes import wintypes
            k32 = ctypes.WinDLL("kernel32", use_last_error=True)
            fn = k32.GetLogicalProcessorInformationEx
            fn.argtypes = [wintypes.DWORD, ctypes.c_void_p, ctypes.POINTER(wintypes.DWORD)]
            fn.restype = wintypes.BOOL
            # RelationProcessorCore = 0
            size = wintypes.DWORD(0)
            fn(0, None, ctypes.byref(size))
            if size.value:
                buf = ctypes.create_string_buffer(size.value)
                if fn(0, buf, ctypes.byref(size)):
                    n, off, raw = 0, 0, buf.raw
                    while off + 8 <= len(raw):
                        rel = int.from_bytes(raw[off:off + 4], "little")
                        sz = int.from_bytes(raw[off + 4:off + 8], "little")
                        if rel == 0:
                            n += 1
                        if sz <= 0:
                            break
                        off += sz
                    if n > 0:
                        return n
    except Exception:
        pass
    logical = os.cpu_count() or 4
    return max(1, logical // 2) if logical >= 4 else logical


def auto_threads() -> int:
    """自动线程数：物理核心数，夹在 2~8 之间（16 线程在绝大多数电脑上只会更慢）。"""
    return int(max(2, min(8, physical_cores())))


def threads_of(settings: dict = None) -> int:
    """把设置里的线程值换算成实际线程数：0/空/非法 = 自动。"""
    s = settings if settings is not None else load_settings()
    try:
        t = int(s.get("threads", 0) or 0)
    except Exception:
        t = 0
    if t <= 0:
        return auto_threads()
    return max(1, min(16, t))


def app_root() -> str:
    """程序所在目录：打包后为 exe 所在目录，源码运行时为项目根目录。"""
    if getattr(sys, "frozen", False):
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def models_dir() -> str:
    return os.path.join(app_root(), "models")


def resource_dir() -> str:
    """随程序打包的只读资源目录：打包后是 PyInstaller 的临时解包目录，源码运行时是项目根目录。"""
    base = getattr(sys, "_MEIPASS", "")
    return base or app_root()


def assets_dir() -> str:
    """随程序打包的只读资源：打包后在 _MEIPASS/assets，源码运行时在 app/assets。"""
    cands = [os.path.join(resource_dir(), "assets"),
             os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets")]
    for c in cands:
        if os.path.isdir(c):
            return c
    return cands[0]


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
            old = json.load(f)
    except Exception:
        old = {}
    if isinstance(old, dict):
        # v1.4.2 起线程默认「自动」：旧版本写死的 threads=4 迁成 0（自动），只迁一次
        if old.get("threads_ver", 1) != 2:
            old["threads"] = 0
            old["threads_ver"] = 2
        s.update(old)
    return s


def save_settings(s: dict):
    try:
        with open(settings_path(), "w", encoding="utf-8") as f:
            json.dump(s, f, ensure_ascii=False, indent=2)
    except Exception:
        pass


def log_path() -> str:
    """运行日志：排障时让对方直接把 outputs\\运行日志.txt 发回来。"""
    return os.path.join(outputs_dir(), "运行日志.txt")


def log(msg: str):
    """写一行带时间戳的运行日志；超过 400 KB 自动改名为 .old，绝不抛异常。"""
    try:
        p = log_path()
        os.makedirs(os.path.dirname(p), exist_ok=True)
        try:
            if os.path.getsize(p) > 400 * 1024:
                old = p + ".old"
                if os.path.exists(old):
                    os.remove(old)
                os.replace(p, old)
        except Exception:
            pass
        with open(p, "a", encoding="utf-8") as f:
            f.write(time.strftime("%Y-%m-%d %H:%M:%S") + "  " + str(msg) + "\n")
    except Exception:
        pass
