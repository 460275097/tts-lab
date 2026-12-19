"""模型获取：HF 镜像下载、GitHub 仓库打包下载、模型压缩包解压。"""
import json
import os
import re
import shutil
import tarfile
import threading
import time
import zipfile
from urllib.parse import urlparse

import requests
from huggingface_hub import HfApi, hf_hub_download

from . import config, detect

TORCH_PATTERNS = (".pth", ".pt", ".safetensors", ".ckpt", ".h5", ".msgpack", ".pth.tar", ".ptl")
VOCOS_LOCAL = "vocos-22khz-univ.onnx"
VOCOS16_LOCAL = "vocos-16khz-univ.onnx"
# 优先从 HF 镜像取（国内可直连）；镜像没有时再走 GitHub 加速前缀
VOCOS_SOURCES = [
    ("hf", "BSC-LT/vocos-mel-22khz", "mel_spec_22khz_univ.onnx"),
    ("hf", "Phoonnx/vocoders-vocos-mel-22khz-univ", "model.onnx"),
]
VOCOS_URL = ("https://github.com/k2-fsa/sherpa-onnx/releases/download/"
             "vocoder-models/vocos-22khz-univ.onnx")
# 16 kHz Matcha（如中英混合 matcha-icefall-zh-en）必须配 16k 声码器，否则 sherpa 报采样率不匹配
VOCOS16_SOURCES = [
    ("hf", "wmghf2023/vocos-16khz-univ-mirror", "vocos-16khz-univ.onnx"),
]
VOCOS16_URLS = [
    ("https://modelscope.cn/models/dengcunqin/matcha_tts_zh_en_20251010/resolve/master/"
     "vocos-16khz-univ.onnx"),
    ("https://github.com/k2-fsa/sherpa-onnx/releases/download/vocoder-models/vocos-16khz-univ.onnx"),
]

# GitHub 在国内经常拿不到 release 资源，按顺序尝试镜像前缀
GH_MIRRORS = ["https://gh-proxy.com/", "https://ghfast.top/", "https://ghproxy.net/", ""]

# ZipVoice 克隆模型需要的外部共享文件：24 kHz 声码器（约 52 MB）+ 英文词典（约 6 MB）。
# 两个文件由所有 ZipVoice 档位共用，下载一次缓存到 models/_shared，再复制进各模型目录。
ZIPVOICE_SHARED = {
    "vocos_24khz.onnx": ("https://github.com/k2-fsa/sherpa-onnx/releases/download/vocoder-models/vocos_24khz.onnx",
                         45 * 1024 * 1024),
    "lexicon-en-us.txt": ("https://github.com/k2-fsa/sherpa-onnx/releases/download/tts-models/lexicon-en-us.txt",
                          4 * 1024 * 1024),
}


def github_candidates(url: str):
    if "github.com" in url:
        return [m + url for m in GH_MIRRORS]
    return [url]

HEADERS = {"User-Agent": "TTS-Listening-Lab/1.3"}


def sanitize(name: str) -> str:
    name = re.sub(r"[^\w\-.]+", "_", name).strip("_")
    return name[:60] or "model"


def split_hf_ref(ref: str) -> tuple:
    """把「作者/仓库#子目录」拆成 (仓库, 子目录)；没有子目录返回 (仓库, "")。"""
    s = (ref or "").strip().strip("/")
    if "#" in s:
        repo, sub = s.split("#", 1)
        return repo.strip("/"), sub.strip("/")
    return s, ""


def dir_from_repo(repo: str) -> str:
    """HF 仓库对应的本地模型目录名：仓库名；带子目录时拼成「仓库-子目录末级」。"""
    r, sub = split_hf_ref(repo)
    base = r.split("/")[-1]
    if sub:
        base += "-" + sub.split("/")[-1]
    return sanitize(base)


def source_name(src: str) -> str:
    """按用户输入（仓库名 / 链接 / 带子目录的引用）算出本地目录名。"""
    kind, data = parse_source(src)
    if kind == "hf":
        return dir_from_repo(data)
    if kind == "github":
        return sanitize(data.split("/")[-1])
    return sanitize(os.path.basename(urlparse(data).path) or "model")


def parse_source(src: str):
    s = (src or "").strip()
    if not s:
        raise ValueError("请填写仓库地址或下载链接")
    low = s.lower()
    if low.startswith(("http://", "https://")):
        path = urlparse(s).path.strip("/")
        parts = [p for p in path.split("/") if p]
        if low.split("?")[0].endswith((".tar.bz2", ".zip", ".tar.gz", ".tgz", ".tar", ".onnx")):
            return "archive", s
        if "huggingface.co" in low or "hf-mirror.com" in low or "hf-mirror.net" in low:
            if parts and parts[0] == "models":
                parts = parts[1:]
            if len(parts) >= 2:
                sub = ""
                # 支持 …/repo/tree/main/onnx_exports/zh 这类子目录链接
                if len(parts) >= 5 and parts[2] in ("tree", "blob") and parts[3] == "main":
                    sub = "/".join(parts[4:])
                ref = f"{parts[0]}/{parts[1]}" + (f"#{sub}" if sub else "")
                return "hf", ref
            raise ValueError("链接里没有解析到 作者/仓库名")
        if "github.com" in low:
            # 发布页/单文件链接（…/releases/download/…、…/blob/…、…/raw/…）是直链，不能当仓库整包下
            if any(k in low for k in ("/releases/", "/blob/", "/raw/", "/archive/")) or parts[:1] == ["raw"]:
                return "archive", s
            if len(parts) >= 2 and parts[0] not in ("orgs", "topics", "search", "features", "marketplace", "sponsors"):
                return "github", f"{parts[0]}/{parts[1]}"
            raise ValueError("链接里没有解析到 GitHub 仓库名")
        if low.split("?")[0].endswith(".onnx"):
            return "archive", s
        return "archive", s
    # 作者/仓库#子目录 或 作者/仓库/子目录（用于单仓库多语种子目录的 ONNX 导出，如 MiaoMint/MeloTTS-ONNX）
    if "#" in s and not s.startswith("http"):
        repo, sub = split_hf_ref(s)
        if re.fullmatch(r"[\w.\-]+/[\w.\-]+", repo) and sub:
            return "hf", f"{repo}#{sub}"
    if re.fullmatch(r"[\w.\-]+/[\w.\-]+(?:/[\w.\-]+)*", s):
        parts = s.split("/")
        if len(parts) >= 3:
            return "hf", f"{parts[0]}/{parts[1]}#{'/'.join(parts[2:])}"
        return "hf", s
    raise ValueError("无法识别的地址，支持：作者/仓库名、仓库#子目录、HF 链接、GitHub 链接、模型压缩包直链")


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


def list_hf_files(repo: str, endpoint: str, subdir: str = "", on_retry=None):
    """列出仓库文件；subdir 非空时只取该子目录下的文件，返回的文件名已去掉子目录前缀。"""
    repo, sub = split_hf_ref(repo)
    if subdir:
        sub = subdir.strip("/")
    api = HfApi(endpoint=endpoint)
    info = None
    last_err = None
    for attempt in range(4):
        try:
            info = api.model_info(repo, files_metadata=True)
            break
        except Exception as e:
            last_err = e
            msg = str(e)
            # 镜像 API 限流（429）时等一会重试，比直接报错让整个下载失败友好
            if "429" in msg or "Too Many Requests" in msg or "rate limit" in msg.lower():
                wait = 6 + attempt * 6
                m = re.search(r"Retry after (\d+)", msg)
                if m:
                    wait = min(30, max(3, int(m.group(1)) + 1))
                if on_retry:
                    on_retry(wait, f"镜像接口限流，{wait} 秒后重试（第 {attempt + 1}/4 次）")
                time.sleep(wait)
                continue
            if attempt < 2 and any(k in msg.lower() for k in ("timeout", "timed out", "connect", "getaddrinfo", "temporar")):
                time.sleep(2)
                continue
            break
    if info is None:
        raise last_err or RuntimeError("读取仓库文件清单失败")
    prefix = (sub.strip("/") + "/") if sub else ""
    files = []
    for s in info.siblings:
        name = s.rfilename
        if prefix:
            if not name.startswith(prefix):
                continue
            name = name[len(prefix):]
        if not name or name.lower().endswith(TORCH_PATTERNS) or name.startswith(".git/"):
            continue
        # sherpa-onnx 2.x 已移除 espeak-ng：espeak-ng-data/ 有 350+ 个碎文件、约 18 MB，下了也用不到
        # （英文 Piper/Matcha 靠软件内置的 CMU 词典释放成 lexicon.txt，中文走模型自带 lexicon+tokens）。
        # 跳过它能把英文 Piper 的下载请求从 360 多次降到 7 次，国内镜像下载快很多。
        if name.startswith("espeak-ng-data/") or name.startswith("test_wavs/"):
            continue
        files.append((name, int(s.size or 0)))
    return files


def download_hf(repo: str, dest: str, endpoint: str, on_progress=None, cancel=None):
    repo, sub = split_hf_ref(repo)
    files = list_hf_files(repo, endpoint, sub)
    if not any(f.lower().endswith(".onnx") for f, _ in files):
        raise ValueError("该仓库里没有 .onnx 权重，可能是代码仓库，无法直接试听")
    total = sum(sz for _, sz in files) or 1
    done_base = 0
    os.makedirs(dest, exist_ok=True)
    url_prefix = f"{endpoint.rstrip('/')}/{repo}/resolve/main/" + ((sub + "/") if sub else "")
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

        url = url_prefix + name.replace("#", "%23")
        last_err = None
        for attempt in (1, 2):
            try:
                http_stream(url, target, cb, cancel)
                got = os.path.getsize(target) if os.path.exists(target) else -1
                if size and got != size:
                    raise RuntimeError(f"大小不对（{got}/{size}），可能没下全")
                last_err = None
                break
            except RuntimeError:
                raise
            except Exception as e:
                last_err = e
                try:
                    if os.path.exists(target):
                        os.remove(target)   # 只删本次下载的、校验失败的文件
                except Exception:
                    pass
        if last_err is not None:
            raise last_err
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


SOURCES_PATH = os.path.join(config.app_root(), "data", "model_sources.json")


def _load_sources() -> dict:
    try:
        with open(SOURCES_PATH, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def remember_source(name: str, src: str):
    """记下这个目录是从哪个仓库下的，修复模型文件时才能找回原仓库。"""
    try:
        data = _load_sources()
        data[name] = src
        os.makedirs(os.path.dirname(SOURCES_PATH), exist_ok=True)
        with open(SOURCES_PATH, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=1)
    except Exception:
        pass


def guess_repo(name: str, source: str = "") -> list:
    """按目录名猜原仓库：记下的下载源优先，其次推荐清单里同名仓库，最后 csukuangfj/<目录名>。"""
    out = []

    def add(x):
        x = (x or "").strip()
        if x and x not in out:
            out.append(x)

    s = (source or "").strip()
    if s:
        if "huggingface.co/" in s or "hf-mirror" in s:
            try:
                kind, data = parse_source(s)
                if kind == "hf":
                    add(data)
            except Exception:
                pass
        elif "/" in s and not s.startswith("http") and not s.lower().endswith((".zip", ".tar.bz2")):
            add(s)
    add(_load_sources().get(name, ""))
    try:
        from .presets import PRESETS
        for _title, repo, *_ in PRESETS:
            if repo.split("/")[-1] == name:
                add(repo)
    except Exception:
        pass
    add(f"csukuangfj2/{name}")
    add(f"csukuangfj/{name}")
    add(name)
    return out


def repair_model(root: str, on_progress=None, cancel=None, source: str = "") -> dict:
    """校验并补齐模型目录：缺失或大小不对的文件按原仓库重新下载。"""
    from .mirrors import HF_FALLBACK

    name = os.path.basename(os.path.abspath(root))
    endpoint = config.load_settings().get("endpoint", "https://hf-mirror.com")
    repo_used, sub_used, files, last_err = "", "", None, None
    for repo_ref in guess_repo(name, source):
        r, sub = split_hf_ref(repo_ref)
        for ep in [endpoint] + [m for m in HF_FALLBACK if m != endpoint]:
            try:
                files = list_hf_files(r, ep, sub)
                if files and any(f.lower().endswith(".onnx") for f, _ in files):
                    repo_used, sub_used, endpoint = r, sub, ep
                    break
                files = None
            except Exception as e:
                last_err = e
        if files:
            break
    if not files:
        return {"ok": False, "repo": "", "fixed": [], "missing": [], "error":
                f"找不到对应的公开仓库（试过：{'、'.join(guess_repo(name, source))}）"
                + (f"；最后一个错误：{last_err}" if last_err else "")}

    fixed, missing = [], []
    total = sum(sz for _, sz in files) or 1
    done = 0
    for fname, size in files:
        if fname.startswith(".git/") or fname.lower().endswith((".md", ".gitattributes")):
            done += size
            continue
        target = os.path.join(root, *fname.split("/"))
        local = os.path.getsize(target) if os.path.exists(target) else -1
        if local == size and (size == 0 or local > 0):
            done += size
            if on_progress:
                on_progress(done, total)
            continue
        if on_progress:
            on_progress(done, total)
        url = (f"{endpoint.rstrip('/')}/{repo_used}/resolve/main/"
               + ((sub_used + "/") if sub_used else "") + fname.replace("#", "%23"))

        def cb(d, t, _d=done, _t=total):
            if on_progress:
                on_progress(min(_d + d, _t), _t)

        try:
            os.makedirs(os.path.dirname(target), exist_ok=True)
            if os.path.exists(target):
                os.remove(target)   # 只删自己判定为坏的同名文件
            http_stream(url, target, cb, cancel)
            if size and os.path.getsize(target) != size:
                missing.append(fname)
            else:
                fixed.append(fname)
        except Exception:
            missing.append(fname)
        done += size
    return {"ok": not missing, "repo": repo_used, "fixed": fixed, "missing": missing,
            "error": "" if not missing else f"{len(missing)} 个文件仍没下全"}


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


def ensure_vocoder(on_progress=None, sr: int = 22050) -> str:
    """Matcha 系需要独立声码器，下载一次后复用。sr<=16000 用 16 kHz 声码器，其余用 22.05 kHz 通用声码器。"""
    if sr and int(sr) <= 16000:
        path = os.path.join(config.shared_dir(), VOCOS16_LOCAL)
        if os.path.exists(path) and os.path.getsize(path) > 20 * 1024 * 1024 and _has_vocoder_meta(path):
            return path
        last_err = None
        for kind, repo, fname in VOCOS16_SOURCES:
            try:
                p = hf_hub_download(repo, fname,
                                    endpoint=config.load_settings().get("endpoint", "https://hf-mirror.com"),
                                    local_dir=config.shared_dir())
                if _has_vocoder_meta(p):
                    src_p = p
                    dst_p = path
                    if os.path.abspath(src_p) != os.path.abspath(dst_p):
                        shutil.copyfile(src_p, dst_p)
                    return dst_p
            except Exception as e:
                last_err = e
        for url in VOCOS16_URLS:
            for cand in github_candidates(url):
                try:
                    if on_progress is None:
                        http_stream(cand, path)
                    else:
                        http_stream(cand, path, on_progress)
                    if _has_vocoder_meta(path):
                        return path
                except Exception as e:
                    last_err = e
        raise RuntimeError(f"16 kHz 声码器下载失败（{last_err}）")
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


def ensure_zipvoice_assets(root: str, on_progress=None, cancel=None) -> str:
    """ZipVoice 克隆模型需要 vocos_24khz.onnx + lexicon-en-us.txt；缺的从共享目录或 GitHub 补齐。

    返回错误信息（空字符串 = 已齐备）。下载到 models/_shared 缓存后复制进模型目录，
    这样 detect/词表读取都只看模型目录，和原有模型互不影响。
    """
    root = os.path.abspath(root)
    os.makedirs(root, exist_ok=True)
    shared = config.shared_dir()
    os.makedirs(shared, exist_ok=True)
    for fname, (url, min_size) in ZIPVOICE_SHARED.items():
        dst = os.path.join(root, fname)
        if os.path.exists(dst) and os.path.getsize(dst) >= min_size:
            continue
        src = os.path.join(shared, fname)
        if not (os.path.exists(src) and os.path.getsize(src) >= min_size):
            last_err = None
            for attempt in range(2):
                try:
                    if os.path.exists(src):
                        os.remove(src)
                    if on_progress is None:
                        http_stream(url, src, None, cancel, timeout=(15, 60), threads=4)
                    else:
                        http_stream(url, src, on_progress, cancel, timeout=(15, 60), threads=4)
                    last_err = None
                    break
                except RuntimeError as e:
                    if cancel is not None and cancel.is_set():
                        return "已取消"
                    last_err = e
                except Exception as e:
                    last_err = e
            if not (os.path.exists(src) and os.path.getsize(src) >= min_size):
                try:
                    if os.path.exists(src):
                        os.remove(src)
                except Exception:
                    pass
                return (f"ZipVoice 所需共享文件 {fname} 下载失败（{last_err}）。\n"
                        f"可在「镜像与加速」页测速换源后点「修复模型文件」重试。")
        try:
            if os.path.exists(dst):
                os.remove(dst)
            shutil.copyfile(src, dst)
        except Exception as e:
            return f"复制共享文件 {fname} 到模型目录失败：{e}"
    return ""


def fetch_archive_as(url: str, dir_name: str, on_progress=None, cancel=None) -> str:
    """下载单个压缩包（GitHub release 直链）并解压到 models/<dir_name>，用于克隆目录一键下载。"""
    dest = os.path.join(config.models_dir(), dir_name)
    fn = os.path.basename(urlparse(url).path) or "model.tar.bz2"
    tmpdir = os.path.join(config.shared_dir(), "_archives")
    os.makedirs(tmpdir, exist_ok=True)
    tmp = os.path.join(tmpdir, fn)
    if not (os.path.exists(tmp) and os.path.getsize(tmp) > 1024 * 1024):
        http_stream(url, tmp, on_progress, cancel, timeout=(15, 60), threads=4)
    extract_archive(tmp, dest)
    spec = detect.detect(dest)
    if not spec.get("variants"):
        # 压缩包外面多套了一层目录时兜底：找里面第一个带 onnx 的子目录
        for sub in os.listdir(dest):
            p = os.path.join(dest, sub)
            if os.path.isdir(p) and detect.detect(p).get("variants"):
                dest = p
                break
    return dest


def fetch(src: str, endpoint: str, on_progress=None, cancel=None) -> tuple:
    """统一入口，返回 (模型目录, 识别结果)。HF 下载失败会自动换镜像重试。"""
    kind, data = parse_source(src)
    name = source_name(src)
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
    if name:
        remember_source(name, src)
    return dest, spec
