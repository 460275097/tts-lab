"""情绪 / 台词（A 档）：逐句文本情绪分析 + 可编辑情绪脚本 + 模型适配层 + 近似合成。

设计目标（与现有 7 个页签完全隔离，不改动它们的行为）：
  1. analyze(text) 把一段文字按句末标点 / 长句逗号拆成朗读小段，逐句产出：
       {"text": "...", "emotion": "excited", "intensity": 0.7, "emphasis": ["终于"], "rate": 1.05, "pitch": 1.0}
     emotion 取 EMOTIONS 的 9 种之一：neutral / happy / excited / sad / angry / surprised / gentle / nervous / contemplative
  2. synthesize_script() 是「近似适配层」：sherpa-onnx 的 VITS / Matcha / Kokoro / Kitten(0.8) / Supertonic / Pocket / ZipVoice
     都没有情绪输入参数，所以这里把脚本转成可听出来的近似效果：
       - rate   → 合成语速（0.5~2.0）
       - pitch  → 2^(半音/12) 重采样移调，同时反向补偿语速，尽量保持时长不变（会连带改变共振峰，属近似）
       - 重读词 → 单独切出来慢读 0.8x + 升高 1 个半音 + 响度 +2.5 dB，再拼回整句（能明显听出重音）
       - 情绪响度 / 句间停顿 → 按情绪表做增益与静音间隔
     界面必须明确标注「近似效果，不是原生情绪」。
  3. NATIVE_BACKENDS 是「原生支持情绪」的模型适配层：把同一份脚本转成各模型原生的参数或标记
     （KittenTTS 2 的 [joyful] / <laugh> / (((重点词))) 已对照 GitHub 文档核实；IndexTTS2/2.5 的
     emo_vector / emo_alpha / emo_text / use_emo_text / duration_factor 已对照 README 核实）。
     这些模型不在当前 sherpa-onnx 底座内，A 档只生成可复制的标记 / 参数预览，供后续独立引擎包（B 档）直接复用。

环境变量（只作为默认值，实际控制放在界面）：
    TTS_EMOTION=0/1              是否默认启用情绪脚本（默认 1）
    TTS_EMOTION_STRENGTH=0.0~1.0 情绪总强度（默认 0.8）
"""
import json
import os
import re

import numpy as np

from . import config

# ---------------- 情绪表 ----------------
# rate: 语速倍率；pitch: 半音（+ 更高）；gain: 线性响度；pause: 句间停顿倍率
# kitten: KittenTTS 2 文档核实的 10 个情绪标签之一（https://github.com/KittenML/KittenTTS/blob/main/docs/voices-and-expression.md）
# idx_vec: IndexTTS2/2.5 的 8 维情绪向量顺序 [happy, angry, sad, afraid, disgusted, melancholic, surprised, calm]
EMOTIONS = {
    "neutral": {
        "label": "平静", "color": "#374151", "rate": 1.00, "pitch": 0.0, "gain": 1.00, "pause": 1.00,
        "kitten": "[mundane]", "idx_vec": [0, 0, 0, 0, 0, 0, 0, 1.0],
        "instruct": "用平静、自然的语气朗读", "instruct_en": "Read in a calm, natural tone",
    },
    "happy": {
        "label": "开心", "color": "#b45309", "rate": 1.04, "pitch": 1.5, "gain": 1.08, "pause": 0.92,
        "kitten": "[joyful]", "idx_vec": [0.9, 0, 0, 0, 0, 0, 0, 0.1],
        "instruct": "用开心、轻快、带笑意的语气朗读", "instruct_en": "Read in a happy, upbeat, smiling tone",
    },
    "excited": {
        "label": "兴奋", "color": "#dc2626", "rate": 1.10, "pitch": 2.5, "gain": 1.14, "pause": 0.75,
        "kitten": "[excited]", "idx_vec": [0.8, 0, 0, 0, 0, 0, 0.3, 0],
        "instruct": "用兴奋、激动、充满能量的语气朗读", "instruct_en": "Read in an excited, energetic, thrilled tone",
    },
    "sad": {
        "label": "悲伤", "color": "#1d4ed8", "rate": 0.90, "pitch": -2.0, "gain": 0.86, "pause": 1.35,
        "kitten": "[sad]", "idx_vec": [0, 0, 0.9, 0, 0, 0.2, 0, 0],
        "instruct": "用悲伤、低沉、缓慢的语气朗读", "instruct_en": "Read in a sad, low, slow tone",
    },
    "angry": {
        "label": "生气", "color": "#991b1b", "rate": 1.06, "pitch": 1.0, "gain": 1.16, "pause": 0.85,
        "kitten": "[angry]", "idx_vec": [0, 0.9, 0, 0, 0.2, 0, 0, 0],
        "instruct": "用生气、强硬、提高音量的语气朗读", "instruct_en": "Read in an angry, forceful, louder tone",
    },
    "surprised": {
        "label": "惊讶", "color": "#7c3aed", "rate": 1.02, "pitch": 3.0, "gain": 1.06, "pause": 0.90,
        "kitten": "[surprised]", "idx_vec": [0.2, 0, 0, 0, 0, 0, 0.9, 0],
        "instruct": "用惊讶、语气上扬的语气朗读", "instruct_en": "Read in a surprised, rising tone",
    },
    "gentle": {
        "label": "温柔", "color": "#0f766e", "rate": 0.93, "pitch": -1.0, "gain": 0.88, "pause": 1.20,
        "kitten": "[tender]", "idx_vec": [0.1, 0, 0.1, 0, 0, 0, 0, 0.6],
        "instruct": "用温柔、轻柔、安慰的语气朗读", "instruct_en": "Read in a gentle, soft, comforting tone",
    },
    "nervous": {
        "label": "紧张", "color": "#a16207", "rate": 1.08, "pitch": 1.5, "gain": 0.96, "pause": 0.70,
        "kitten": "[nervous]", "idx_vec": [0, 0, 0, 0.8, 0, 0, 0.1, 0],
        "instruct": "用紧张、不安、略快的语气朗读", "instruct_en": "Read in a nervous, uneasy, slightly fast tone",
    },
    "contemplative": {
        "label": "沉思", "color": "#4b5563", "rate": 0.94, "pitch": -0.5, "gain": 0.94, "pause": 1.25,
        "kitten": "[contemplative]", "idx_vec": [0, 0, 0.2, 0, 0, 0.6, 0, 0.4],
        "instruct": "用沉思、缓慢、若有所思的语气朗读", "instruct_en": "Read in a contemplative, slow, thoughtful tone",
    },
}
EMOTION_KEYS = list(EMOTIONS.keys())
EMOTION_LABEL = {k: v["label"] for k, v in EMOTIONS.items()}
LABEL_TO_KEY = {v["label"]: k for k, v in EMOTIONS.items()}
EMO_DISPLAY = [f"{v['label']}（{k}）" for k, v in EMOTIONS.items()]

# ---------------- 规则情绪词典（中英） ----------------
_WORDS = {
    "happy": ["开心", "高兴", "快乐", "幸福", "喜欢", "爱你", "太好了", "真好", "真棒", "太棒", "谢谢", "感谢", "欢迎",
              "恭喜", "祝贺", "哈哈", "嘻嘻", "笑死", "好耶", "棒极了", "愉快", "美好", "满足", "生日快乐", "终于",
              "happy", "great", "wonderful", "love", "lovely", "thank", "thanks", "welcome", "congrat", "awesome",
              "amazing", "yay", "glad", "joy", "enjoy", "delight", "nice", "smile", "haha"],
    "excited": ["激动", "兴奋", "热血", "冲啊", "加油", "爆发", "燃", "哇塞", "天哪", "赢", "胜利", "成功", "太厉害",
                "迫不及待", "等不及", "太爽", "太酷", "干得漂亮", "开始了", "出发",
                "excited", "thrilled", "can't wait", "cant wait", "finally", "win", "won", "victory", "incredible",
                "unbelievable", "let's go", "lets go", "awesome", "wow", "hooray", "yeah", "amazing"],
    "sad": ["难过", "伤心", "悲伤", "哭", "眼泪", "失去", "离开", "分别", "离别", "遗憾", "可惜", "孤独", "寂寞",
            "对不起", "抱歉", "心痛", "心碎", "走了", "不在了", "想念", "怀念", "唉", "叹气", "好累", "委屈",
            "sad", "sorry", "cry", "tears", "miss", "goodbye", "farewell", "lonely", "alone", "lost", "heartbroken",
            "unfortunately", "sigh", "regret", "pain"],
    "angry": ["生气", "愤怒", "可恶", "混蛋", "滚", "闭嘴", "凭什么", "太过分", "气死", "恼火", "讨厌", "恨",
              "不行", "住手", "不许", "放肆", "岂有此理", "荒唐", "胡闹", "警告",
              "angry", "furious", "hate", "stop it", "shut up", "damn", "ridiculous", "unacceptable", "how dare",
              "outrageous", "no way", "never"],
    "surprised": ["竟然", "居然", "没想到", "想不到", "天啊", "天哪", "不会吧", "真的吗", "怎么可能", "哇", "咦",
                  "哎呀", "吓我一跳", "真的假的", "难以置信", "神奇", "奇怪", "怎么回事",
                  "surprised", "really", "unbelievable", "no way", "what", "whoa", "oh my", "can't believe",
                  "cant believe", "seriously", "incredible"],
    "gentle": ["晚安", "亲爱的", "宝贝", "乖", "别怕", "不要怕", "慢慢", "轻轻", "温柔", "辛苦了", "照顾好自己",
               "休息", "睡吧", "抱抱", "没事的", "放心", "我在这里", "陪着你", "妈妈", "孩子",
               "good night", "dear", "darling", "sweetie", "honey", "take care", "don't worry", "dont worry",
               "it's okay", "its okay", "rest", "softly", "gently", "calm", "breathe", "sleep"],
    "nervous": ["紧张", "害怕", "担心", "怎么办", "糟了", "完了", "快点", "来不及", "小心", "不要过来", "来不及了",
                "发抖", "心跳", "慌", "急死", "糟糕", "别过来", "嘘",
                "nervous", "afraid", "scared", "worried", "hurry", "hurry up", "careful", "oh no", "what if",
                "panic", "shaking", "anxious", "help me", "run"],
    "contemplative": ["也许", "或许", "大概", "似乎", "仿佛", "好像", "回忆", "记得", "从前", "曾经", "那时候",
                      "多年以后", "想想", "思考", "人生", "命运", "时间", "岁月", "沉默", "静静地",
                      "perhaps", "maybe", "remember", "once", "long ago", "think", "suppose", "seems", "likely",
                      "time", "memory", "quietly", "silence"],
}

_DEGREE = ["太", "非常", "特别", "十分", "极其", "格外", "相当", "好", "真", "超", "无比", "极了", "死了",
           "very", "so", "really", "extremely", "totally", "absolutely", "super", "incredibly"]

_EMPH_CANDIDATES = ["终于", "一定", "真的", "绝对", "千万", "必须", "竟然", "居然", "就是", "才是", "永远", "从来",
                    "绝不", "立刻", "马上", "唯一", "再也", "根本", "千万", "别忘了", "千万要",
                    "never", "always", "must", "really", "finally", "only", "absolutely", "forever", "just"]

# 强情绪词额外加权：带「！」也不该把危险 / 愤怒 / 悲伤误判成开心兴奋
_STRONG = {
    "nervous": ["快躲", "躲起来", "别过来", "快跑", "救命", "糟了", "害怕", "好怕", "scared", "help me", "run"],
    "angry": ["滚", "闭嘴", "混蛋", "住手", "气死", "岂有此理", "furious", "shut up"],
    "sad": ["哭", "眼泪", "去世", "不在了", "失去", "心碎", "heartbroken"],
    "excited": ["激动", "兴奋", "胜利", "victory", "thrilled"],
    "surprised": ["竟然", "居然", "没想到", "不会吧", "怎么可能", "unbelievable", "no way"],
}

_STRONG_PUNCT = "！？!?…"

_SENT_END = "。！？!?…\n"
_SOFT_COMMA = "，,；;"
_CLOSERS = "”’」』）)】》\"'"


def _split_sentences(text: str) -> list:
    """按句末标点 / 换行拆句，标点与紧随的引号留在句尾。"""
    text = (text or "").replace("\r\n", "\n").replace("\r", "\n").strip()
    if not text:
        return []
    out, buf = [], ""
    i, n = 0, len(text)
    while i < n:
        ch = text[i]
        buf += ch
        if ch in _SENT_END or (ch == "." and (i + 1 >= n or text[i + 1] in " \t\n")):
            # 连着的标点（！！！、……、?!）一起留在句尾
            while i + 1 < n and text[i + 1] in _STRONG_PUNCT + ".":
                i += 1
                buf += text[i]
            while i + 1 < n and text[i + 1] in _CLOSERS:
                i += 1
                buf += text[i]
            out.append(buf.strip())
            buf = ""
        i += 1
    if buf.strip():
        out.append(buf.strip())
    return [s for s in out if s.strip(" \t\n，,；;")]


def _split_long(sent: str, soft_limit: int = 44) -> list:
    """长句（> soft_limit 字）再按逗号 / 分号拆成朗读小段。"""
    if len(sent) <= soft_limit:
        return [sent]
    parts, buf = [], ""
    for ch in sent:
        buf += ch
        if ch in _SOFT_COMMA and len(buf) >= 14:
            parts.append(buf.strip())
            buf = ""
    if buf.strip():
        parts.append(buf.strip())
    return [p for p in parts if p.strip(" \t\n，,；;")]


def _is_ascii_word(ch: str) -> bool:
    return bool(re.match(r"[A-Za-z']", ch or ""))


def _word_hit(low: str, w: str) -> bool:
    """英文词按词边界匹配（避免 'no way' 撞到别的词里），中文按子串。"""
    if not w:
        return False
    if re.search(r"[A-Za-z]", w):
        return re.search(r"(?<![a-z])" + re.escape(w) + r"(?![a-z])", low) is not None
    return w in low


def _emotion_scores(seg: str) -> dict:
    t = seg.strip()
    low = t.lower()
    scores = {k: 0.0 for k in _WORDS}
    for emo, words in _WORDS.items():
        for w in words:
            if _word_hit(low, w.lower()):
                scores[emo] += 1.0
    for emo, words in _STRONG.items():
        if any(_word_hit(low, w.lower()) for w in words):
            scores[emo] += 1.2
    # 标点线索
    ex = t.count("！") + t.count("!")
    qu = t.count("？") + t.count("?")
    dots = t.count("…") + len(re.findall(r"\.\.\.", t))
    if ex:
        scores["excited"] += min(1.4, 0.7 * ex)
        scores["happy"] += 0.3
        scores["angry"] += 0.25
    if qu:
        scores["surprised"] += min(1.0, 0.6 * qu)
        scores["nervous"] += 0.25
    if dots:
        scores["contemplative"] += min(0.9, 0.45 * dots)
        scores["sad"] += 0.35
    # 连续重复标点（！！、？？）本身就是强情绪
    if re.search(r"[！!]{2,}", t):
        scores["excited"] += 0.7
    if re.search(r"[？?]{2,}", t):
        scores["surprised"] += 0.5
    # 英文全大写词（≥2 个词才加，避免 "OK" 误判）
    caps = re.findall(r"\b[A-Z]{2,}\b", t)
    if len(caps) >= 2:
        scores["excited"] += 0.6
        scores["angry"] += 0.4
    return scores


def _pick_emotion(scores: dict) -> str:
    best, best_s = "neutral", 0.55
    # 同分时的优先级：更具体的情绪优先
    order = ["angry", "nervous", "sad", "surprised", "excited", "happy", "gentle", "contemplative"]
    for k in order:
        s = scores.get(k, 0.0)
        if s > best_s:
            best, best_s = k, s
    return best


def _intensity(seg: str, emotion: str, scores: dict) -> float:
    t = seg.strip()
    low = t.lower()
    val = 0.50 + min(0.30, 0.12 * max(0.0, scores.get(emotion, 1.0) - 1.0))
    ex = t.count("！") + t.count("!")
    qu = t.count("？") + t.count("?")
    val += min(0.18, 0.10 * (ex + qu))
    if re.search(r"[！!]{2,}|[？?]{2,}|…{2,}", t):
        val += 0.10
    if any(_word_hit(low, d.lower()) for d in _DEGREE):
        val += 0.10
    if re.search(r"\b[A-Z]{3,}\b", t):
        val += 0.08
    if emotion == "neutral":
        val = min(val, 0.55)
    return round(max(0.2, min(1.0, val)), 2)


def _emphasis(seg: str) -> list:
    t = seg.strip()
    out = []
    # 引号里的词
    for m in re.finditer(r"[“「『\"']([^”」』\"']{2,8})[”」』\"']", t):
        w = m.group(1).strip()
        if w and w not in out:
            out.append(w)
    for w in _EMPH_CANDIDATES:
        if len(out) >= 3:
            break
        if re.search(r"[A-Za-z]", w):
            if re.search(r"(?<![A-Za-z])" + re.escape(w) + r"(?![A-Za-z])", t) and w not in out:
                out.append(w)
        elif w in t and w not in out:
            out.append(w)
    return out[:3]


def _ending_pause(seg: str) -> float:
    s = seg.rstrip(" \t" + _CLOSERS)
    if not s:
        return 0.25
    if s.endswith("…") or s.endswith("..."):
        return 0.45
    ch = s[-1]
    return {"。": 0.34, ".": 0.34, "！": 0.24, "!": 0.24, "？": 0.30, "?": 0.30,
            "；": 0.28, ";": 0.28, "，": 0.18, ",": 0.18}.get(ch, 0.26)


def pause_for(seg: dict, strength: float = 1.0) -> float:
    """某一句朗读完后的停顿秒数（按句末标点 + 情绪停顿倍率，受总强度缩放）。"""
    emo = EMOTIONS.get(seg.get("emotion", "neutral"), EMOTIONS["neutral"])
    base = _ending_pause(seg.get("text", ""))
    mul = 1.0 + (float(emo.get("pause", 1.0)) - 1.0) * float(strength)
    return round(max(0.05, base * mul), 3)


def analyze_segment(seg: str) -> dict:
    scores = _emotion_scores(seg)
    emo = _pick_emotion(scores)
    e = EMOTIONS[emo]
    inten = _intensity(seg, emo, scores)
    # 语速 / 音高：情绪基准值按强度（0.2~1.0）缩放偏移量
    k = inten / 0.7
    rate = 1.0 + (float(e["rate"]) - 1.0) * k
    pitch = float(e["pitch"]) * k
    return {
        "text": seg.strip(),
        "emotion": emo,
        "intensity": inten,
        "emphasis": _emphasis(seg),
        "rate": round(max(0.65, min(1.45, rate)), 2),
        "pitch": round(max(-3.5, min(3.5, pitch)), 1),
    }


def analyze(text: str, soft_limit: int = 44) -> list:
    """把一段文字拆成朗读小段并逐句分析，返回结构化情绪脚本（list[dict]）。"""
    segs = []
    for sent in _split_sentences(text):
        for piece in _split_long(sent, soft_limit):
            segs.append(analyze_segment(piece))
    return segs


def normalize_segment(d: dict) -> dict:
    """校验 / 纠正一条脚本（界面编辑、导入 JSON、旧数据都过这里）。"""
    d = d if isinstance(d, dict) else {}
    text = str(d.get("text", "") or "").strip()
    emo = str(d.get("emotion", "neutral") or "neutral").strip()
    if emo in LABEL_TO_KEY:
        emo = LABEL_TO_KEY[emo]
    emo = emo.lower()
    if emo not in EMOTIONS:
        emo = "neutral"
    try:
        inten = float(d.get("intensity", 0.5))
    except Exception:
        inten = 0.5
    inten = round(max(0.0, min(1.0, inten)), 2)
    emph = d.get("emphasis", [])
    if isinstance(emph, str):
        emph = [x.strip() for x in re.split(r"[,，、;；]", emph) if x.strip()]
    if not isinstance(emph, list):
        emph = []
    emph = [str(x).strip() for x in emph if str(x).strip()][:6]
    try:
        rate = float(d.get("rate", 1.0))
    except Exception:
        rate = 1.0
    try:
        pitch = float(d.get("pitch", 0.0))
    except Exception:
        pitch = 0.0
    return {"text": text, "emotion": emo, "intensity": inten, "emphasis": emph,
            "rate": round(max(0.5, min(2.0, rate)), 2), "pitch": round(max(-6.0, min(6.0, pitch)), 1)}


def normalize_script(segs) -> list:
    out = []
    for s in segs or []:
        n = normalize_segment(s)
        if n["text"]:
            out.append(n)
    return out


def to_json(segs, indent: int = 1) -> str:
    return json.dumps(normalize_script(segs), ensure_ascii=False, indent=indent)


def from_json(raw: str) -> list:
    """解析用户粘贴 / 导入的脚本 JSON：支持数组，也支持 {"segments":[...]}，单条对象也行。"""
    raw = (raw or "").strip()
    if not raw:
        return []
    d = json.loads(raw)
    if isinstance(d, dict):
        if isinstance(d.get("segments"), list):
            d = d["segments"]
        else:
            d = [d]
    if not isinstance(d, list):
        raise ValueError("脚本 JSON 应该是数组（每条含 text / emotion / intensity / emphasis / rate / pitch）")
    return normalize_script(d)


# ---------------- 环境变量默认值 ----------------
def env_defaults() -> dict:
    """TTS_EMOTION / TTS_EMOTION_STRENGTH 只作为界面默认值，不强行覆盖用户操作。"""
    raw = os.environ.get("TTS_EMOTION", "1").strip().lower()
    enabled = raw not in ("0", "off", "false", "no", "disable", "disabled")
    try:
        strength = float(os.environ.get("TTS_EMOTION_STRENGTH", "0.8"))
    except Exception:
        strength = 0.8
    strength = max(0.0, min(1.0, strength))
    return {"enabled": enabled, "strength": strength}


# ---------------- 近似适配层：参数换算 + 音频后处理 ----------------
def effective_params(seg: dict, strength: float = 1.0) -> dict:
    """把脚本一条换算成实际合成参数：rate / semitones / gain / pause / intensity。"""
    seg = normalize_segment(seg)
    e = EMOTIONS[seg["emotion"]]
    st = float(strength)
    k = (float(seg["intensity"]) / 0.7) * st  # 强度 0.7、总强度 1.0 时 = 情绪表基准
    # rate / pitch 字段已经是「按情绪与强度算好的最终值」，也在界面里可直接改；
    # 总强度滑块只把相对中性的偏移量再缩一次（总强度 0 = 完全按中性朗读）。
    rate = 1.0 + (float(seg["rate"]) - 1.0) * st
    pitch = float(seg["pitch"]) * st
    gain = 1.0 + (float(e["gain"]) - 1.0) * k
    return {"rate": float(max(0.5, min(2.0, rate))), "semitones": float(max(-4.0, min(4.0, pitch))),
            "gain": float(max(0.6, min(1.4, gain))), "pause": pause_for(seg, strength),
            "intensity": float(seg["intensity"])}


def _resample(x, factor: float):
    """factor>1：变短、音高升高；线性插值足够做近似试听。"""
    x = np.asarray(x, dtype=np.float32).reshape(-1)
    if factor <= 0 or abs(factor - 1.0) < 1e-4 or len(x) < 4:
        return x
    n = max(2, int(round(len(x) / factor)))
    idx = np.linspace(0, len(x) - 1, num=n, dtype=np.float64)
    return np.interp(idx, np.arange(len(x)), x).astype(np.float32)


def _fade(x, sr: int, ms: float = 8.0):
    x = np.asarray(x, dtype=np.float32).reshape(-1)
    n = min(len(x) // 2, int(sr * ms / 1000.0))
    if n <= 1:
        return x
    ramp = np.linspace(0.0, 1.0, n, dtype=np.float32)
    x[:n] *= ramp
    x[-n:] *= ramp[::-1]
    return x


def _emphasis_runs(text: str, emphasis: list) -> list:
    """把句子按重读词切成 [(片段, 是否重读)]；找不到重读词就整句一段。"""
    text = text or ""
    spans = []
    for w in emphasis or []:
        if not w:
            continue
        flags = 0 if re.search(r"[A-Za-z]", w) else re.IGNORECASE
        pat = re.escape(w)
        if re.search(r"[A-Za-z]", w):
            pat = r"(?<![A-Za-z])" + pat + r"(?![A-Za-z])"
        for m in re.finditer(pat, text, flags):
            s, e = m.span()
            if any(not (e <= a or s >= b) for a, b, _ in spans):
                continue
            spans.append((s, e, w))
            break
    if not spans:
        return [(text, False)]
    spans.sort()
    runs, pos = [], 0
    for s, e, _w in spans:
        if s > pos:
            runs.append((text[pos:s], False))
        runs.append((text[s:e], True))
        pos = e
    if pos < len(text):
        runs.append((text[pos:], False))
    return runs


def _lang_of(text: str) -> str:
    cjk = len(re.findall(r"[\u4e00-\u9fff]", text or ""))
    en = len(re.findall(r"[A-Za-z]", text or ""))
    if cjk and en > cjk:
        return "mix"
    if cjk:
        return "zh"
    return "en" if en else "zh"


def synthesize_segment(tts, seg: dict, sid: int = 0, base_speed: float = 1.0, strength: float = 1.0,
                       on_progress=None, cancel=None, neutral: bool = False, lang: str = ""):
    """合成单句（含重读切分 / 移调 / 响度）；返回 (samples, sr)。

    当前 sherpa-onnx 模型没有情绪参数，这里是「近似效果」：
      rate → 语速；pitch → 重采样移调 + 语速反向补偿；重读词 → 单独慢读+升高+更响；gain → 响度。
    neutral=True 时忽略情绪脚本，按模型默认参数合成（给 A/B 对照用）。
    """
    from . import engine
    seg = normalize_segment(seg)
    p = effective_params(seg, 1.0 if neutral else strength)
    rate, semi, gain = (1.0, 0.0, 1.0) if neutral else (p["rate"], p["semitones"], p["gain"])
    pause = 0.25 if neutral else p["pause"]
    lang = lang or _lang_of(seg["text"])
    # 原生情绪引擎（B/C 档引擎包）：情绪、重音、响度都由模型自己按 emo_vector / emo_audio 生成，
    # 这里只把「本句情绪」交给适配器，不再叠加重采样移调 / 重读切分（否则会二次加工、听起来发飘）。
    native = bool(getattr(tts, "native_emotion", False))
    hook = getattr(tts, "set_segment", None)
    if hook is not None:
        try:
            hook(None if neutral else seg, 1.0 if neutral else strength, p, neutral)
        except Exception:
            pass
    if native:
        semi, gain = 0.0, 1.0
        runs = [(seg["text"], False)]
    else:
        runs = [(seg["text"], False)] if neutral else _emphasis_runs(seg["text"], seg["emphasis"])
    pieces, sr_out = [], 0
    n_runs = max(1, len(runs))
    for ri, (chunk, is_em) in enumerate(runs):
        if cancel is not None and cancel.is_set():
            return np.zeros(0, dtype=np.float32), sr_out or 24000
        chunk = chunk.strip()
        if not chunk or not re.search(r"[\w\u4e00-\u9fff]", chunk):
            continue
        r = rate * base_speed * (0.80 if is_em else 1.0)
        st = semi + (1.0 if is_em else 0.0)
        pf = float(2.0 ** (st / 12.0))
        # 移调靠重采样（变短 pf 倍），所以合成语速先除以 pf 把时长补回来
        spd = max(0.5, min(2.0, r / pf))

        def cb(prog, _ri=ri):
            if on_progress:
                on_progress((_ri + float(prog)) / n_runs)

        try:
            samples, sr = engine.synthesize(tts, chunk, sid, spd, cb, cancel, lang=lang)
        except Exception as e:
            if "取消" in str(e) or (cancel is not None and cancel.is_set()):
                raise
            # 单个重读片段失败就跳过，别让整句丢掉
            if is_em:
                continue
            raise
        if samples is None or len(samples) == 0:
            if is_em:
                continue
            raise RuntimeError("模型没有产生任何音频")
        sr_out = sr
        samples = np.asarray(samples, dtype=np.float32).reshape(-1)
        samples = _resample(samples, pf)
        samples = samples * float(gain) * (1.32 if is_em else 1.0)
        samples = _fade(samples, sr, 6.0)
        pieces.append(samples)
        if is_em or ri < len(runs) - 1:
            gap = np.zeros(int(sr * 0.035), dtype=np.float32)
            pieces.append(gap)
    if not pieces:
        return np.zeros(0, dtype=np.float32), sr_out or 24000
    out = np.concatenate(pieces)
    # 句尾停顿：由 synthesize_script 统一拼，单句试听时加上
    out = np.concatenate([out, np.zeros(int(sr_out * max(0.05, pause)), dtype=np.float32)])
    return out.astype(np.float32), int(sr_out)


def synthesize_script(tts, segments: list, sid: int = 0, base_speed: float = 1.0, strength: float = 1.0,
                      on_progress=None, cancel=None, neutral: bool = False, lang: str = ""):
    """按情绪脚本逐句合成并拼接（句间按标点 / 情绪加停顿）。

    返回 (samples, sr, info)：info 每条含 index / emotion / dur / params，便于界面显示与调试。
    """
    segs = normalize_script(segments)
    if not segs:
        raise RuntimeError("情绪脚本是空的：先点「① 分析文本 → 情绪脚本」")
    parts, infos, sr = [], [], 0
    n = len(segs)
    for i, seg in enumerate(segs):
        if cancel is not None and cancel.is_set():
            break

        def cb(prog, _i=i):
            if on_progress:
                on_progress((_i + float(prog)) / n)

        p = effective_params(seg, 1.0 if neutral else strength)
        s, sr = synthesize_segment(tts, seg, sid, base_speed, strength, cb, cancel, neutral=neutral, lang=lang)
        if len(s) == 0:
            continue
        parts.append(s)
        infos.append({"index": i, "text": seg["text"], "emotion": seg["emotion"],
                      "dur": round(len(s) / max(sr, 1), 2),
                      "rate": 1.0 if neutral else p["rate"],
                      "semitones": 0.0 if neutral else p["semitones"],
                      "pause": 0.25 if neutral else p["pause"]})
    if not parts:
        return np.zeros(0, dtype=np.float32), sr or 24000, infos
    out = np.concatenate(parts)
    out = out - float(np.mean(out))  # 去直流，避免拼接后偏置
    peak = float(np.max(np.abs(out))) if len(out) else 0.0
    if peak > 0.985:
        out = out * (0.985 / peak)
    return out.astype(np.float32), int(sr), infos


# ---------------- 原生支持情绪的模型适配层（对照试听 / 标记预览） ----------------
NATIVE_BACKENDS = [
    {
        "id": "kitten2", "name": "KittenTTS 2（kittenml 运行时 / CPU 可跑）", "repo": "https://github.com/KittenML/KittenTTS",
        "verified": "已对照仓库 docs/voices-and-expression.md（2026-12 核对）",
        "capability": "原生情绪标签 [joyful] 等 10 种 + 语气动作 <laugh><sigh> 等 10 种 + 重读 (((重点词)))；"
                      "中文用 voice=\"Chinese\" 并 normalize=False。注意：与试听台现有 sherpa-onnx 的 KittenTTS 0.8 ONNX 不是同一套运行方式，"
                      "需安装 kittenml 运行时（PyTorch / 单独引擎包），当前试听台未内置。",
        "params": "generate(text, voice=\"Chinese\"|..., preset=\"expressive\")",
    },
    {
        "id": "indextts2", "name": "IndexTTS2 / 2.5（PyTorch，GPU 推荐）", "repo": "https://github.com/index-tts/index-tts",
        "verified": "已对照仓库 README + indextts/infer_v2.py 源码（emo_vector / emo_alpha / emo_text / use_emo_text / emo_audio_prompt）",
        "capability": "原生情绪控制：情绪参考音频 emo_audio_prompt、8 维情绪向量 emo_vector、情绪描述 emo_text（use_emo_text=True）、"
                      "情绪权重 emo_alpha、语速 duration_factor（>1 变慢）；音色与情绪解耦。需独立 PyTorch 引擎包（B 档），当前未内置。",
        "params": "infer(spk_audio_prompt, text, emo_vector=[...], emo_alpha=..., duration_factor=...)",
        "pack": "indextts2", "status": "B 档引擎包：情绪页签「引擎包」面板可下载（约 3~7 GB）",
    },
    {
        "id": "f5tts", "name": "F5-TTS（情绪参考音 · 轻量克隆）", "repo": "https://github.com/SWivid/F5-TTS",
        "verified": "已对照仓库 src/f5_tts/api.py 与 infer/utils_infer.py（ref_file / ref_text / gen_text / speed / nfe_step）",
        "capability": "情绪和音色都来自参考音：12 段内置情绪参考音直接选，就是「同一把嗓子，不同情绪」；"
                      "支持语速 speed、nfe_step 质量档。需独立 PyTorch 引擎包（C 档）。",
        "params": "infer(ref_file, ref_text, gen_text, speed=1.0, nfe_step=24)",
        "pack": "f5tts", "status": "C 档引擎包：情绪页签「引擎包」面板可下载（约 1.7 GB）",
    },
    {
        "id": "cosyvoice", "name": "CosyVoice / CosyVoice3（instruct 指令控制）", "repo": "https://github.com/QwenAudio/CosyVoice",
        "verified": "仓库公开能力（instruct 自然语言指令），未在本机实测",
        "capability": "用自然语言指令控制情绪、语速、方言等（instruct 模式）；需独立引擎包，当前未内置。",
        "params": "inference_instruct(text, instruct_text, prompt_speech)",
    },
    {
        "id": "qwen3tts", "name": "Qwen3-TTS（自然语言指令）", "repo": "https://github.com/QwenLM/Qwen3-TTS",
        "verified": "用户提供的参考项目；本机未实测",
        "capability": "用自然语言指令控制音色、情绪与节奏，中英文支持；需独立后端，当前未内置。",
        "params": "generate(text, instruct=\"用兴奋的语气朗读\")",
    },
    {
        "id": "fish", "name": "fish-speech / OpenAudio S1（括号情绪标记）", "repo": "https://github.com/fishaudio/fish-speech",
        "verified": "仓库公开的括号标记语法，本机未实测；具体可用标签以仓库 README 为准",
        "capability": "文本内括号标记控制情绪与语气（如 (angry) (sad) (excited) (whispering)）；需 GPU 后端，当前未内置。",
        "params": "TTS(text=\"(excited) ...\")",
    },
]
_FISH_TAG = {"neutral": "", "happy": "(happy)", "excited": "(excited)", "sad": "(sad)", "angry": "(angry)",
             "surprised": "(surprised)", "gentle": "(soft)", "nervous": "(nervous)", "contemplative": "(sad)"}


def _index_text(seg: dict, e: dict) -> str:
    return e.get("instruct" if _lang_of(seg["text"]) != "en" else "instruct_en", e["instruct"])


def native_preview(segs, backend_id: str) -> dict:
    """把脚本转成某个原生后端可直接用的标记文本 / 参数（dict）。"""
    segs = normalize_script(segs)
    if backend_id == "kitten2":
        lines = []
        for s in segs:
            e = EMOTIONS[s["emotion"]]
            body = s["text"]
            for w in sorted(s["emphasis"], key=len, reverse=True):
                if w in body:
                    body = body.replace(w, f"((({w})))", 1)
            # KittenTTS 2 的情绪标签是行首标签，对整行生效
            lines.append((e["kitten"] + " " + body).strip())
        return {"lines": lines, "text": "\n".join(lines),
                "call": 'KittenTTS("KittenML/kitten-tts-2-nano")\n'
                        'm.generate(text, voice="Chinese", preset="expressive")  # 中文文本传 normalize=False'}
    if backend_id == "indextts2":
        items = []
        for s in segs:
            e = EMOTIONS[s["emotion"]]
            vec = [round(float(v) * float(s["intensity"]), 2) for v in e["idx_vec"]]
            items.append({"text": s["text"], "emo_vector": vec,
                          "emo_alpha": round(max(0.3, min(1.0, 0.6 + 0.4 * float(s["intensity"]))), 2),
                          "emo_text": _index_text(s, e), "use_emo_text": True,
                          "duration_factor": round(1.0 / max(0.5, float(s["rate"])), 2)})
        return {"items": items, "text": json.dumps(items, ensure_ascii=False, indent=1)}
    if backend_id in ("cosyvoice", "qwen3tts"):
        lines = []
        for s in segs:
            e = EMOTIONS[s["emotion"]]
            emph = ("，重读：" + "、".join(s["emphasis"])) if s["emphasis"] else ""
            zp = "语速 %.2f 倍，音高偏移 %+.1f 个半音" % (s["rate"], s["pitch"])
            lines.append(f"【{e['label']}】{_index_text(s, e)[:-2] if _index_text(s, e).endswith('朗读') else _index_text(s, e)}，"
                         f"{zp}，强度 {s['intensity']:.2f}{emph}。\n台词：{s['text']}")
        return {"lines": lines, "text": "\n\n".join(lines)}
    if backend_id == "fish":
        lines = []
        for s in segs:
            tag = _FISH_TAG.get(s["emotion"], "")
            lines.append((tag + " " + s["text"]).strip())
        return {"lines": lines, "text": "\n".join(lines)}
    return {"lines": [], "text": ""}


def script_has_emotion(segs) -> bool:
    return any((s.get("emotion") or "neutral") != "neutral" for s in normalize_script(segs))