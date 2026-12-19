"""内置测试文本库：中文（新闻/小说/朗读/演讲/难点/长文）+ 英文 / 中英混合专用文本库。"""
import json
import os

# 中文分类（顺序不变）
ZH_CATEGORIES = [
    "新闻标题",
    "小说叙事",
    "朗读·散文诗歌",
    "演讲致辞",
    "绕口令·多音字·数字",
    "长文本压测",
]

# 英文 / 中英混合专用分类
EN_CATEGORIES = [
    "EN·新闻标题",
    "EN·小说叙事",
    "EN·朗读·诗歌",
    "EN·演讲致辞",
    "EN·绕口令·数字",
    "EN·长文本",
]
MIX_CATEGORIES = ["中英混合"]

CATEGORIES = ZH_CATEGORIES + EN_CATEGORIES + MIX_CATEGORIES + ["自定义"]

# 模型语言 → 默认分类（选中模型后自动切到匹配的文本库）
DEFAULT_CATEGORY = {"zh": "新闻标题", "en": "EN·新闻标题", "mix": "中英混合"}


def category_lang(cat: str) -> str:
    """分类属于哪种语言：zh / en / mix（自定义算 zh，用户自己写）"""
    if cat in EN_CATEGORIES:
        return "en"
    if cat in MIX_CATEGORIES:
        return "mix"
    return "zh"

TEXTS = {
    "新闻标题": [
        ("时政要闻", "国务院常务会议部署进一步扩大内需、促进消费的政策措施，要求各地区各部门抓好落实，确保政策红利尽快释放。"),
        ("财经数据", "国家统计局发布数据，前三季度国内生产总值同比增长百分之五点二，规模以上工业增加值稳步回升，市场预期有所改善。"),
        ("科技产业", "多家企业集中发布新一代人工智能大模型，算力需求持续攀升，多地出台算力补贴政策，推动智算中心加快建设。"),
        ("民生服务", "教育部表示，将进一步扩大中小学课后服务覆盖面，丰富服务内容，切实减轻家长接送负担。"),
        ("交通出行", "全国铁路今日起实行新的列车运行图，多条高铁线路增开夜间动车组，旅客出行选择更加灵活。"),
        ("天气预警", "中央气象台发布寒潮蓝色预警，预计未来三天北方大部地区气温下降六到十摄氏度，并伴有四到六级偏北风。"),
        ("国际市场", "国际油价小幅回落，市场关注下周召开的欧佩克部长级会议，投资者普遍预期产量政策将保持稳定。"),
        ("体育赛事", "全国游泳锦标赛收官，多位年轻选手刷新个人最好成绩，国家队教练组表示将按计划推进冬训。"),
        ("文化艺术", "故宫博物院推出年度特展，百余件馆藏文物首次公开亮相，展览将持续到明年三月。"),
        ("医疗健康", "多地推进分级诊疗，社区卫生服务中心门诊量同比增长两成，基层首诊、双向转诊的格局逐步形成。"),
        ("一句话", "今日起，本市地铁四号线延长运营时间至凌晨零点三十分。"),
    ],
    "小说叙事": [
        ("陕北的夜", "夜里的风从塬上刮下来，带着黄土的腥气。他蹲在窑洞门口，把最后半块馍掰成两半，一半塞进嘴里，一半留给明天。远处的公路亮着几星灯火，像谁的眼睛，一直没有闭上。"),
        ("车站十二点", "车站的钟敲了十二下。候车室里只剩下三个人：一个抱着孩子的女人，一个打瞌睡的老人，还有一个把行李抱在怀里的年轻人。广播响了三遍，声音又轻又哑，像怕惊醒了谁。年轻人站起来，走到窗口，又退回来，终于把票揉成一团，塞进了口袋。"),
        ("旧书店", "巷子深处有一家旧书店，木头门框被岁月磨得发亮。老板姓陈，六十多岁，总坐在门口的藤椅上晒太阳，手里翻着一本掉了封皮的书。“书是旧的，字是新的。”他常说，“你看，它们还在说话。”那天下午，一个女孩进来，踮着脚在最上面一层找书，找了很久，最后只买了一本《诗经》。"),
        ("对话片段", "“你走不走？”她在门口问。\n他把杯子放下，抬头看了看窗外，说：“再等一会儿。”\n“等什么？”\n“等雨停。”\n她笑了笑，把伞立在墙边：“那就一起等。”"),
    ],
    "朗读·散文诗歌": [
        ("静夜思", "床前明月光，疑是地上霜。举头望明月，低头思故乡。"),
        ("春晓·登鹳雀楼", "春眠不觉晓，处处闻啼鸟。夜来风雨声，花落知多少。白日依山尽，黄河入海流。欲穷千里目，更上一层楼。"),
        ("春（朱自清）", "盼望着，盼望着，东风来了，春天的脚步近了。一切都像刚睡醒的样子，欣欣然张开了眼。山朗润起来了，水涨起来了，太阳的脸红起来了。"),
        ("老街黄昏", "黄昏的时候，老街的石板路被雨水泡得发亮。卖糖人的摊子收了，只剩下一个竹筐斜靠在墙上；屋檐下的燕子回来了，在梁上抖了抖翅膀，发出很轻的一声响。整条街慢慢地安静下来，安静得能听见远处河水拍岸的声音。"),
        ("荷塘月色（节选）", "曲曲折折的荷塘上面，弥望的是田田的叶子。叶子出水很高，像亭亭的舞女的裙。层层的叶子中间，零星地点缀着些白花，有袅娜地开着的，有羞涩地打着朵儿的。"),
        ("解说词", "这里是中国西北的一座小城。清晨六点，第一缕阳光越过山脊，落在古城的城墙上；卖早点的摊子冒着热气，公交车缓缓驶过钟楼。这座城的日子，就这样一天一天地开始了。"),
    ],
    "演讲致辞": [
        ("开学演讲", "各位老师、各位同学，大家好！今天我想和大家聊一个很朴素的话题——坚持。坚持不是咬牙硬撑，而是把一件小事重复很多遍，直到它变成你身体的一部分。愿我们都能在新的学期里，做一件不被看见、但一直在做的小事。"),
        ("年会致辞", "各位同事，过去一年我们走了很远的路。有过通宵达旦的加班，也有过方案被推翻的沮丧，但更多的是一起把问题解决之后的痛快。感谢每一位在岗位上认真做事的人，是你们让这些数字有了温度。"),
        ("颁奖词", "很荣幸站在这里。这份荣誉不只属于我一个人，它属于整个团队，属于那些在深夜还在改稿、在周末赶到现场的人。谢谢你们，也谢谢一直相信我们的每一位用户。"),
        ("致辞片段", "女士们、先生们，各位来宾，大家上午好！很高兴与各位相聚在这座古老而年轻的城市。接下来，我将从三个方面，向大家介绍我们过去一年的工作进展与下一步的规划。"),
        ("产品宣讲", "大家好，我是这款产品的主讲人。今天我只讲三点：它解决了什么问题，它是怎么做到的，以及它能为你的工作省下多少时间。请大家看屏幕左边第一张图。"),
    ],
    "绕口令·多音字·数字": [
        ("四是四", "四是四，十是十，十四是十四，四十是四十。不要把十四说成四十，也不要把四十说成十四。"),
        ("多音字", "他还了钱，还笑着说，还是这里好。行不行，行家一看就知道。这个人重情义，这批货又很重，别弄混了。"),
        ("数字与利率", "自二零二六年一月一日起，一年期贷款市场报价利率下调零点二五个百分点，五年期以上维持不变；本次调整涉及金额约三点六万亿元。"),
        ("中英混读", "这次发布的 TTS 模型支持中文、English 以及中英混读，参数量只有 20 MB，在普通笔记本上也能实时合成。"),
        ("数字串", "订单号 20261128，金额 1,280.50 元，折扣 8.8 折，预计 3 到 5 个工作日送达，联系电话 010-8888 6666。"),
        ("长句", "在充分评估风险、反复核对数据、广泛听取意见之后，项目组最终决定按原计划推进，并在每个关键节点设置复核环节，确保进度与质量同步可控。"),
    ],
    "长文本压测": [
        ("约400字", "夜深了，城市的灯光一盏一盏地熄灭，只剩下写字楼最上面几层还亮着。他坐在靠窗的位置，把今天的会议记录又看了一遍，红笔在纸上画出几道线。窗外偶尔有车驶过，灯光扫过天花板，又很快消失。\n他想起很多年前，也是这样的夜晚，他第一次独自完成一个项目。那时他什么都不懂，只会一遍遍地改，一遍遍地问。现在他带团队，要做的事情更多了，反而更常想起那种笨拙的认真。\n桌上的咖啡已经凉了。他站起来，走到窗边，看见远处的高架桥上有一条流动的光带，缓慢而持续。城市没有睡，只是换了一种呼吸的方式。\n他回到座位，把最后一页看完，合上本子。明天还要早起，还有很多人要见，还有很多问题要解决。但此刻他心里是安静的，因为他知道，今天做的每一件小事，都在为明天铺路。"),
        ("约250字", "清晨的菜市场是最热闹的地方。卖菜的把青菜码得整整齐齐，叶子上还带着露水；卖鱼的大声吆喝，手起刀落，鱼鳞在灯下闪着光；卖早点的摊子前排着长队，热气腾腾的蒸笼一屉一屉地揭开。人们提着袋子，走走停停，讨价还价，偶尔停下来和老熟人聊两句家常。这里的每一笔生意都不大，但每一笔都很实在。太阳升起来，照在湿漉漉的地面上，整条街都亮堂堂的。"),
    ],
    # ---------------- 英文专用文本库 ----------------
    "EN·新闻标题": [
        ("Headlines", "The Federal Reserve held interest rates steady on Wednesday, citing steady job growth and inflation that remains above its two percent target."),
        ("Technology", "Three major chipmakers unveiled new artificial intelligence accelerators this week, as demand for data center computing continues to climb."),
        ("Science", "Astronomers said they had detected water vapor in the atmosphere of a nearby exoplanet, a discovery that could sharpen the search for habitable worlds."),
        ("Weather", "A powerful storm system is expected to bring heavy rain and strong winds to the Pacific Northwest through the weekend, forecasters warned."),
        ("Sports", "The home team clinched a playoff spot with a narrow victory on Sunday, ending a four-year drought for the franchise."),
        ("One-liner", "The city council voted to extend late-night bus service through the end of next year."),
        ("Market", "Oil prices slipped on Thursday as investors weighed rising crude inventories against signs of stronger demand in Asia."),
    ],
    "EN·小说叙事": [
        ("The Lighthouse", "The wind came off the water in long, gray gusts, rattling the shutters of the small house on the cliff. She stood at the window with a cup of tea going cold in her hands, watching the light swing round and round, patient as a heartbeat. Somewhere below, the tide dragged the pebbles back and forth, and she thought, not for the first time, that the sea never really rested."),
        ("The Letter", "He found the letter tucked inside a book he had not opened in years. The paper had yellowed at the edges, and the ink had faded to the color of weak tea. He read it twice, then folded it carefully along the same old creases and set it back between the pages, exactly where it had waited for him."),
        ("Dialogue", "\"Are you coming?\" she asked from the doorway.\nHe looked up from the map, then at the rain streaking the window. \"Give me five minutes.\"\n\"We don't have five minutes.\"\n\"Then give me two.\"\nShe laughed despite herself and leaned against the frame. \"Two. I'm counting.\""),
    ],
    "EN·朗读·诗歌": [
        ("The Road Not Taken (excerpt)", "Two roads diverged in a yellow wood, And sorry I could not travel both And be one traveler, long I stood And looked down one as far as I could To where it bent in the underbrush."),
        ("Spring", "A sudden spring rain taps on the roof, the garden drinks its fill, and every leaf turns a deeper green. The sparrows shake the water from their wings and sing as though the whole bright morning belonged to them."),
        ("The Old Street", "At dusk the old stone street glistens with rain. The candy seller has packed away his stall, and a single swallow returns to its nest beneath the eaves, shaking out its wings with a soft sound. The street grows quiet, quiet enough to hear the river turning far away."),
    ],
    "EN·演讲致辞": [
        ("Commencement", "Good morning, everyone. Today I want to talk about one simple idea: persistence. Persistence is not gritting your teeth and holding on. It is doing a small thing again and again until it becomes part of who you are. I hope each of you finds one quiet thing to keep doing."),
        ("Team Address", "Thank you all for being here. The past year took us farther than any of us expected. There were late nights, and there were plans that fell apart, but there were far more moments when we solved a problem together and felt that unmistakable thrill. Thank you for making the numbers mean something."),
        ("Product Launch", "Hello, and welcome. I have just three things to show you today: the problem we set out to solve, how the product actually works, and how much time it can save you every week. Let's start with the very first slide on the left."),
    ],
    "EN·绕口令·数字": [
        ("She Sells Sea Shells", "She sells sea shells by the sea shore, and the shells she sells are surely sea shells. So if she sells shells on the sea shore, I'm sure she sells seashore shells."),
        ("Peter Piper", "Peter Piper picked a peck of pickled peppers. A peck of pickled peppers Peter Piper picked. If Peter Piper picked a peck of pickled peppers, where's the peck of pickled peppers Peter Piper picked?"),
        ("Numbers & Finance", "The benchmark rate was cut by twenty-five basis points, from four point seven five percent to four point five percent, effective January first, two thousand and twenty-seven."),
        ("Mixed Digits", "Order number 20261128, total 1,280.50 dollars, a discount of 8.8 percent, delivery in 3 to 5 business days. Call 010-8888-6666 for support."),
    ],
    "EN·长文本": [
        ("Night Shift (about 300 words)", "It was late, and the city lights were going out one by one, except for the top few floors of the office tower where he still sat by the window. He read through the minutes of the day's meeting once more, drawing a few lines in red ink. Outside, a car passed now and then, its headlights sweeping across the ceiling and vanishing again.\nHe remembered a night long ago, much like this one, when he had finished a project on his own for the first time. Back then he knew almost nothing. He could only revise, and ask, and revise again. Now he led a team, and there was more to do than ever, and yet he found himself thinking more often about that clumsy, patient way of working.\nThe coffee on his desk had gone cold. He stood up and walked to the window. Far away, a river of light moved steadily along the elevated highway. The city was not asleep; it had only changed the way it breathed.\nHe went back to his seat, finished the last page, and closed the notebook. Tomorrow would come early, with more people to meet and more problems to solve. But for now he felt calm, because he knew that every small thing done today was laying a road for tomorrow."),
        ("Community Garden (about 160 words)", "The morning market is the liveliest place in town. The vegetable sellers stack their greens in neat rows, leaves still beaded with dew; the fishmonger calls out prices and works his knife with a practiced hand; and a long line forms at the breakfast stall, where steam rises from the bamboo baskets one after another. People walk slowly with their bags, stopping to bargain, pausing to exchange a few words with old friends. None of the sales are large, but every one of them is real. The sun climbs higher, and the wet street shines."),
    ],
    # ---------------- 中英混合专用 ----------------
    "中英混合": [
        ("发布会混读", "今天发布的 TTS 模型支持中文、English 以及中英混读，模型大小只有 20 MB，在普通笔记本上也能做到实时合成，RTF 低于 0.3。"),
        ("代码与术语", "请把 config.json 里的 sample_rate 改成 16000，然后运行 python main.py，看一下 terminal 输出的 log 有没有报错。"),
        ("办公场景", "这个项目的 deadline 是下周五，我们的 team 需要在本周内完成 UI design 和 API 接口联调，确保下周一能准时上线。"),
        ("生活口语", "周末我打算去 Starbucks 买一杯 latte，然后回家看一部 Netflix 的 documentary，顺便把新买的 iPad 充上电。"),
        ("新闻混播", "根据最新发布的 AI report，China 在 large language model 领域的论文数量已经位居全球第一，占比超过百分之四十。"),
        ("中英数字", "这款笔记本搭载 Intel Core i7 处理器，16 GB 内存，512 GB SSD，售价 5999 元，续航大约 12 个小时。"),
        ("对话混读", "“你明天几点出发去 airport？”“大概 7 点半吧，我得提前 check in，不然怕赶不上。”"),
        ("长句混读", "在使用 sherpa-onnx 这个 framework 时，我们建议先下载 quantized 版本的 ONNX model，这样可以显著降低内存占用，同时保持不错的 audio quality。"),
    ],
    "自定义": [
        ("自定义文本", "在这里输入你想让模型朗读的内容。"),
    ],
}


def default_text(category: str) -> str:
    items = TEXTS.get(category) or TEXTS["新闻标题"]
    return items[0][1]


# ---------------- 使用者自己的文本 ----------------
def _user_path() -> str:
    from . import config
    return os.path.join(config.app_root(), "data", "custom_texts.json")


def load_user_texts() -> list:
    """[[标题, 正文], ...]，使用者自己保存的常用文本。"""
    try:
        with open(_user_path(), "r", encoding="utf-8") as f:
            data = json.load(f)
        return [[str(a), str(b)] for a, b in data if str(b).strip()]
    except Exception:
        return []


def save_user_texts(items: list):
    path = _user_path()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump([[a, b] for a, b in items], f, ensure_ascii=False, indent=1)


def add_user_text(title: str, body: str) -> list:
    body = (body or "").strip()
    if not body:
        return load_user_texts()
    items = load_user_texts()
    title = (title or "").strip() or f"我的文本 {len(items) + 1}"
    for i, (t, b) in enumerate(items):
        if b == body:
            items[i][0] = title
            save_user_texts(items)
            return items
    items.append([title, body])
    save_user_texts(items)
    return items


def remove_user_text(index: int) -> list:
    items = load_user_texts()
    if 0 <= index < len(items):
        items.pop(index)
        save_user_texts(items)
    return items


def custom_items() -> list:
    """自定义分类 = 内置提示条 + 使用者保存的文本"""
    return [list(x) for x in TEXTS["自定义"]] + [list(x) for x in load_user_texts()]


# 难度阶梯：用于批量测评，L1 短句 → L5 长文
LADDER = [
    ("L1 短句", "今天天气不错。"),
    ("L2 数字", "前三季度国内生产总值同比增长百分之五点二，总额约一百二十一万亿元。"),
    ("L3 多音字", "他还了钱，还笑着说，还是这里好。这个人重情义，这批货又很重。"),
    ("L4 中英混读", "这次发布的 TTS 模型支持中文、English 以及中英混读，参数只有 20 MB。"),
    ("L5 长文", "夜深了，城市的灯光一盏一盏地熄灭，只剩下写字楼最上面几层还亮着。他坐在靠窗的位置，"
                "把今天的会议记录又看了一遍，红笔在纸上画出几道线。窗外偶尔有车驶过，灯光扫过天花板，"
                "又很快消失。桌上的咖啡已经凉了，他站起来走到窗边，看见远处高架桥上有一条流动的光带，"
                "缓慢而持续。城市没有睡，只是换了一种呼吸的方式。"),
]

# ================= 英文 / 中英混合测评文本 =================
# 难度阶梯：L1 短句 → L5 中英长混读
LADDER_EN = [
    ("EN-L1 短句", "The weather is nice today."),
    ("EN-L2 数字", "Revenue rose by 5.2 percent to about 121 billion dollars in the first three quarters."),
    ("EN-L3 绕口令", "She sells sea shells by the sea shore, and the shells she sells are surely sea shells."),
    ("EN-L4 日常对话", "Could you send me the report by Friday? I will review it on the train and get back to you with a few comments before Monday morning."),
    ("EN-L5 长文", "It was late, and the city lights were going out one by one, except for the top few floors of the office tower where he still sat by the window. "
                   "He read through the minutes of the day's meeting once more, drawing a few lines in red ink. Outside, a car passed now and then, "
                   "its headlights sweeping across the ceiling and vanishing again. The coffee on his desk had gone cold. He stood up and walked to the window. "
                   "Far away, a river of light moved steadily along the elevated highway. The city was not asleep; it had only changed the way it breathed."),
]

EN_NEWS = [
    ("EN 新闻·央行", "The Federal Reserve held interest rates steady on Wednesday, citing steady job growth and inflation that remains above its two percent target."),
    ("EN 新闻·科技", "Three major chipmakers unveiled new artificial intelligence accelerators this week, as demand for data center computing continues to climb."),
    ("EN 新闻·天气", "A powerful storm system is expected to bring heavy rain and strong winds to the Pacific Northwest through the weekend, forecasters warned."),
]

EN_NOVEL = [
    ("EN 小说·灯塔", "The wind came off the water in long, gray gusts, rattling the shutters of the small house on the cliff. "
                   "She stood at the window with a cup of tea going cold in her hands, watching the light swing round and round, patient as a heartbeat. "
                   "Somewhere below, the tide dragged the pebbles back and forth, and she thought, not for the first time, that the sea never really rested."),
]

EN_SPEECH = [
    ("EN 演讲·毕业致辞", "Good morning, everyone. Today I want to talk about one simple idea: persistence. "
                       "Persistence is not gritting your teeth and holding on. It is doing a small thing again and again until it becomes part of who you are. "
                       "I hope each of you finds one quiet thing to keep doing."),
]

MIX_TEXTS = [
    ("中英·发布会", "今天发布的 TTS 模型支持中文、English 以及中英混读，模型大小只有 20 MB，在普通笔记本上也能做到实时合成，RTF 低于 0.3。"),
    ("中英·办公", "这个项目的 deadline 是下周五，我们的 team 需要在本周内完成 UI design 和 API 接口联调，确保下周一能准时上线。"),
    ("中英·术语", "在使用 sherpa-onnx 这个 framework 时，我们建议先下载 quantized 版本的 ONNX model，这样可以显著降低内存占用，同时保持不错的 audio quality。"),
]

# 英文 / 混合测评台的三组快捷勾选
BENCH_SETS_EN = [
    ("阶梯 EN-L1→L5（5 段）", LADDER_EN),
    ("英文新闻标题（3 条）", EN_NEWS),
    ("英文小说（1 段）", EN_NOVEL),
    ("英文演讲（1 段）", EN_SPEECH),
    ("中英混合（3 条）", MIX_TEXTS),
]

# ================= v1.6.0 克隆 / 声音复刻专用文本库 =================
# 与上面的中文 / 英文 / 混合文本库物理分开：不进 CATEGORIES、不进 TEXTS，
# 这样试听台原来的文本分类顺序与条目完全不变（不影响旧功能）。
CLONE_CATEGORIES = ["克隆·中文", "克隆·英文", "克隆·中英混合"]

CLONE_DEFAULT = {"zh": "克隆·中文", "en": "克隆·英文", "mix": "克隆·中英混合"}

CLONE_TEXTS = {
    "克隆·中文": [
        ("日常·公园", "清晨的公园里，老人们打着太极，孩子们追逐嬉戏，空气里飘着阵阵桂花香。"),
        ("办公·邮件", "请把这份报告在明天下午三点之前发到我的邮箱，记得抄送给项目组的同事。"),
        ("叙事·面馆", "这家小面馆开了二十多年，汤头浓郁，面条筋道，街坊邻居几乎每天都要来吃一碗。"),
        ("科技·AI", "人工智能正在改变我们的工作方式，从写代码到做设计，很多重复劳动都可以交给机器。"),
    ],
    "克隆·英文": [
        ("Morning Harbor", "The morning sun rose slowly over the quiet harbor, painting the water in shades of gold."),
        ("Office Email", "Please send the final report to my email before three o'clock tomorrow afternoon."),
        ("The Bookshop", "This little bookshop has stood on the corner for more than thirty years."),
        ("Technology", "Artificial intelligence is changing the way we work, from writing code to designing products."),
    ],
    "克隆·中英混合": [
        ("日常混读", "今天天气真好，我们一起去 Central Park 散散步，顺便买一杯 iced latte 吧。"),
        ("办公混读", "这个 project 的 deadline 就在下周，我们需要尽快完成 UI design 和 API 测试。"),
        ("数码混读", "新款 laptop 搭载了最新的 AI 芯片，续航时间超过 12 个小时，售价 5999 元。"),
        ("协作混读", "在 Friday 之前，请大家把 feedback 整理好发到 Slack channel，谢谢配合。"),
    ],
}


def clone_category_lang(cat: str) -> str:
    if cat in ("克隆·英文", "克隆·自定义"):
        if cat == "克隆·英文":
            return "en"
        return "zh"
    if cat == "克隆·中英混合":
        return "mix"
    return "zh"


def clone_items(cat: str) -> list:
    return [list(x) for x in CLONE_TEXTS.get(cat, CLONE_TEXTS["克隆·中文"])]


CLONE_CUSTOM_PATH = lambda: os.path.join(_data_dir(), "clone_custom_texts.json")


def clone_custom_items() -> list:
    try:
        with open(CLONE_CUSTOM_PATH(), "r", encoding="utf-8") as f:
            d = json.load(f)
        if isinstance(d, list):
            return [[x.get("title", ""), x.get("text", "")] for x in d if isinstance(x, dict)]
    except Exception:
        pass
    return []


def add_clone_custom(title: str, body: str) -> list:
    """保存一条克隆自定义文本（单独存 data/clone_custom_texts.json，不碰原有自定义文本）。"""
    body = (body or "").strip()
    if not body:
        raise ValueError("文本不能为空")
    items = clone_custom_items()
    items = [x for x in items if x[1] != body]
    items.append([(title or "").strip() or f"我的克隆文本 {len(items) + 1}", body])
    with open(CLONE_CUSTOM_PATH(), "w", encoding="utf-8") as f:
        json.dump([{"title": a, "text": b} for a, b in items], f, ensure_ascii=False, indent=1)
    return items


def remove_clone_custom(index: int) -> list:
    items = clone_custom_items()
    if 0 <= index < len(items):
        items.pop(index)
        with open(CLONE_CUSTOM_PATH(), "w", encoding="utf-8") as f:
            json.dump([{"title": a, "text": b} for a, b in items], f, ensure_ascii=False, indent=1)
    return items
