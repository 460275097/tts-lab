"""模型获取：HF 镜像下载、GitHub 仓库打包下载、模型压缩包解压。"""
import os
import re
import shutil
import tarfile
import threading
import zipfile
from urllib.parse import urlparse

import requests
from huggingface_hub import HfApi, hf_hub_download

from . import config, detect

TORCH_PATTERNS = (".pth", ".pt", ".safetensors", ".ckpt", ".h5", ".msgpack", ".pth.tar", ".ptl")
VOCOS_LOCAL = "vocos-22khz-univ.onnx"
# 优先从 HF 镜像取（国内可直连）；镜像没有时再走 GitHub 加速前缀
VOCOS_SOURCES = [
    ("hf", "BSC-LT/vocos-mel-22khz", "mel_spec_22khz_univ.onnx"),
    ("hf", "Phoonnx/vocoders-vocos-mel-22khz-univ", "model.onnx"),
]
VOCOS_URL = ("https://github.com/k2-fsa/sherpa-onnx/releases/download/"
             "vocoder-models/vocos-22khz-univ.onnx")

# GitHub 在国内经常拿不到 release 资源，按顺序尝试镜像前缀
GH_MIRRORS = ["https://gh-proxy.com/", "https://ghfast.top/", "https://ghproxy.net/", ""]


def github_candidates(url: str):
    if "github.com" in url:
        return [m + url for m in GH_MIRRORS]
    return [url]

HEADERS = {"User-Agent": "TTS-Listening-Lab/1.3"}


def sanitize(name: str) -> str:
    name = re.sub(r"[^\w\-.]+", "_", name).strip("_")
    return name[:60] or "model"


def parse_source(src: str):
    s = (src or "").strip()
    if not s:
        raise ValueError("请填写仓库地址或下载链接")
    low = s.lower()
    if low.startswith(("http://", "https://")):
        path = urlparse(s).path.strip("/")
        parts = [p for p in path.split("/") if p]
        if low.split("?")[0].endswith((".tar.bz2", ".zip", ".tar.gz", ".tgz")):
            return "archive", s
        if "huggingface.co" in low or "hf-mirror.com" in low:
            if parts and parts[0] == "models":
                parts = parts[1:]
            if len(parts) >= 2:
                return "hf", f"{parts[0]}/{parts[1]}"
            raise ValueError("链接里没有解析到 作者/仓库名")
        if "github.com" in low:
            if len(parts) >= 2:
                return "github", f"{parts[0]}/{parts[1]}"
            raise ValueError("链接里没有解析到 GitHub 仓库名")
        if low.split("?")[0].endswith(".onnx"):
            return "archive", s
        return "archive", s
    if re.fullmatch(r"[\w.\-]+/[\w.\-]+", s):
        return "hf", s
    raise ValueError("无法识别的地址，支持：作者/仓库名、HF 链接、GitHub 链接、模型压缩包直链")


def _probe_range(url: str, timeout=(8, 15)):
    """能不能分片？返回 (总字节, 是否支持 Range)。"""
    try:
        r = requests.head(url, headers=HEADERS, timeout=timeout, allow_redirects=True)
        size = int(r.headers.get("Content-Length") or 0)
        ok = r.status_code == 200 and r.headers.get("Accept-Ranges", "").lower() == "bytes"
        if size == 0:
            return 0, False
        return size, ok
    except Exception:
        return 0, False


def _range_fetch(url: str, start: int, end: int, dest: str, on_bytes, cancel):
    headers = dict(HEADERS)
    headers["Range"] = f"bytes={start}-{end}"
    with requests.get(url, headers=headers, stream=True, timeout=(10, 60),
                      allow_redirects=True) as r:
        if r.status_code not in (200, 206):
            raise RuntimeError(f"HTTP {r.status_code}")
        with open(dest, "wb") as f:
            for chunk in r.iter_content(chunk_size=256 * 1024):
                if cancel is not None and cancel.is_set():
                    raise RuntimeError("已取消")
                if not chunk:
                    continue
                f.write(chunk)
                on_bytes(len(chunk))


def _parallel_download(url: str, dest: str, on_progress, cancel, threads=4, min_size=4 * 1024 * 1024):
    """分片多线程下载：国内单连接受限时，4 条 Range 往往比一条快几倍。"""
    size, ok = _probe_range(url)
    if not ok or size < min_size:
        return False
    part = dest + ".part"
    lock = threading.Lock()
    done = [0]
    seg = size // threads + 1
    pieces = []

    def on_bytes(n):
        with lock:
            done[0] += n
            if on_progress:
                on_progress(min(done[0], size), size)

    def worker(i, start, end):
        p = f"{part}.{i}"
        pieces.append((i, p))
        _range_fetch(url, start, end, p, on_bytes, cancel)

    pool = []
    for i in range(threads):
        start = i * seg
        end = min(size - 1, start + seg - 1)
        if start > end:
            break
        t = threading.Thread(target=worker, args=(i, start, end), daemon=True)
        t.start()
        pool.append(t)
    for t in pool:
        t.join()
    if cancel is not None and cancel.is_set():
        raise RuntimeError("已取消")
    got = sum(os.path.getsize(p) for _, p in pieces if os.path.exists(p))
    if got != size:
        for _, p in pieces:
            try:
                os.remove(p)
            except Exception:
                pass
        raise RuntimeError(f"分片校验不一致（{got}/{size}）")
    with open(part, "wb") as out:
        for i in range(threads):
            p = f"{part}.{i}"
            if os.path.exists(p):
                with open(p, "rb") as f:
                    shutil.copyfileobj(f, out)
                os.remove(p)
    os.replace(part, dest)
    return True


def http_stream(url: str, dest: str, on_progress=None, cancel=None, timeout=(10, 30), threads=4):
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    tmp = dest + ".part"
    last_err = None
    for u in github_candidates(url):
        try:
            if threads > 1:
                try:
                    if _parallel_download(u, dest, on_progress, cancel, threads=threads):
                        return dest
                except RuntimeError:
                    raise
                except Exception:
                    pass  # 分片失败就退回单连接
            with requests.get(u, stream=True, headers=HEADERS, timeout=timeout, allow_redirects=True) as r:
                r.raise_for_status()
                total = int(r.headers.get("Content-Length") or 0)
                done = 0
                with open(tmp, "wb") as f:
                    for chunk in r.iter_content(chunk_size=1024 * 512):
                        if cancel is not None and cancel.is_set():
                            raise RuntimeError("已取消")
                        if not chunk:
                            continue
                        f.write(chunk)
                        done += len(chunk)
                        if on_progress:
                            on_progress(done, total)
            os.replace(tmp, dest)
            return dest
        except RuntimeError:
            raise
        except Exception as e:
            last_err = e
            try:
                if os.path.exists(tmp) and os.path.getsize(tmp) == 0:
                    os.remove(tmp)
            except Exception:
                pass
            continue
    raise last_err if last_err else RuntimeError("下载失败")


def list_hf_files(repo: str, endpoint: str):
    api = HfApi(endpoint=endpoint)
    info = api.model_info(repo, files_metadata=True)
    files = []
    for s in info.siblings:
        name = s.rfilename
        if name.lower().endswith(TORCH_PATTERNS) or name.startswith(".git/"):
            continue
        files.append((name, int(s.size or 0)))
    return files


def download_hf(repo: str, dest: str, endpoint: str, on_progress=None, cancel=None):
    files = list_hf_files(repo, endpoint)
    if not any(f.lower().endswith(".onnx") for f, _ in files):
        raise ValueError("该仓库里没有 .onnx 权重，可能是代码仓库，无法直接试听")
    total = sum(sz for _, sz in files) or 1
    done_base = 0
    os.makedirs(dest, exist_ok=True)
    for name, size in files:
        target = os.path.join(dest, *name.split("/"))
        if os.path.exists(target) and os.path.getsize(target) == size:
            done_base += size
            if on_progress:
                on_progress(done_base, total)
            continue

        def cb(d, t, _b=done_base, _s=size, _tot=total):
            if on_progress:
                on_progress(_b + d, _tot)

        url = f"{endpoint.rstrip('/')}/{repo}/resolve/main/" + name.replace("#", "%23")
        http_stream(url, target, cb, cancel)
        done_base += size
        if on_progress:
            on_progress(done_base, total)
    return dest


def _strip_top_dir(name: str) -> str:
    parts = name.split("/")
    return "/".join(parts[1:]) if len(parts) > 1 else ""


def extract_archive(path: str, dest: str):
    os.makedirs(dest, exist_ok=True)
    low = path.lower()
    if low.endswith(".zip"):
        with zipfile.ZipFile(path) as z:
            for m in z.infolist():
                rel = _strip_top_dir(m.filename)
                if not rel:
                    continue
                out = os.path.join(dest, rel)
                if m.is_dir():
                    os.makedirs(out, exist_ok=True)
                    continue
                os.makedirs(os.path.dirname(out), exist_ok=True)
                with z.open(m) as src, open(out, "wb") as f:
                    shutil.copyfileobj(src, f)
    else:
        with tarfile.open(path, "r:*") as t:
            for m in t.getmembers():
                rel = _strip_top_dir(m.name)
                if not rel or not m.isfile():
                    continue
                out = os.path.join(dest, rel)
                os.makedirs(os.path.dirname(out), exist_ok=True)
                with t.extractfile(m) as src, open(out, "wb") as f:
                    shutil.copyfileobj(src, f)


def download_github(repo: str, dest: str, on_progress=None, cancel=None):
    """下载 GitHub 仓库源码包，用于存放 ONNX 权重的仓库。"""
    os.makedirs(dest, exist_ok=True)
    tmp_zip = os.path.join(dest, "_repo.zip")
    last_err = None
    for ref in ("HEAD", "main", "master"):
        url = f"https://github.com/{repo}/archive/refs/heads/{ref}.zip" if ref != "HEAD" \
            else f"https://github.com/{repo}/archive/HEAD.zip"
        try:
            http_stream(url, tmp_zip, on_progress, cancel)
            break
        except Exception as e:
            last_err = e
    else:
        raise ValueError(f"GitHub 仓库下载失败：{last_err}")
    extract_archive(tmp_zip, dest)
    try:
        os.remove(tmp_zip)
    except Exception:
        pass
    return dest


def _has_vocoder_meta(path: str) -> bool:
    try:
        import onnx
        m = onnx.load(path, load_external_data=False)
        return any(p.key == "model_type" for p in m.metadata_props)
    except Exception:
        return False


def _patch_vocoder(src: str, dst: str) -> bool:
    """BSC 的 22k 声码器与 sherpa 官方同图，但缺 model_type 元数据，补上后才能被 sherpa 接受。"""
    try:
        import onnx
        m = onnx.load(src)
        if any(p.key == "model_type" for p in m.metadata_props):
            if os.path.abspath(src) != os.path.abspath(dst):
                shutil.copyfile(src, dst)
            return True
        del m.metadata_props[:]
        for k, v in [("model_type", "matcha-tts vocos"), ("sample_rate", "22050"),
                     ("version", "1"), ("language", "chinese English"),
                     ("n_speakers", "1"), ("use_eos_bos", "1")]:
            e = m.metadata_props.add()
            e.key = k
            e.value = v
        onnx.save(m, dst)
        return True
    except Exception:
        return False


def ensure_vocoder(on_progress=None) -> str:
    """Matcha 系需要独立声码器，下载一次后复用。"""
    path = os.path.join(config.shared_dir(), VOCOS_LOCAL)
    if os.path.exists(path) and os.path.getsize(path) > 30 * 1024 * 1024 and _has_vocoder_meta(path):
        return path
    last_err = None
    for kind, repo, fname in VOCOS_SOURCES:
        try:
            p = hf_hub_download(repo, fname,
                                endpoint=config.load_settings().get("endpoint", "https://hf-mirror.com"),
                                local_dir=config.shared_dir())
            if _patch_vocoder(p, path):
                return path
        except Exception as e:
            last_err = e
    try:
        if on_progress is None:
            http_stream(VOCOS_URL, path)
        else:
            http_stream(VOCOS_URL, path, on_progress)
        return path
    except Exception as e:
        raise RuntimeError(f"声码器下载失败（{last_err} / {e}）")


def fetch(src: str, endpoint: str, on_progress=None, cancel=None) -> tuple:
    """统一入口，返回 (模型目录, 识别结果)。HF 下载失败会自动换镜像重试。"""
    kind, data = parse_source(src)
    name = sanitize(data.split("/")[-1] if kind != "archive" else os.path.basename(urlparse(data).path))
    dest = os.path.join(config.models_dir(), name)
    if kind == "hf":
        from .mirrors import HF_FALLBACK
        chain = [endpoint] + [m for m in HF_FALLBACK if m != endpoint]
        last_err = None
        for ep in chain:
            if cancel is not None and cancel.is_set():
                raise RuntimeError("已取消")
            try:
                download_hf(data, dest, ep, on_progress, cancel)
                last_err = None
                break
            except RuntimeError:
                raise
            except Exception as e:
                last_err = e
                if on_progress:
                    on_progress(0, 1)
                continue
        if last_err is not None:
            raise ValueError(f"所有镜像都失败，最后一个错误：{last_err}")
    elif kind == "github":
        download_github(data, dest, on_progress, cancel)
    else:
        # 直链：压缩包或单个文件
        fn = os.path.basename(urlparse(data).path) or "download.bin"
        tmp = os.path.join(dest, "_download_" + fn)
        http_stream(data, tmp, on_progress, cancel)
        if fn.lower().endswith((".zip", ".tar.bz2", ".tar.gz", ".tgz", ".tar")):
            extract_archive(tmp, dest)
            os.remove(tmp)
        else:
            os.makedirs(dest, exist_ok=True)
            os.replace(tmp, os.path.join(dest, fn))
    spec = detect.detect(dest)
    spec["source"] = src
    spec["name"] = name
    return dest, spec
