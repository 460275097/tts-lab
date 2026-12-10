"""国内下载加速：镜像清单 + 连通性/速度实测。

数据来源：各镜像站官方文档，以及 2026 年 11 月国内网络实测文章（见 NOTE）。
镜像会失效，软件里点「测速」现测再决定用哪个，比记死一个地址靠谱。
"""
import time

import requests

HEADERS = {"User-Agent": "TTS-Listening-Lab/1.3"}
TIMEOUT = (6, 12)

# kind: hf = HuggingFace 端点（能直接替换 hf-mirror）；gh = GitHub 前缀代理；web = 网页工具，只能手动下载
MIRRORS = [
    {
        "name": "hf-mirror.com", "kind": "hf", "endpoint": "https://hf-mirror.com",
        "home": "https://hf-mirror.com",
        "note": "老牌公益镜像，本软件默认。命令行只需设 HF_ENDPOINT。注意：resolve 大文件有时会 302 回境外存储，速度看运气。",
        "probe": "/csukuangfj/vits-piper-zh_CN-huayan-x_low/resolve/main/zh_CN-huayan-x_low.onnx",
    },
    {
        "name": "hf-mirror.net", "kind": "hf", "endpoint": "https://hf-mirror.net",
        "home": "https://hf-mirror.net",
        "note": "同类镜像的另一域名，宣称大文件直接 200/206 流式透传、不做 302 甩回境外，配合多线程 Range 分片速度更稳。",
        "probe": "/csukuangfj/vits-piper-zh_CN-huayan-x_low/resolve/main/zh_CN-huayan-x_low.onnx",
    },
    {
        "name": "huggingface.co（官方）", "kind": "hf", "endpoint": "https://huggingface.co",
        "home": "https://huggingface.co",
        "note": "官方源，国内多数网络直连超时。只有在挂了代理、或镜像都没有的冷门仓库时才选它。",
        "probe": "/csukuangfj/vits-piper-zh_CN-huayan-x_low/resolve/main/zh_CN-huayan-x_low.onnx",
    },
    {
        "name": "ModelScope 魔搭", "kind": "web", "endpoint": "",
        "home": "https://modelscope.cn/models",
        "note": "阿里官方模型社区，国内直连快。但它是自己的仓库体系，只有作者同步过去的模型才有；本软件不能直接拉，需网页下载后把 onnx 文件夹丢进 models\\。",
        "probe": "",
    },
    {
        "name": "GitCode", "kind": "web", "endpoint": "",
        "home": "https://gitcode.com",
        "note": "CSDN 的 GitHub 镜像站，部分 TTS 仓库有同步副本，网页上可直接下载 zip；同样需要手动放进 models\\。",
        "probe": "",
    },
    {
        "name": "gh-proxy.com", "kind": "gh", "endpoint": "https://gh-proxy.com/",
        "home": "https://gh-proxy.com",
        "note": "GitHub 前缀代理，用法：https://gh-proxy.com/https://github.com/... 。支持 release 附件与断点续传，2026-11 实测可用。",
        "probe": "https://raw.githubusercontent.com/k2-fsa/sherpa-onnx/master/README.md",
    },
    {
        "name": "ghfast.top", "kind": "gh", "endpoint": "https://ghfast.top/",
        "home": "https://ghfast.top",
        "note": "前缀代理，2026-11 实测 raw / release / clone 三种方式都通，大文件偶有限速。",
        "probe": "https://raw.githubusercontent.com/k2-fsa/sherpa-onnx/master/README.md",
    },
    {
        "name": "ghproxy.net", "kind": "gh", "endpoint": "https://ghproxy.net/",
        "home": "https://ghproxy.net",
        "note": "前缀代理，实测可用但稳定性一般，作为备选。",
        "probe": "https://raw.githubusercontent.com/k2-fsa/sherpa-onnx/master/README.md",
    },
    {
        "name": "hub.gitmirror.com", "kind": "gh", "endpoint": "https://hub.gitmirror.com/",
        "home": "https://hub.gitmirror.com",
        "note": "老牌前缀代理 GitMirror，仓库归档包下载较稳，release 附件时好时坏。",
        "probe": "https://raw.githubusercontent.com/k2-fsa/sherpa-onnx/master/README.md",
    },
    {
        "name": "gh.llkk.cc", "kind": "gh", "endpoint": "https://gh.llkk.cc/",
        "home": "https://gh.llkk.cc",
        "note": "小众前缀代理，可用性波动大，测速通过再选。",
        "probe": "https://raw.githubusercontent.com/k2-fsa/sherpa-onnx/master/README.md",
    },
    {
        "name": "gitproxy.dev", "kind": "web", "endpoint": "",
        "home": "https://gitproxy.dev",
        "note": "网页转换工具（不是前缀代理），粘贴 GitHub 链接生成加速地址或 wget/curl 命令，适合手动下一次大文件。",
        "probe": "",
    },
    {
        "name": "已失效：ghproxy.com", "kind": "gh", "endpoint": "",
        "home": "",
        "note": "原最大镜像站与 mirror.ghproxy.com 均已关停，见到这两个地址直接跳过，别浪费时间。",
        "probe": "",
    },
]

# 推荐的 HF 端点顺序：本软件下载时会自动按这个顺序回退
HF_FALLBACK = ["https://hf-mirror.com", "https://hf-mirror.net", "https://huggingface.co"]


def hf_test_url(endpoint: str, probe: str) -> str:
    return endpoint.rstrip("/") + probe


def gh_test_url(prefix: str, raw: str) -> str:
    return prefix + raw


def speed_test(item: dict, size_kb: int = 256) -> dict:
    """拉一小段（Range 256KB）测延迟与速度。返回 {ok, kbps, ms, err}。"""
    if item["kind"] == "hf" and item.get("probe"):
        url = hf_test_url(item["endpoint"], item["probe"])
    elif item["kind"] == "gh" and item.get("probe"):
        url = gh_test_url(item["endpoint"], item["probe"])
    else:
        return {"ok": None, "kbps": 0, "ms": 0, "err": "网页工具，无需测速"}

    headers = dict(HEADERS)
    headers["Range"] = f"bytes=0-{size_kb * 1024 - 1}"
    t0 = time.time()
    try:
        with requests.get(url, headers=headers, stream=True, timeout=TIMEOUT, allow_redirects=True) as r:
            if r.status_code not in (200, 206):
                return {"ok": False, "kbps": 0, "ms": int((time.time() - t0) * 1000),
                        "err": f"HTTP {r.status_code}"}
            got = 0
            for chunk in r.iter_content(chunk_size=64 * 1024):
                if not chunk:
                    continue
                got += len(chunk)
                if got >= size_kb * 1024:
                    break
        dt = max(time.time() - t0, 1e-3)
        return {"ok": True, "kbps": got / 1024 / dt, "ms": int(dt * 1000), "err": ""}
    except Exception as e:
        return {"ok": False, "kbps": 0, "ms": int((time.time() - t0) * 1000), "err": str(e)[:60]}


def hf_links(repo: str, files=None) -> list:
    """生成可直接复制的模型链接（多镜像 + 网页）。"""
    out = []
    for ep in HF_FALLBACK:
        out.append((f"{ep}", f"{ep.rstrip('/')}/{repo}"))
    out.append(("网页（可直接看文件列表）", f"https://hf-mirror.com/{repo}/tree/main"))
    out.append(("ModelScope 搜索", f"https://modelscope.cn/models?name={repo.split('/')[-1]}"))
    return out


NOTE = ("镜像数据来自各站官方文档与 2026-11 国内网络实测（hf-mirror.net FAQ、gh-proxy 文档、"
        "GitHub 加速镜像实测帖）。公益镜像随时可能失效，点「测速」现测再选。")
