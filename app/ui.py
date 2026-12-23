"""主界面：模型获取 → 自动识别 → 选文本 → 试听 → 评分对比。"""
import csv
import datetime
import os
import queue
import random
import sys
import threading
import time
import tkinter as tk
import tkinter.font as tkfont
from tkinter import filedialog, messagebox, simpledialog, ttk

import numpy as np

from . import (bench, catalog, clone, clone_catalog, clone_rank, config, detect, downloader, emotion, en_research,
               engine, engine_pack, envs, license, mirrors, player, presets, ranking, texts)

BG = "#f6f7fb"
CARD = "#ffffff"
ACCENT = "#2f6feb"
MUTED = "#6b7280"


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.settings = config.load_settings()
        config.ensure_dirs()

        self.title(f"{config.APP_NAME}  v{config.APP_VERSION}")
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        w, h = max(1020, min(1320, sw - 60)), max(660, min(860, sh - 110))
        x, y = max(0, (sw - w) // 2), max(0, (sh - h) // 2 - 10)
        self.geometry(f"{w}x{h}+{x}+{y}")
        self.minsize(min(1020, w), min(660, h))
        self.configure(bg=BG)
        self._setup_fonts()
        self._screen = (sw, sh)
        try:
            config.log(f"=== {config.APP_NAME} v{config.APP_VERSION} 启动；exe={sys.executable}；"
                       f"目录={config.app_root()}；屏幕={sw}x{sh}；窗口={w}x{h}；"
                       f"{player.device_desc()} ===")
        except Exception:
            pass

        self.models = []
        self.model_map = {}
        self.current = None
        self.current_variant = ""
        self.sid_max = 0
        self.results = {}
        self.busy = False
        self.cancel_evt = threading.Event()
        self.q = queue.Queue()
        self.playlist = []
        self._play_after = None
        self._last_wave = None
        self.blind = None

        self._build_ui()
        self._refresh_models()
        self.after(80, self._poll_queue)
        self.after(120, self._fit_left)

    # ---------------- 基础 ----------------
    def _setup_fonts(self):
        fam = "Microsoft YaHei UI"
        self.f_base = tkfont.Font(family=fam, size=10)
        self.f_small = tkfont.Font(family=fam, size=9)
        self.f_bold = tkfont.Font(family=fam, size=10, weight="bold")
        self.f_title = tkfont.Font(family=fam, size=16, weight="bold")
        self.option_add("*Font", self.f_base)
        style = ttk.Style(self)
        try:
            style.theme_use("clam")
        except Exception:
            pass
        style.configure("TFrame", background=BG)
        style.configure("Card.TFrame", background=CARD)
        style.configure("TLabel", background=BG, foreground="#111827")
        style.configure("Muted.TLabel", background=BG, foreground=MUTED, font=self.f_small)
        style.configure("Title.TLabel", background=BG, foreground="#111827", font=self.f_title)
        style.configure("Big.TButton", font=self.f_bold, padding=(14, 8))
        style.configure("Accent.TButton", font=self.f_bold, padding=(18, 9),
                        background=ACCENT, foreground="white")
        style.map("Accent.TButton", background=[("active", "#1f55c0"), ("disabled", "#9db6ee")])
        style.configure("Treeview", rowheight=26, font=self.f_base)
        style.configure("Treeview.Heading", font=self.f_bold)
        style.configure("TNotebook", background=BG)

    def status(self, text, color="#374151"):
        self.status_var.set(text)
        self.status_label.configure(foreground=color)

    def _set_busy(self, busy: bool):
        self.busy = busy
        state = "disabled" if busy else "normal"
        for b in (getattr(self, "btn_test", None), getattr(self, "btn_batch", None),
                  getattr(self, "btn_download", None), getattr(self, "btn_dl_preset", None),
                  getattr(self, "btn_bench", None), getattr(self, "btn_test_top", None),
                  getattr(self, "btn_repair_top", None),
                  getattr(self, "btn_clone_test", None), getattr(self, "btn_clone_dl", None),
                  getattr(self, "btn_clone_bench", None), getattr(self, "btn_clone_bench2", None),
                  getattr(self, "btn_clone_import", None), getattr(self, "btn_clone_record", None),
                  getattr(self, "btn_emo_test", None), getattr(self, "btn_emo_cur", None),
                  getattr(self, "btn_emo_ab", None)):
            if b is None:
                continue
            try:
                b.configure(state=state)
            except Exception:
                pass
        if not busy:
            self.cancel_evt.clear()

    # ---------------- 布局 ----------------
    def _build_toolbar(self, parent):
        """顶部常驻工具栏：不管在哪个页签、屏幕多大、DPI 多少，这几个关键按键都看得到。"""
        tb = ttk.Frame(parent, padding=(10, 8, 10, 4))
        tb.pack(fill="x", side="top")
        self.btn_test_top = ttk.Button(tb, text="▶ 试听当前模型", style="Accent.TButton",
                                       command=self._test_current)
        self.btn_test_top.pack(side="left")
        ttk.Button(tb, text="■ 停止", width=7, command=self._stop_all).pack(side="left", padx=(8, 0))
        ttk.Separator(tb, orient="vertical").pack(side="left", fill="y", padx=10)
        self.btn_repair_top = ttk.Button(tb, text="修复模型文件", width=12, command=self._repair_model)
        self.btn_repair_top.pack(side="left")
        self.btn_sound_top = ttk.Button(tb, text="声卡自检", width=10, command=self._sound_check)
        self.btn_sound_top.pack(side="left", padx=(8, 0))
        ttk.Button(tb, text="打开输出", width=9,
                   command=lambda: os.startfile(config.outputs_dir())).pack(side="left", padx=(8, 0))
        ttk.Button(tb, text="查看运行日志", command=self._open_log).pack(side="left", padx=(8, 0))
        self.tb_hint = ttk.Label(tb, text="", style="Muted.TLabel")
        self.tb_hint.pack(side="right")

    def _on_win_configure(self, evt=None):
        if evt is not None and evt.widget is not self:
            return
        if getattr(self, "_fit_after", None):
            try:
                self.after_cancel(self._fit_after)
            except Exception:
                pass
        self._fit_after = self.after(80, self._fit_left)

    def _recheck_left(self):
        try:
            self.update_idletasks()
        except Exception:
            pass
        self._fit_left()

    def _fit_left(self):
        """窗口变矮时自动收紧左栏推荐列表行数，保证 ③ 已下载模型的按键行（含「修复模型文件」）永远可见。"""
        try:
            left = self._left_frame
            kids = left.winfo_children()
            if len(kids) < 3:
                return
            g1, g2, g3 = kids[0], kids[1], kids[2]
            avail = left.winfo_height() - 20
            if avail < 200:
                return
            tree_req = self.tree_preset.winfo_reqheight()
            base = g1.winfo_reqheight() + g3.winfo_reqheight() + 20 + (g2.winfo_reqheight() - tree_req)
            rows = int((avail - base) / 26)
            rows = max(1, min(10, rows))
            if rows != self._preset_rows_cur:
                self._preset_rows_cur = rows
                self.tree_preset.configure(height=rows)
                self.after_idle(self._recheck_left)
        except Exception:
            pass

    def _open_log(self):
        p = config.log_path()
        if not os.path.exists(p):
            messagebox.showinfo("运行日志", f"还没有日志：{p}")
            return
        try:
            os.startfile(p)
        except Exception as e:
            messagebox.showerror("打开失败", f"{e}\n\n日志位置：{p}")

    def _open_url(self, url):
        """用系统默认浏览器打开模型仓库 / 项目网页。"""
        url = (url or "").strip()
        if not url:
            return
        try:
            import webbrowser
            webbrowser.open(url)
            self.status(f"已在浏览器打开：{url}", ACCENT)
            config.log(f"[打开网址] {url}")
        except Exception as e:
            messagebox.showerror("打开失败", f"{e}\n\n网址：{url}")

    def _bind_link_column(self, tree, col_id, urls, dbl=None):
        """表格里的「网址」列：鼠标移上去变小手，点一下直接在浏览器打开；双击别处交给 dbl 回调。
        urls 是 {行 iid: 网址} 字典，刷新榜单时原地更新即可。"""
        last = {"key": None, "t": 0.0}

        def on_click(evt):
            try:
                if tree.identify_column(evt.x) != col_id:
                    return None
                row = tree.identify_row(evt.y)
                url = urls.get(row)
                if not url:
                    return None
                key = (row, url)
                now = time.time()
                if last["key"] == key and now - last["t"] < 0.9:   # 双击的第二下不重复开
                    return None
                last["key"], last["t"] = key, now
                self._open_url(url)
            except Exception as e:
                config.log(f"[打开网址] 失败：{e}")
            return None

        def on_motion(evt):
            try:
                hand = (tree.identify_column(evt.x) == col_id and tree.identify_row(evt.y))
                tree.configure(cursor="hand2" if hand else "")
            except Exception:
                pass

        tree.bind("<Button-1>", on_click, add="+")
        tree.bind("<Motion>", on_motion, add="+")

        def on_dbl(evt):
            try:
                if tree.identify_column(evt.x) == col_id:
                    return None
            except Exception:
                pass
            if dbl is not None:
                dbl()
            return None

        tree.bind("<Double-1>", on_dbl)

    def _tag_links(self, widget, urls):
        """把文本框里出现的网址做成蓝色下划线，点一下打开。"""
        widget.tag_configure("link", foreground="#1d4ed8", underline=True)
        for u in urls:
            if not u:
                continue
            start = "1.0"
            while True:
                pos = widget.search(u, start, stopindex="end")
                if not pos:
                    break
                end = f"{pos}+{len(u)}c"
                widget.tag_add("link", pos, end)
                start = end
            widget.tag_bind("link", "<Button-1>", lambda e, url=u: self._open_url(url))
        widget.tag_bind("link", "<Enter>", lambda e: widget.configure(cursor="hand2"))
        widget.tag_bind("link", "<Leave>", lambda e: widget.configure(cursor=""))

    def _build_ui(self):
        main = ttk.Frame(self)
        main.pack(fill="both", expand=True)
        self._build_toolbar(main)

        self.nb = ttk.Notebook(main)
        self.nb.pack(fill="both", expand=True)
        style = ttk.Style(self)
        style.configure("TNotebook.Tab", font=self.f_bold, padding=(16, 7))

        tab1 = ttk.Frame(self.nb)
        self.nb.add(tab1, text="  试听台  ")
        left = ttk.Frame(tab1, width=430)
        left.pack(side="left", fill="y", padx=(10, 5), pady=10)
        left.pack_propagate(False)
        self._left_frame = left
        self._preset_rows_cur = None

        right = ttk.Frame(tab1)
        right.pack(side="left", fill="both", expand=True, padx=(5, 10), pady=10)

        self._build_left(left)
        self._build_right(right)
        self.bind("<Configure>", self._on_win_configure)

        tab2 = ttk.Frame(self.nb)
        self.nb.add(tab2, text="  模型档案  ")
        self._build_catalog(tab2)

        tab3 = ttk.Frame(self.nb)
        self.nb.add(tab3, text="  测评台  ")
        self._build_bench(tab3)

        tab4 = ttk.Frame(self.nb)
        self.nb.add(tab4, text="  排行榜  ")
        self._build_rank(tab4)

        tab5 = ttk.Frame(self.nb)
        self.nb.add(tab5, text="  镜像与加速  ")
        self._build_mirrors(tab5)

        tab6 = ttk.Frame(self.nb)
        self.nb.add(tab6, text="  英文 / 混合  ")
        self._build_enmix(tab6)

        # v1.6.0 第 7 个页签：克隆 / 声音复刻（与前面 6 个页签隔离：自己的目录、参考音库、文本库、排行榜）
        tab7 = ttk.Frame(self.nb)
        self.nb.add(tab7, text="  🎙 克隆 / 声音复刻  ")
        self._build_clone(tab7)

        # v1.7.0 第 8 个页签：情绪 / 台词（A 档，独立隔离：自己的脚本、模型选择、文本库、结果记录）
        tab8 = ttk.Frame(self.nb)
        self.nb.add(tab8, text="  🎭 情绪 / 台词  ")
        self._build_emotion(tab8)

        bar = ttk.Frame(self)
        bar.pack(fill="x", side="bottom")
        self.status_var = tk.StringVar(value="就绪")
        self.status_label = ttk.Label(bar, textvariable=self.status_var, style="Muted.TLabel",
                                      background=CARD, padding=(10, 5))
        self.status_label.pack(fill="x", side="left")
        self.progress = ttk.Progressbar(bar, mode="determinate", length=260)
        self.progress.pack(side="right", padx=8)

    def _build_left(self, left):
        # ① 下载
        g1 = ttk.LabelFrame(left, text=" ① 获取模型：公开仓库地址 / 直链 ", padding=10)
        g1.pack(fill="x")
        g1.columnconfigure(0, weight=1)
        ttk.Label(g1, text="支持：作者/仓库名、作者/仓库#子目录（如 MeloTTS 的 onnx_exports/zh）、huggingface 链接、GitHub 链接、.tar.bz2 / .zip 直链",
                  style="Muted.TLabel", wraplength=380).grid(row=0, column=0, columnspan=2, sticky="w")
        self.src_var = tk.StringVar(value=self.settings.get("last_source", ""))
        self.entry_src = ttk.Entry(g1, textvariable=self.src_var)
        self.entry_src.grid(row=1, column=0, columnspan=2, sticky="we", pady=(6, 4))
        self.entry_src.bind("<Return>", lambda e: self._download())

        ttk.Label(g1, text="下载源").grid(row=2, column=0, sticky="w")
        self.endpoint_var = tk.StringVar(value=self.settings.get("endpoint", config.PRESET_ENDPOINTS[0]))
        self.cb_endpoint = ttk.Combobox(g1, textvariable=self.endpoint_var, width=26,
                                        values=list(config.PRESET_ENDPOINTS))
        self.cb_endpoint.grid(row=2, column=1, sticky="e")

        self.btn_download = ttk.Button(g1, text="下载并自动识别", style="Accent.TButton",
                                       command=self._download)
        self.btn_download.grid(row=3, column=0, columnspan=2, sticky="we", pady=(8, 4))
        self.dl_status = ttk.Label(g1, text="", style="Muted.TLabel", wraplength=390)
        self.dl_status.grid(row=4, column=0, columnspan=2, sticky="w")
        # 试听台支持范围说明入口（能听 / 听不了哪些模型）
        self.lnk_support = tk.Label(g1, text="❓ 试听台能听哪些模型？哪些听不了？点这里看说明",
                                    fg=ACCENT, bg=BG, font=self.f_small, cursor="hand2",
                                    anchor="w", justify="left")
        self.lnk_support.grid(row=5, column=0, columnspan=2, sticky="w", pady=(4, 0))
        self.lnk_support.bind("<Button-1>", self._show_support_scope)

        # ② 预置
        g2 = ttk.LabelFrame(left, text=" ② 推荐：中文 / 英文 / 中英混合 蒸馏·量化模型 ", padding=8)
        g2.pack(fill="x", pady=(10, 0))
        cols = ("name", "size", "status", "url")
        preset_rows = 10 if self._screen[1] >= 1000 else 6
        self.tree_preset = ttk.Treeview(g2, columns=cols, show="headings", height=preset_rows,
                                        selectmode="browse")
        self.tree_preset.heading("name", text="模型（【英】/【中英】= 非中文；✅=已下载）")
        self.tree_preset.heading("size", text="体积")
        self.tree_preset.heading("status", text="状态")
        self.tree_preset.heading("url", text="网址（点这列打开）")
        self.tree_preset.column("name", width=166)
        self.tree_preset.column("size", width=52, anchor="e")
        self.tree_preset.column("status", width=70, anchor="center")
        self.tree_preset.column("url", width=110, anchor="w")
        self.tree_preset.tag_configure("en", foreground="#1d4ed8")
        self.tree_preset.tag_configure("mix", foreground="#7c3aed")
        self._preset_urls = {}
        for p in presets.PRESETS:
            tag = ("en",) if p[0].startswith("【英】") else (("mix",) if p[0].startswith("【中英】") else ())
            url = catalog.url_for_repo(p[1])
            self._preset_urls[p[1]] = url
            self.tree_preset.insert("", "end", iid=p[1],
                                    values=(p[0], p[3], self._preset_status(p[1]), catalog.short_url(url, 24)), tags=tag)
        self.tree_preset.pack(fill="x")
        self.preset_note = ttk.Label(g2, text="", style="Muted.TLabel", wraplength=392)
        self.preset_note.pack(fill="x", pady=(4, 0))
        self.preset_note.bind("<Button-1>", lambda e: self._on_preset_note_click())
        self.tree_preset.bind("<<TreeviewSelect>>", self._on_preset_select)
        self._bind_link_column(self.tree_preset, f"#{cols.index('url') + 1}", self._preset_urls,
                               dbl=self._download_preset)
        self.btn_dl_preset = ttk.Button(g2, text="下载选中的推荐模型", command=self._download_preset)
        self.btn_dl_preset.pack(fill="x", pady=(6, 0))

        # ③ 已下载
        g3 = ttk.LabelFrame(left, text=" ③ 已下载模型（点击选用；蓝=英文 紫=中英混合） ", padding=8)
        g3.pack(fill="both", expand=True, pady=(10, 0))
        cols3 = ("name", "lang", "engine", "size")
        # 按键行先 pack 到最底部：窗口再矮也先保证「修复模型文件」等按键可见，列表自己缩
        row = ttk.Frame(g3)
        row.pack(side="bottom", fill="x", pady=(6, 0))
        ttk.Button(row, text="刷新", width=6, command=self._refresh_models).pack(side="left")
        ttk.Button(row, text="打开目录", width=9,
                   command=lambda: os.startfile(config.models_dir())).pack(side="left", padx=6)
        ttk.Button(row, text="修复模型文件", width=12,
                   command=self._repair_model).pack(side="left", padx=(0, 6))
        ttk.Button(row, text="移除文件", width=8, command=self._remove_model).pack(side="right")
        wrap = ttk.Frame(g3)
        wrap.pack(fill="both", expand=True)
        self.tree_model = ttk.Treeview(wrap, columns=cols3, show="headings", selectmode="browse",
                                       height=2)
        for col, txt, w, anchor in (("name", "模型", 150, "w"), ("lang", "语言", 56, "center"),
                                    ("engine", "引擎", 92, "w"), ("size", "体积", 62, "e")):
            self.tree_model.heading(col, text=txt)
            self.tree_model.column(col, width=w, anchor=anchor)
        self.tree_model.tag_configure("lang-en", foreground="#1d4ed8")
        self.tree_model.tag_configure("lang-mix", foreground="#7c3aed")
        sb = ttk.Scrollbar(wrap, orient="vertical", command=self.tree_model.yview)
        self.tree_model.configure(yscrollcommand=sb.set)
        self.tree_model.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        self.tree_model.bind("<<TreeviewSelect>>", self._on_model_select)
        self.tree_model.bind("<Double-1>", lambda e: self._on_model_select(None))

    def _build_right(self, right):
        header = ttk.Frame(right)
        header.pack(fill="x")
        self.lbl_model = ttk.Label(header, text="未选择模型", style="Title.TLabel")
        self.lbl_model.pack(anchor="w")
        self.lbl_meta = ttk.Label(header, text="从左栏下载或选中一个模型", style="Muted.TLabel",
                                  wraplength=760)
        self.lbl_meta.pack(anchor="w", pady=(2, 6))

        ctr = ttk.Frame(header)
        ctr.pack(fill="x")
        ttk.Label(ctr, text="模型文件").pack(side="left")
        self.variant_var = tk.StringVar()
        self.cb_variant = ttk.Combobox(ctr, textvariable=self.variant_var, width=34, state="readonly")
        self.cb_variant.pack(side="left", padx=(6, 16))
        self.cb_variant.bind("<<ComboboxSelected>>", self._on_variant)

        ttk.Label(ctr, text="说话人").pack(side="left")
        self.sid_var = tk.IntVar(value=0)
        self.sp_sid = tk.Spinbox(ctr, from_=0, to=0, width=6, textvariable=self.sid_var)
        self.sp_sid.pack(side="left", padx=(6, 4))
        ttk.Button(ctr, text="随机音色", width=9,
                   command=self._random_speaker).pack(side="left", padx=(0, 16))

        ttk.Label(ctr, text="语速").pack(side="left")
        self.speed_var = tk.DoubleVar(value=1.0)
        self.sc_speed = ttk.Scale(ctr, from_=0.5, to=2.0, orient="horizontal", length=140,
                                  variable=self.speed_var, command=self._on_speed)
        self.sc_speed.pack(side="left", padx=6)
        self.lbl_speed = ttk.Label(ctr, text="1.00x", style="Muted.TLabel", width=6)
        self.lbl_speed.pack(side="left")

        # 文本库
        gtext = ttk.LabelFrame(right, text=" 测试文本库（中文 / 英文 EN· / 中英混合 / 自定义 ）", padding=8)
        gtext.pack(fill="x", pady=(10, 0))
        body = ttk.Frame(gtext)
        body.pack(fill="x")
        body.columnconfigure(0, minsize=122)
        body.columnconfigure(1, minsize=230)
        body.columnconfigure(2, weight=1)

        cat_wrap = ttk.Frame(body)
        cat_wrap.grid(row=0, column=0, sticky="nsew", padx=(0, 6))
        self.lb_cat = tk.Listbox(cat_wrap, height=11, exportselection=False, activestyle="none",
                                 font=self.f_base, bd=0, highlightthickness=1,
                                 highlightbackground="#e5e7eb", width=24)
        for c in texts.CATEGORIES:
            self.lb_cat.insert("end", c)
        cat_sb = ttk.Scrollbar(cat_wrap, orient="vertical", command=self.lb_cat.yview)
        self.lb_cat.configure(yscrollcommand=cat_sb.set)
        self.lb_cat.pack(side="left", fill="both", expand=True)
        cat_sb.pack(side="right", fill="y")
        self.lb_cat.bind("<<ListboxSelect>>", self._on_cat)

        self.lb_item = tk.Listbox(body, height=11, exportselection=False, activestyle="none",
                                  font=self.f_base, bd=0, highlightthickness=1,
                                  highlightbackground="#e5e7eb")
        self.lb_item.grid(row=0, column=1, sticky="nsew", padx=(0, 6))
        self.lb_item.bind("<<ListboxSelect>>", self._on_item)

        ed = ttk.Frame(body)
        ed.grid(row=0, column=2, sticky="nsew")
        self.editor = tk.Text(ed, height=11, wrap="word", font=self.f_base, bd=0,
                              highlightthickness=1, highlightbackground="#e5e7eb", padx=8, pady=6)
        sc = ttk.Scrollbar(ed, orient="vertical", command=self.editor.yview)
        self.editor.configure(yscrollcommand=sc.set)
        self.editor.pack(side="left", fill="both", expand=True)
        sc.pack(side="right", fill="y")
        self.lbl_count = ttk.Label(gtext, text="", style="Muted.TLabel")
        self.lbl_count.pack(anchor="e", pady=(3, 0))
        self.lbl_oov = ttk.Label(gtext, text="", style="Muted.TLabel", wraplength=700)
        self.lbl_oov.pack(anchor="w")
        self.editor.tag_configure("oov_drop", background="#ffd5d5", foreground="#b91c1c")
        self.editor.tag_configure("oov_weak", background="#ffe8bf", foreground="#92400e")
        self.editor.bind("<KeyRelease>", self._on_editor_key)

        trow = ttk.Frame(gtext)
        trow.pack(fill="x", pady=(2, 0))
        ttk.Button(trow, text="保存为自定义文本", command=self._save_editor_text).pack(side="left")
        ttk.Button(trow, text="删除选中的自定义文本", command=self._delete_custom_text).pack(side="left", padx=8)
        ttk.Label(trow, text="文本可随时改：改完直接试听，想留下来就保存",
                  style="Muted.TLabel").pack(side="right")

        # 操作
        act = ttk.Frame(right)
        act.pack(fill="x", pady=(10, 6))
        self.btn_test = ttk.Button(act, text="▶  试听当前模型", style="Accent.TButton",
                                   command=self._test_current)
        self.btn_test.pack(side="left")
        self.btn_batch = ttk.Button(act, text="全部对比", width=9, command=self._test_all)
        self.btn_batch.pack(side="left", padx=8)
        ttk.Button(act, text="播放选中录音", width=13, command=self._play_selected).pack(side="left")
        self.btn_stop = ttk.Button(act, text="■ 停止", width=7, command=self._stop_all)
        self.btn_stop.pack(side="left", padx=8)
        ttk.Button(act, text="评分", width=6, command=self._rate_selected).pack(side="left")
        ttk.Label(act, text="修复模型文件 / 声卡自检 在顶部工具栏", style="Muted.TLabel").pack(side="right")

        # 波形
        self.canvas = tk.Canvas(right, height=86, bg="#0f172a", highlightthickness=0)
        self.canvas.pack(fill="x")
        self.canvas.bind("<Configure>", lambda e: self._draw_wave())
        self.lbl_wave = ttk.Label(right, text="合成完成后这里显示波形", style="Muted.TLabel")
        self.lbl_wave.pack(anchor="w", pady=(2, 4))

        # 结果
        gres = ttk.LabelFrame(right, text=" 听感记录（双击行即可重播） ", padding=8)
        gres.pack(fill="both", expand=True)
        cols = ("time", "model", "title", "dur", "gen", "rtf", "score")
        wrap = ttk.Frame(gres)
        wrap.pack(fill="both", expand=True)
        self.tree_res = ttk.Treeview(wrap, columns=cols, show="headings", selectmode="browse")
        for col, txt, w, anchor in (("time", "时间", 70, "center"), ("model", "模型", 190, "w"),
                                    ("title", "文本", 170, "w"), ("dur", "时长", 70, "e"),
                                    ("gen", "合成耗时", 80, "e"), ("rtf", "RTF", 60, "e"),
                                    ("score", "评分", 60, "center")):
            self.tree_res.heading(col, text=txt)
            self.tree_res.column(col, width=w, anchor=anchor)
        sb2 = ttk.Scrollbar(wrap, orient="vertical", command=self.tree_res.yview)
        self.tree_res.configure(yscrollcommand=sb2.set)
        self.tree_res.pack(side="left", fill="both", expand=True)
        sb2.pack(side="right", fill="y")
        self.tree_res.bind("<Double-1>", lambda e: self._play_selected())
        self.tree_res.bind("<<TreeviewSelect>>", self._on_result_select)

        # 初始化文本库
        self.lb_cat.selection_set(0)
        self._on_cat(None)

    def _sound_check(self):
        """放一段 880Hz 的滴滴声：听不到就说明是声卡/远程桌面的问题，不是模型的问题。"""
        path = os.path.join(config.outputs_dir(), "_sound_check.wav")
        sr = 44100
        t = np.arange(int(sr * 0.35)) / sr
        tone = 0.35 * np.sin(2 * np.pi * 880 * t)
        gap = np.zeros(int(sr * 0.12))
        wave_data = np.concatenate([tone, gap, tone])
        engine.save_wav(wave_data, sr, path)
        ok = player.play(path)
        info = player.last_info()
        eng = {"mci": "MCI 通道", "winsound": "winsound 通道", "shell": "系统默认播放器"}.get(
            info.get("engine"), "未成功")
        config.log(f"[声卡自检] ok={ok} engine={info.get('engine')} err={info.get('err')} wav={info.get('wav')}")
        if not ok:
            self.after(120, lambda: messagebox.showerror(
                "声卡自检失败",
                f"{player.device_desc()}。\n三种播放通道都没成功：{info.get('err')}\n\n"
                f"请直接双击这个文件测试系统播放器：\n{path}\n\n"
                f"也能点顶部「打开输出」手动播；详细记录见「查看运行日志」。"))
        else:
            def detail():
                messagebox.showinfo(
                    "声卡自检",
                    f"{player.device_desc()}。\n"
                    f"已通过「{eng}」播放 0.8 秒滴滴声（{os.path.basename(path)}）。\n\n"
                    "· 听到两声滴滴：声卡和播放通道正常。若试听仍无声，点顶部/左栏「修复模型文件」补齐模型文件，"
                    "或在听感记录里双击那一行用系统播放器验证 wav。\n"
                    "· 完全听不到：多半是远程桌面/耳机没接好/系统输出设备被禁用，"
                    "先检查任务栏右下角的小喇叭。\n"
                    "· 试听问题排查详情都写在「查看运行日志」里，可直接发回来。")
            self.after(120, detail)
        self.status(("已播放自检音（" + eng + "）：" if ok else "自检失败：") + player.device_desc(),
                    "#15803d" if ok else "#b91c1c")

    def _repair_model(self, name=None):
        """按原仓库校验并补齐缺失文件（解决「下载没下全 → 加载失败 / 没声音」）。"""
        if name:
            m = self.model_map.get(name)
            if not m:
                m = next((x for x in self.models if x["name"] == name), None)
        else:
            sel = self.tree_model.selection()
            if not sel:
                messagebox.showinfo("提示", "先在上面选一个已下载的模型")
                return
            m = self.model_map.get(sel[0])
        if not m:
            return
        if self.busy:
            self.status("正在忙（下载/合成/测评中），等它跑完再点「修复模型文件」", "#b45309")
            return
        self._set_busy(True)
        self.cancel_evt.clear()
        self.progress.configure(value=0)
        self.status(f"正在校验 {m['name']} 的文件完整性…", ACCENT)
        src = (m["spec"].get("source") or "")
        config.log(f"[修复模型文件] 开始：{m['name']} 目录={m['dir']} 来源={src}")

        def work():
            try:
                def cb(done, total):
                    if self.cancel_evt.is_set():
                        raise RuntimeError("已取消")
                    self.q.put(("dl", done, total))
                if (m["spec"].get("type") or "") == "zipvoice":
                    # ZipVoice 来自 GitHub release，不走 HF 校验；只补共享文件（vocos 声码器 + 英文词典）
                    err = downloader.ensure_zipvoice_assets(m["dir"], cb, self.cancel_evt)
                    if err:
                        self.q.put(("repair_done", {"ok": False, "name": m["name"], "repo": "GitHub release",
                                                    "fixed": [], "missing": [], "error": err}))
                    else:
                        self.q.put(("repair_done", {"ok": True, "name": m["name"], "repo": "GitHub release",
                                                    "fixed": ["vocos_24khz.onnx", "lexicon-en-us.txt"],
                                                    "missing": [], "error": ""}))
                    return
                res = downloader.repair_model(m["dir"], cb, self.cancel_evt, src)
                res["name"] = m["name"]
                self.q.put(("repair_done", res))
            except Exception as e:
                self.q.put(("repair_done", {"ok": False, "name": m["name"], "repo": "",
                                            "fixed": [], "missing": [], "error": str(e)}))

        threading.Thread(target=work, daemon=True).start()

    def _save_editor_text(self):
        body = self.editor.get("1.0", "end").strip()
        if not body:
            messagebox.showinfo("提示", "编辑框是空的")
            return
        title = simpledialog.askstring("保存文本", "给这段文本起个名字：", parent=self,
                                       initialvalue=getattr(self, "text_title", "我的文本"))
        if title is None:
            return
        texts.add_user_text(title, body)
        self.lb_cat.selection_clear(0, "end")
        self.lb_cat.selection_set(texts.CATEGORIES.index("自定义"))
        self._on_cat(None)
        self.status(f"已保存：{title}", "#15803d")

    def _delete_custom_text(self):
        if getattr(self, "cat", "") != "自定义":
            self.status("只有「自定义」分类里的文本可以删除")
            return
        idx = self.lb_item.curselection()
        if not idx:
            return
        builtin = len(texts.TEXTS["自定义"])
        if idx[0] < builtin:
            messagebox.showinfo("提示", "内置提示条不能删除")
            return
        if not messagebox.askyesno("确认", "删除这条自定义文本？"):
            return
        texts.remove_user_text(idx[0] - builtin)
        self._on_cat(None)
        self.status("已删除", "#15803d")

    # ---------------- 文本库 ----------------
    def _select_category(self, cat):
        if cat not in texts.CATEGORIES:
            return
        idx = texts.CATEGORIES.index(cat)
        self.lb_cat.selection_clear(0, "end")
        self.lb_cat.selection_set(idx)
        self.lb_cat.see(idx)
        self._on_cat(None)

    def _auto_pick_category(self, lang):
        """选中模型后自动切到与模型语种匹配的文本库：中文→新闻标题，英文→EN·新闻标题，混合→中英混合。"""
        cur = getattr(self, "cat", "")
        if cur == "自定义":
            return
        cur_lang = texts.category_lang(cur) if cur else "zh"
        if lang == "mix":
            if cur_lang == "zh":
                self._select_category(texts.DEFAULT_CATEGORY["mix"])
            return
        if cur_lang != lang:
            self._select_category(texts.DEFAULT_CATEGORY.get(lang, "新闻标题"))

    def _on_cat(self, _):
        idx = self.lb_cat.curselection()
        cat = texts.CATEGORIES[idx[0]] if idx else texts.CATEGORIES[0]
        self.cat = cat
        items = texts.custom_items() if cat == "自定义" else texts.TEXTS.get(cat, [])
        self.lb_item.delete(0, "end")
        for t, _ in items:
            self.lb_item.insert("end", t)
        self._cat_items = items
        if items:
            self.lb_item.selection_set(0)
            self._on_item(None)

    def _on_item(self, _):
        idx = self.lb_item.curselection()
        items = getattr(self, "_cat_items", None) or texts.TEXTS.get(self.cat, [])
        if not idx or not items:
            return
        title, body = items[idx[0]]
        self.text_title = title
        self.editor.delete("1.0", "end")
        self.editor.insert("1.0", body)
        self._update_count()
        self._apply_oov_marks()

    def _update_count(self):
        txt = self.editor.get("1.0", "end").strip()
        self.lbl_count.configure(text=f"{len(txt)} 字")

    def _on_editor_key(self, _):
        self._update_count()
        if getattr(self, "_oov_after", None):
            try:
                self.after_cancel(self._oov_after)
            except Exception:
                pass
        self._oov_after = self.after(450, self._apply_oov_marks)

    def _vocab_of_current(self):
        """按模型缓存词表，避免每次打字都重读 lexicon。"""
        if not self.current:
            return None
        key = (self.current["dir"], self.current_variant)
        cache = getattr(self, "_vocab_cache", None)
        if cache is None:
            cache = self._vocab_cache = {}
        if key not in cache:
            try:
                cache[key] = bench.load_vocab(self.current["dir"], self.current["spec"])
            except Exception:
                cache[key] = {"chars": set(), "bad": set(), "tokens": set()}
        return cache[key]

    def _apply_oov_marks(self, *_):
        """在试听台的原文里把本模型读不了的字直接标色：红=会丢，橙=会读残。"""
        try:
            self.editor.tag_remove("oov_drop", "1.0", "end")
            self.editor.tag_remove("oov_weak", "1.0", "end")
        except Exception:
            return
        if not hasattr(self, "lbl_oov"):
            return
        text = self.editor.get("1.0", "end-1c")
        if not self.current or not text.strip():
            self.lbl_oov.configure(text="")
            return
        vocab = self._vocab_of_current()
        lang = (self.current.get("spec") or {}).get("lang") or (vocab or {}).get("lang") or "zh"
        if not vocab:
            self.lbl_oov.configure(text="")
            return
        if lang == "zh" and not vocab.get("chars"):
            self.lbl_oov.configure(text="")
            return
        if lang == "en" and not (vocab.get("words") or bench.en_dict()):
            self.lbl_oov.configure(text="")
            return
        n, rate, missing, marks = bench.count_oov(vocab, text, lang)
        for m in marks:
            tag = "oov_drop" if m["kind"] == "drop" else "oov_weak"
            self.editor.tag_add(tag, f"1.0+{m['i']}c", f"1.0+{m['i'] + 1}c")
        if n:
            score, grade = bench.gap_score(rate)
            unit = {"en": "词", "mix": "字/词"}.get(lang, "字")
            tip = {"en": "红底=词表里没有这个词，可能读错或跳过",
                   "mix": "红底=会丢字/词，橙底=读音会残"}.get(lang, "红底=会丢字，橙底=读音会残")
            self.lbl_oov.configure(
                text=f"本模型读不全 {n} {unit}：{'、'.join(missing)}（{tip}）"
                     f"　｜　缺口分 {score}（{grade}）")
        else:
            self.lbl_oov.configure(text={
                "zh": "本模型能覆盖这段文本的全部汉字",
                "en": "本模型词表能覆盖这段文本的全部英文单词",
                "mix": "本模型词表能覆盖这段文本的全部汉字与英文单词",
            }.get(lang, "本模型词表能覆盖这段文本的全部字词"))
        # 跨语种提醒：中文模型拿去读英文、或英文模型拿去读中文时，上面的检查口径不适用
        try:
            if lang == "zh" and len([c for c in text if c.isascii() and c.isalpha()]) >= 3:
                self.lbl_oov.configure(text=self.lbl_oov.cget("text") +
                                       "　⚠ 当前是纯中文模型：模型的英文能力不在本词表检查范围内，英文可能读不准或不读")
            elif lang == "en" and any("\u4e00" <= c <= "\u9fff" for c in text):
                self.lbl_oov.configure(text=self.lbl_oov.cget("text") +
                                       "　⚠ 当前是英文模型：汉字不在英文词表检查范围内，中文可能读不准")
        except Exception:
            pass

    def _current_text(self) -> tuple:
        txt = self.editor.get("1.0", "end").strip()
        return getattr(self, "text_title", "自定义文本"), txt

    # ---------------- 模型 ----------------
    def _refresh_models(self, select_name=None):
        self.models = []
        self.model_map = {}
        self._vocab_cache = {}
        if os.path.isdir(config.models_dir()):
            for name in sorted(os.listdir(config.models_dir())):
                d = os.path.join(config.models_dir(), name)
                if not os.path.isdir(d) or name.startswith("_"):
                    continue
                try:
                    spec = detect.detect(d)
                except Exception:
                    continue
                if not spec["variants"] and spec["type"] == "unknown":
                    continue
                spec["source"] = downloader._load_sources().get(name, "")
                self.models.append({"name": name, "dir": d, "spec": spec,
                                    "size": spec["total_bytes"]})
        self.tree_model.delete(*self.tree_model.get_children())
        for m in self.models:
            self.model_map[m["name"]] = m
            lang = m["spec"].get("lang") or "zh"
            m["lang"] = lang
            tag = ("lang-" + lang,) if lang in ("en", "mix") else ()
            self.tree_model.insert("", "end", iid=m["name"], tags=tag, values=(
                m["name"], catalog.LANG_LABEL.get(lang, "中文"),
                detect.ENGINE_LABEL.get(m["spec"]["type"], "?"),
                detect.human_size(m["size"])))
        if select_name and select_name in self.model_map:
            self.tree_model.selection_set(select_name)
            self._on_model_select(None)
            self.tree_model.see(select_name)
        n_zh = sum(1 for m in self.models if (m["spec"].get("lang") or "zh") == "zh")
        self._refresh_tb_hint(n_zh)
        try:
            self._refresh_bench_models()
        except Exception:
            pass
        try:
            self._refresh_rank()
        except Exception:
            pass
        try:
            self._refresh_rank_en()
        except Exception:
            pass
        # v1.6.0：已下载 / 已内置标识 + 克隆页签同步刷新
        for fn in (self._refresh_preset_status, self._refresh_catalog_status,
                   self._refresh_clone_models, self._refresh_clone_catalog, self._refresh_clone_rank,
                   self._refresh_emo_models):
            try:
                fn()
            except Exception:
                pass

    def _dir_downloaded(self, dir_name: str) -> bool:
        """本地 models/<dir_name> 是否已经是可用的模型（用于「✅已下载」标识）。"""
        d = os.path.join(config.models_dir(), dir_name)
        if not dir_name or not os.path.isdir(d):
            return False
        try:
            spec = detect.detect(d)
            return bool(spec.get("variants")) and spec.get("type") != "unknown"
        except Exception:
            return False

    def _preset_status(self, repo: str) -> str:
        try:
            name = downloader.source_name(repo)
        except Exception:
            try:
                name = downloader.dir_from_repo(repo)
            except Exception:
                name = ""
        return "✅已下载" if self._dir_downloaded(name) else "—"

    def _refresh_preset_status(self):
        if not hasattr(self, "tree_preset"):
            return
        for p in presets.PRESETS:
            iid = p[1]
            try:
                if self.tree_preset.exists(iid):
                    st = self._preset_status(iid)
                    self.tree_preset.set(iid, "status", st)
            except Exception:
                pass

    def _entry_status(self, e: dict) -> str:
        """档案/目录里的「✅已下载 / —」标识。"""
        try:
            if e.get("id", "").startswith("hf-"):
                name = downloader.source_name(e["repo"])
            else:
                name = downloader.sanitize(e["repo"].split("/")[-1])
            if self._dir_downloaded(name):
                return "✅已下载"
        except Exception:
            pass
        return "—"

    def _refresh_catalog_status(self):
        for tree, attr in ((getattr(self, "tree_cat", None), None), (getattr(self, "tree_cat_en", None), None)):
            if tree is None:
                continue
            for e in catalog.ALL:
                iid = e["id"]
                try:
                    if tree.exists(iid):
                        tree.set(iid, "status", self._entry_status(e))
                except Exception:
                    pass

    def _refresh_tb_hint(self, n_zh=None):
        try:
            n = len(self.models)
            if n_zh is None:
                n_zh = sum(1 for m in self.models if (m["spec"].get("lang") or "zh") == "zh")
            n_clone = sum(1 for m in self.models if (m["spec"].get("type") in ("zipvoice", "pocket")))
            n_other = max(0, n - n_zh - n_clone)
            tv = int(self.settings.get("threads", 0) or 0)
            th = config.threads_of(self.settings)
            th_txt = f"自动={th}" if tv <= 0 else str(th)
            self.tb_hint.configure(
                text=f"已下载 {n} 个模型（中文 {n_zh} ｜ 英文/混合 {n_other} ｜ 克隆 {n_clone}）｜线程 {th_txt}")
        except Exception:
            pass

    def _on_preset_select(self, _):
        sel = self.tree_preset.selection()
        if not sel:
            return
        for p in presets.PRESETS:
            if p[1] == sel[0]:
                url = self._preset_urls.get(p[1], "") or catalog.url_for_repo(p[1])
                self._preset_url_cur = url
                self.preset_note.configure(
                    text=f"{p[4]}　｜　体积 {p[3]}\n网址：{url}（点这行打开模型页面）")
                try:
                    self.preset_note.configure(cursor="hand2")
                except Exception:
                    pass
                self.src_var.set(p[1])
                break

    def _on_preset_note_click(self, _=None):
        url = getattr(self, "_preset_url_cur", "")
        if url:
            self._open_url(url)

    def _download_preset(self):
        sel = self.tree_preset.selection()
        if not sel:
            messagebox.showinfo("提示", "先在推荐列表里选一个模型")
            return
        self.src_var.set(sel[0])
        self._download()

    def _download(self):
        src = self.src_var.get().strip()
        if not src:
            messagebox.showinfo("提示", "请填写仓库名（如 csukuangfj/vits-zh-hf-fanchen-C）或链接")
            return
        if self.busy:
            return
        # 已存在则直接选用，避免重复下载
        try:
            kind, data = downloader.parse_source(src)
        except Exception as e:
            messagebox.showerror("地址无效", str(e))
            return
        name = downloader.source_name(src)
        dest = os.path.join(config.models_dir(), name)
        if os.path.isdir(dest) and detect.detect(dest)["variants"]:
            self.status(f"模型已存在：{name}，直接选用", ACCENT)
            self._refresh_models(name)
            return

        endpoint = self.endpoint_var.get().strip() or config.PRESET_ENDPOINTS[0]
        self.settings["endpoint"] = endpoint
        self.settings["last_source"] = src
        config.save_settings(self.settings)

        self._set_busy(True)
        self.cancel_evt.clear()
        self.progress.configure(value=0)
        self.status(f"开始获取：{src}", ACCENT)
        self.dl_status.configure(text="")

        def work():
            try:
                def cb(done, total):
                    if self.cancel_evt.is_set():
                        raise RuntimeError("已取消")
                    self.q.put(("dl", done, total))
                d, spec = downloader.fetch(src, endpoint, cb, self.cancel_evt)
                self.q.put(("dl_done", d, spec, name))
            except Exception as e:
                self.q.put(("dl_err", str(e)))

        threading.Thread(target=work, daemon=True).start()

    def _on_model_select(self, _):
        sel = self.tree_model.selection()
        if not sel:
            return
        m = self.model_map.get(sel[0])
        if not m:
            return
        self.current = m
        spec = m["spec"]
        lang = spec.get("lang") or "zh"
        self._auto_pick_category(lang)
        self.settings["last_model"] = m["name"]
        config.save_settings(self.settings)
        self.lbl_model.configure(text=m["name"])
        parts = [f"语言 {catalog.LANG_LABEL.get(lang, '中文')}",
                 detect.ENGINE_LABEL.get(spec["type"], "?"),
                 f"体积 {detect.human_size(m['size'])}",
                 f"ONNX {len(spec['variants'])} 个变体"]
        env = envs.of_runtime(self._env_id_of(m["name"]), bool(spec.get("variants")))
        parts.insert(0, f"环境 {env['label']}")
        self.lbl_meta.configure(text=" · ".join(parts) + f"　｜　{spec.get('source', '本地目录')}")

        labels = []
        for v in spec["variants"]:
            labels.append(f"{detect.variant_label(m['dir'], v)}  ·  {os.path.basename(v)}")
        self.cb_variant.configure(values=labels)
        if labels:
            self.cb_variant.current(0)
            self.current_variant = spec["variants"][0]
        else:
            self.variant_var.set("")
            self.current_variant = ""
        self.sid_max = 0
        self.sp_sid.configure(to=0)
        self.sid_var.set(0)
        self.lbl_meta.configure(text=" · ".join(parts) + "　｜　正在读取模型信息…")
        self._load_info_async()

    def _env_id_of(self, name: str) -> str:
        """按目录名反查档案 id，找不到就按引擎给一个默认判定。"""
        for e in catalog.ALL:
            if not e["repo"].startswith(("http", "gh-")) and "#" in e["repo"] and downloader.dir_from_repo(e["repo"]) == name:
                return e["id"]
            if e["repo"].split("#")[0].split("/")[-1] == name or e["repo"] == name or e["name"] == name:
                return e["id"]
        return ""

    def _on_variant(self, _):
        if not self.current:
            return
        idx = self.cb_variant.current()
        if idx < 0 or idx >= len(self.current["spec"]["variants"]):
            return
        self.current_variant = self.current["spec"]["variants"][idx]
        self.sid_var.set(0)
        self.sid_max = 0
        self.sp_sid.configure(to=0)
        self._load_info_async()

    def _load_info_async(self):
        if not self.current or not self.current_variant:
            return
        m, v = self.current, self.current_variant
        mid = m["name"]

        def work():
            try:
                spec = dict(m["spec"])
                if spec["type"] == "matcha" and not spec.get("vocoder"):
                    self.q.put(("status", "正在准备 Matcha 声码器（约 54 MB，仅第一次）…"))
                err = engine.ensure_ready(m["dir"], spec)
                if err:
                    self.q.put(("load_err", err, mid, v))
                    return
                m["spec"] = spec
                tts = engine.get_tts(m["dir"], spec, v, config.threads_of(self.settings))
                # 带上模型名与变体：快速切换模型时，迟到的旧消息会被界面丢弃，不会串台
                self.q.put(("loaded", tts.sample_rate, tts.num_speakers, mid, v))
            except Exception as e:
                self.q.put(("load_err", str(e), mid, v))

        threading.Thread(target=work, daemon=True).start()

    def _remove_model(self):
        sel = self.tree_model.selection()
        if not sel:
            return
        name = sel[0]
        d = os.path.join(config.models_dir(), name)
        if not messagebox.askyesno("确认", f"要删除模型文件夹吗？\n{d}\n（只删除本软件下载的模型）"):
            return
        try:
            import shutil
            shutil.rmtree(d)
        except Exception as e:
            messagebox.showerror("删除失败", str(e))
            return
        self.status(f"已删除 {name}")
        self._refresh_models()

    def _random_speaker(self):
        if self.sid_max <= 0:
            self.status("当前模型是单说话人，或模型还没加载完")
            return
        self.sid_var.set(random.randint(0, self.sid_max))

    def _on_speed(self, _):
        self.lbl_speed.configure(text=f"{float(self.speed_var.get()):.2f}x")

    # ---------------- 试听 ----------------
    def _test_current(self):
        if self.busy:
            self.status("正在忙（下载/合成/测评中），等它跑完再点「试听当前模型」", "#b45309")
            return
        if not self.current:
            messagebox.showinfo("提示", "先在左栏选一个模型，或下载一个推荐模型")
            return
        title, txt = self._current_text()
        if not txt:
            messagebox.showinfo("提示", "文本是空的")
            return
        config.log(f"[试听] 模型={self.current['name']} 变体={self.current_variant or '默认'} 文本={title}（{len(txt)}字）")
        self._run_synth([(self.current, title, txt)])

    def _test_all(self):
        if not self.models:
            messagebox.showinfo("提示", "还没有已下载的模型")
            return
        _, txt = self._current_text()
        if not txt:
            messagebox.showinfo("提示", "文本是空的")
            return
        title = getattr(self, "text_title", "自定义文本")
        # 只和「同语种」的模型对比：中文文本不会拿去喂纯英文模型，英文文本也不会喂中文模型；
        # 中英混合模型两种都能读，会一起参与对比。
        cur_lang = (self.current.get("spec") or {}).get("lang") if self.current else None
        if not cur_lang:
            cur_lang = "zh" if getattr(self, "cat", "") == "自定义" else texts.category_lang(getattr(self, "cat", ""))
        pool = [m for m in self.models
                if (m["spec"].get("lang") or "zh") == cur_lang
                or ((m["spec"].get("lang") or "zh") == "mix" and cur_lang in ("zh", "en"))]
        if not pool:
            pool = list(self.models)
        if len(pool) < len(self.models):
            self.status(f"全部对比：只比同语种模型 {len(pool)} 个（共已下载 {len(self.models)} 个）", ACCENT)
        self._run_synth([(m, title, txt) for m in pool])

    def _run_synth(self, tasks):
        if self.busy:
            return
        self._set_busy(True)
        self.cancel_evt.clear()
        self.progress.configure(value=0)
        self.playlist = []
        sid = int(self.sid_var.get())
        speed = float(self.speed_var.get())
        threads = config.threads_of(self.settings)

        def work():
            done_items = []
            for idx, (m, title, txt) in enumerate(tasks, 1):
                if self.cancel_evt.is_set():
                    break
                try:
                    self.q.put(("status", f"({idx}/{len(tasks)}) 加载模型 {m['name']}…"))
                    spec = dict(m["spec"])
                    err = engine.ensure_ready(m["dir"], spec)
                    if err:
                        raise RuntimeError(err)
                    m["spec"] = spec
                    variants = list(spec["variants"])
                    preferred = self.current_variant if m is self.current and self.current_variant \
                        else (variants[0] if variants else "")
                    order = ([preferred] if preferred in variants else []) + \
                            [v for v in variants if v != preferred]
                    # 首选变体（通常是 int8）如果合成出空音频/静音，自动换同目录的下一个变体再试
                    samples = sr = None
                    chosen, dt, errs = "", 0.0, []
                    for vi in order:
                        if self.cancel_evt.is_set():
                            break
                        try:
                            tts = engine.get_tts(m["dir"], spec, vi, threads)
                            if m is self.current:
                                self.q.put(("loaded", tts.sample_rate, tts.num_speakers, m["name"], vi))
                            self.q.put(("status",
                                        f"({idx}/{len(tasks)}) 正在合成 {m['name']}（{os.path.basename(vi)}）…"))
                            t0 = datetime.datetime.now()

                            def cb(p):
                                self.q.put(("progress", p, f"合成中 {int(p * 100)}%"))

                            s2, sr2 = engine.synthesize(tts, txt, sid, speed, cb, self.cancel_evt,
                                                        lang=spec.get("lang") or "zh")
                            dt = (datetime.datetime.now() - t0).total_seconds()
                            if self.cancel_evt.is_set() and len(s2) == 0:
                                raise RuntimeError("已取消")
                            qmsg = engine.synth_quality(s2, sr2)
                            if qmsg:
                                raise RuntimeError(qmsg)
                            samples, sr, chosen = s2, sr2, vi
                            break
                        except Exception as ve:
                            errs.append(f"{os.path.basename(vi) or '默认'}：{ve}")
                            config.log(f"[合成] {m['name']} 变体 {vi} 不可用：{ve}")
                    if samples is None:
                        if self.cancel_evt.is_set():
                            break
                        raise RuntimeError("；".join(errs) if errs else "模型没有可用的 ONNX 变体")
                    if chosen and chosen != (preferred or (variants[0] if variants else "")):
                        config.log(f"[合成] {m['name']} 首选变体没出声，自动改用 {chosen}")
                        self.q.put(("variant_switch", m["name"], chosen))
                    raw_peak = engine.peak_level(samples)
                    samples, gain, _p = engine.boost_loudness(samples)
                    dur = len(samples) / sr
                    stamp = datetime.datetime.now().strftime("%H%M%S")
                    safe = downloader.sanitize(m["name"])
                    path = os.path.join(config.outputs_dir(), f"{safe}_{stamp}.wav")
                    engine.save_wav(samples, sr, path)
                    config.log(f"[合成] {m['name']} · 变体 {os.path.basename(chosen)} · 采样率 {sr} · "
                               f"时长 {dur:.2f}s · 耗时 {dt:.2f}s · 原峰值 {raw_peak:.3f}"
                               + (f" · 自动增益 {gain:.1f}x" if gain > 1.01 else "") + f" → {path}")
                    item = {"path": path, "model": m["name"], "title": title,
                            "dur": dur, "gen": dt, "rtf": dt / max(dur, 0.01),
                            "samples": samples, "sr": sr, "score": "",
                            "variant": os.path.basename(chosen), "peak": raw_peak, "gain": gain,
                            "time": datetime.datetime.now().strftime("%H:%M:%S")}
                    done_items.append(item)
                    self.q.put(("result", item))
                except Exception as e:
                    config.log(f"[合成失败] {m['name']}：{e}")
                    self.q.put(("task_err", f"{m['name']}：{e}"))
            self.q.put(("synth_done", done_items))

        threading.Thread(target=work, daemon=True).start()

    def _stop_all(self):
        self.cancel_evt.set()
        self.playlist = []
        if self._play_after:
            try:
                self.after_cancel(self._play_after)
            except Exception:
                pass
            self._play_after = None
        player.stop()
        config.log("[停止] 用户点了停止/取消")
        self.status("已停止")

    # ---------------- 队列 ----------------
    def _poll_queue(self):
        """定时取后台线程消息。单条消息出错绝不拖死整个循环（以前一抛异常就停止轮询，界面像卡死）。"""
        try:
            while True:
                msg = self.q.get_nowait()
                try:
                    self._handle_msg(msg)
                except Exception:
                    import traceback
                    k = msg[0] if msg else "?"
                    config.log(f"[界面] 处理 {k} 消息出错：\n{traceback.format_exc()}")
                    self.status(f"界面处理消息（{k}）出错，已记入运行日志", "#b91c1c")
                    if k in ("result", "task_err", "synth_done", "load_err", "repair_done",
                             "clone_result", "clone_task_err", "clone_done", "clone_dl_done", "clone_dl_err",
                             "clone_bench_done", "emo_result", "emo_task_err", "emo_done"):
                        try:
                            self._set_busy(False)
                        except Exception:
                            pass
        except queue.Empty:
            pass
        finally:
            try:
                self.after(80, self._poll_queue)
            except Exception:
                pass

    def _handle_msg(self, msg):
        kind = msg[0]
        if kind == "status":
            self.status(msg[1], ACCENT)
        elif kind == "progress":
            self.progress.configure(value=msg[1] * 100)
            self.status(msg[2], ACCENT)
        elif kind == "dl":
            done, total = msg[1], msg[2] or 1
            pct = min(done / total, 1.0) * 100
            self.progress.configure(value=pct)
            self.dl_status.configure(
                text=f"已下载 {done / 1e6:.1f} MB / {total / 1e6:.1f} MB（{pct:.0f}%）")
        elif kind == "dl_done":
            _, d, spec, name = msg
            self._set_busy(False)
            self.progress.configure(value=100 if spec["variants"] else 0)
            if not spec["variants"]:
                self.status("下载完成，但没有找到可运行的 ONNX 权重", "#b45309")
                messagebox.showwarning("无法识别",
                                       "这个仓库里没有可直接运行的 ONNX 模型。\n"
                                       "请换一个带 .onnx 权重的仓库（推荐列表里的都可以），"
                                       "或输入模型压缩包直链。")
            else:
                self.status(f"下载完成：{name}（{detect.ENGINE_LABEL.get(spec['type'])}）", "#15803d")
                self.dl_status.configure(text="")
                self._refresh_models(name)
                for fn in (lambda: self._refresh_rank(), lambda: self._refresh_rank_en()):
                    try:
                        fn()
                    except Exception:
                        pass
                probe = engine.check_files(d, spec)
                if probe["required"] or probe["degraded"]:
                    bad = probe["required"] + probe["degraded"]
                    self.status(f"下载后发现 {len(bad)} 个文件不完整，正在自动补下…", "#b45309")
                    self._repair_model(name=name)
        elif kind == "dl_err":
            self._set_busy(False)
            self.progress.configure(value=0)
            if self.cancel_evt.is_set() or "取消" in msg[1]:
                self.status("已取消下载", "#6b7280")
                return
            self.status(f"下载失败：{msg[1]}", "#b91c1c")
            hint = ""
            if "huggingface.co" in self.endpoint_var.get():
                hint = "\n\n国内直连 huggingface.co 常被墙，建议把下载源切换为 https://hf-mirror.com。"
            messagebox.showerror("下载失败", msg[1] + hint)
        elif kind == "loaded":
            sr, n = msg[1], msg[2]
            mid = msg[3] if len(msg) > 3 else ""
            var = msg[4] if len(msg) > 4 else ""
            # 迟到的旧消息（已经切到别的模型/变体了）直接丢弃，避免采样率/说话人数串台
            if mid and (not self.current or self.current["name"] != mid
                        or (var and var != self.current_variant)):
                return
            self.sid_max = max(0, n - 1)
            self.sp_sid.configure(to=max(0, n - 1))
            base = self.lbl_meta.cget("text").split("　｜　")[0]
            self.lbl_meta.configure(text=f"{base}　｜　采样率 {sr} Hz　｜　说话人 {n if n else 1} 个")
            if self.current:
                self._apply_oov_marks()
                warn = engine.last_warning(self.current["dir"])
                if warn:
                    self.status("⚠ " + warn, "#b45309")
        elif kind == "repair_done":
            res = msg[1]
            self._set_busy(False)
            self.progress.configure(value=100 if res.get("ok") else 0)
            name = res.get("name", "")
            if res.get("ok"):
                self.status(f"{name} 已校验补齐（{len(res.get('fixed', []))} 个文件）", "#15803d")
                config.log(f"[修复模型文件] 完成：{name} 仓库={res.get('repo')} 补齐={res.get('fixed')}")
                self._vocab_cache = {}
                engine.invalidate(os.path.join(config.models_dir(), name))
                self._refresh_models(name)
                self._load_info_async()
                messagebox.showinfo("修复完成",
                                    f"已从 {res.get('repo')} 补齐 {len(res.get('fixed', []))} 个文件，"
                                    "现在再点顶部「▶ 试听当前模型」即可。")
            else:
                self.status(f"修复未完成：{res.get('error')}", "#b91c1c")
                config.log(f"[修复模型文件] 未完成：{name} 错误={res.get('error')} 缺失={res.get('missing')}")
                miss = "、".join(res.get("missing", [])[:6])
                messagebox.showwarning(
                    "修复未完成",
                    f"{res.get('error')}\n{('仍缺：' + miss) if miss else ''}\n"
                    "可在「镜像与加速」页测速换源后重试，或改用推荐列表里的其它模型。")
        elif kind == "load_err":
            self._set_busy(False)
            mid = msg[2] if len(msg) > 2 else ""
            if mid and (not self.current or self.current["name"] != mid):
                return
            self.lbl_meta.configure(text=f"模型加载失败：{msg[1]}")
            self.status(f"加载失败：{msg[1]}", "#b91c1c")
            if messagebox.askyesno("模型加载失败", msg[1] + "\n\n现在自动校验并补齐缺失文件吗？"):
                self._repair_model()
        elif kind == "result":
            self._add_result(msg[1])
        elif kind == "task_err":
            self._synth_errs = getattr(self, "_synth_errs", [])
            self._synth_errs.append(msg[1])
            self.status(msg[1], "#b91c1c")
        elif kind == "synth_done":
            cancelled = self.cancel_evt.is_set()      # 先记下来：_set_busy(False) 会清掉 cancel 标志
            self._set_busy(False)
            self.progress.configure(value=100)
            items = msg[1]
            errs = getattr(self, "_synth_errs", [])
            self._synth_errs = []
            if cancelled:
                # 用户点了停止/取消：不自动播放已经合成好的那几条，避免“点了停还在响”
                if items:
                    self.status(f"已停止（已完成 {len(items)} 条，未自动播放；可在听感记录里点选重播）", "#6b7280")
                else:
                    self.status("已停止", "#6b7280")
                return
            if items:
                self.status(f"完成 {len(items)} 条，开始播放", "#15803d")
                self._start_playlist(items)
            elif not self.cancel_evt.is_set():
                self.status("没有生成音频" if not errs else errs[0], "#b45309")
                if errs:
                    messagebox.showerror(
                        "试听失败",
                        "\n\n".join(errs[:3]) +
                        "\n\n排查顺序：① 点顶部工具栏（或左栏）的「修复模型文件」补齐缺失文件；"
                        "② 点顶部「声卡自检」确认系统和耳机能出声；"
                        "③ 点「查看运行日志」把日志发给作者。")
        elif kind == "mirror_speed":
            self._mirror_apply_speed(msg[1], msg[2])
        elif kind == "mirror_done":
            self._testing_mirror = False
            self.status("测速完成：绿色为可用，挑速度最快的镜像「设为下载源」", "#15803d")
        elif kind == "bench_status":
            self.status(msg[1], ACCENT)
        elif kind == "blind_ready":
            dlg, paths, err = msg[1], msg[2], msg[3]
            if self.blind is dlg:
                dlg.on_ready(paths, err)
        elif kind == "bench_result":
            self._load_bench_table()
            self._refresh_rank()
            try:
                self._refresh_rank_en()
            except Exception:
                pass
        elif kind == "bench_err":
            self.status(msg[1], "#b91c1c")
        elif kind == "bench_done":
            self._set_busy(False)
            self.progress.configure(value=100)
            self._load_bench_table()
            self._refresh_rank()
            try:
                self._refresh_rank_en()
            except Exception:
                pass
            if not self.cancel_evt.is_set():
                self.status("测评完成，结果已入库；可在「排行榜」查看综合分", "#15803d")
        elif kind == "variant_switch":
            name, v = msg[1], msg[2]
            if self.current and self.current["name"] == name:
                self.current_variant = v
                try:
                    vs = self.current["spec"]["variants"]
                    if v in vs:
                        self.cb_variant.current(vs.index(v))
                except Exception:
                    pass
                self.status(f"{name}：首选模型文件没出声，已自动改用 {os.path.basename(v)} 继续合成", "#b45309")
        # ---- v1.6.0 克隆页签消息 ----
        elif kind == "clone_status":
            self.status(msg[1], ACCENT)
            try:
                self.clone_status_lbl.configure(text=msg[1])
            except Exception:
                pass
        elif kind == "clone_dl_status":
            try:
                self.clone_dl_status.configure(text=msg[1])
            except Exception:
                pass
        elif kind == "clone_dl_done":
            _, name, eid, dest, display = msg
            self._set_busy(False)
            self.progress.configure(value=100)
            self.status(f"克隆模型下载完成：{display}（✅已下载）", "#15803d")
            config.log(f"[克隆下载] 完成：{name} → {dest}")
            try:
                self.clone_dl_status.configure(text=f"✅已下载：{display}（{dest}）")
            except Exception:
                pass
            self._clone_vocab_cache = {}
            try:
                self._refresh_models(name)
            except Exception:
                pass
            for fn in (self._refresh_clone_catalog, self._refresh_clone_rank):
                try:
                    fn()
                except Exception:
                    pass
            self.clone_nb.select(0)
            self._select_clone_model_by_name(name)
            messagebox.showinfo(
                "下载完成",
                f"{display} 已下载完成（✅已下载）。\n\n已自动选到「克隆试听」：\n"
                "· 参考音：内置 16 段可直接用（含 12 段中英情绪参考音），也可导入 WAV / MP3 / FLAC 或现场录音；\n"
                "· ZipVoice 需要参考文本与参考音逐字对应；Pocket TTS 不需要文本；\n"
                "· 选好克隆文本后点「▶ 试听克隆（当前模型 + 当前参考音）」。")
        elif kind == "clone_dl_err":
            self._set_busy(False)
            self.progress.configure(value=0)
            if self.cancel_evt.is_set() or "取消" in msg[1]:
                self.status("已取消克隆模型下载", "#6b7280")
                return
            self.status(f"克隆模型下载失败：{msg[1]}", "#b91c1c")
            try:
                self.clone_dl_status.configure(text=f"下载失败：{msg[1]}")
            except Exception:
                pass
            messagebox.showerror("下载失败", msg[1] + "\n\n可在「镜像与加速」页测速换源后重试。")
        elif kind == "clone_result":
            self._add_clone_result(msg[1])
        elif kind == "clone_task_err":
            self._clone_errs = getattr(self, "_clone_errs", [])
            self._clone_errs.append(msg[1])
            self.status(msg[1], "#b91c1c")
            try:
                self.clone_status_lbl.configure(text=msg[1][:90])
            except Exception:
                pass
        elif kind == "clone_done":
            cancelled = self.cancel_evt.is_set()
            self._set_busy(False)
            items = msg[1] or []
            self.progress.configure(value=100 if items else 0)
            errs = getattr(self, "_clone_errs", [])
            self._clone_errs = []
            if cancelled:
                self.status("已停止" + (f"（已完成 {len(items)} 条，未自动播放）" if items else ""), "#6b7280")
                try:
                    self.clone_status_lbl.configure(text="已停止")
                except Exception:
                    pass
                return
            if items:
                it = items[0]
                self.status(f"克隆合成完成：{it['dur']:.1f} 秒，RTF {it['rtf']:.2f}，"
                            f"音色相似(近似) {it['sim']:.1f}，开始播放", "#15803d")
                try:
                    self.clone_status_lbl.configure(
                        text=f"完成：{it['dur']:.1f}s · RTF {it['rtf']:.2f} · 音色相似(近似) {it['sim']:.1f}")
                except Exception:
                    pass
                if not player.play(it["path"]):
                    messagebox.showerror(
                        "播放失败",
                        f"音频已经合成好了，但播放失败：{player.last_info().get('err', '')}\n\n"
                        f"文件保存在：\n{it['path']}\n双击它可用系统播放器听；也可点顶部「声卡自检」。")
            else:
                self.status("克隆合成没有生成音频" if not errs else errs[0], "#b45309")
                try:
                    self.clone_status_lbl.configure(text="未生成音频")
                except Exception:
                    pass
                if errs:
                    messagebox.showerror(
                        "克隆试听失败",
                        "\n\n".join(errs[:3]) +
                        "\n\n排查顺序：① 到「参考音库」确认参考文本与音频逐字对应；"
                        "② 点顶部「修复模型文件」补齐 ZipVoice 的共享声码器 / 英文词典；"
                        "③ 点顶部「声卡自检」确认能出声；④ 点「查看运行日志」把日志发给作者。")
        elif kind == "clone_bench_done":
            _, key, name, res = msg
            self._set_busy(False)
            if isinstance(res, dict) and res.get("ok"):
                clone_rank.save_result(key, res)
                self.progress.configure(value=100)
                sc = clone_rank.score_row(res, 1500.0, 100.0)
                self.status(f"克隆实测完成：{name} · 综合分 {sc}（RTF {res.get('rtf_avg')}，"
                            f"音色相似(近似) {res.get('sim_avg')}，缺口分 {res.get('oov_score')}）", "#15803d")
                try:
                    self._refresh_clone_rank()
                    self._refresh_clone_catalog()
                except Exception:
                    pass
                messagebox.showinfo(
                    "克隆实测完成",
                    f"{name} 实测完成，已写入克隆实测榜：\n\n综合分：{sc}\nRTF 平均：{res.get('rtf_avg')}\n"
                    f"音色相似(近似)：{res.get('sim_avg')}\n缺口分：{res.get('oov_score')}\n"
                    f"首字延迟：{res.get('ttfa_ms')} ms\n稳定抖动：{(res.get('stability') or 0) * 100:.2f}%")
            else:
                self.progress.configure(value=0)
                err = (res or {}).get("error", "未知错误") if isinstance(res, dict) else str(res)
                if self.cancel_evt.is_set() or "取消" in str(err):
                    self.status("已取消克隆实测", "#6b7280")
                    return
                self.status(f"克隆实测失败：{err}", "#b91c1c")
                messagebox.showerror("克隆实测失败", str(err))
        # ---- v1.7.0 情绪 / 台词页签消息 ----
        elif kind == "emo_status":
            self.status(msg[1], ACCENT)
            try:
                self.emo_status_lbl.configure(text=msg[1])
            except Exception:
                pass
        elif kind == "emo_result":
            self._add_emo_result(msg[1])
        elif kind == "pack_check":
            self._on_pack_check(msg[1], bool(msg[2]), msg[3] if len(msg) > 3 else "")
        elif kind == "pack_bench":
            self._refresh_packs()
        elif kind == "emo_task_err":
            self._emo_errs = getattr(self, "_emo_errs", [])
            self._emo_errs.append(msg[1])
            self.status(msg[1], "#b91c1c")
            try:
                self.emo_status_lbl.configure(text=msg[1][:90])
            except Exception:
                pass
        elif kind == "emo_done":
            cancelled = self.cancel_evt.is_set()
            self._set_busy(False)
            items = msg[1] or []
            self.progress.configure(value=100 if items else 0)
            errs = getattr(self, "_emo_errs", [])
            self._emo_errs = []
            if cancelled:
                self.status("已停止" + (f"（已完成 {len(items)} 条，未自动播放）" if items else ""), "#6b7280")
                try:
                    self.emo_status_lbl.configure(text="已停止")
                except Exception:
                    pass
                return
            if items:
                first = items[0]
                self.status(f"情绪合成完成（{len(items)} 条）：{first['dur']:.1f} 秒，RTF {first['rtf']:.2f}，开始播放",
                            "#15803d")
                try:
                    self.emo_status_lbl.configure(
                        text=f"完成 {len(items)} 条：{first['dur']:.1f}s · RTF {first['rtf']:.2f} · {first['title']}")
                except Exception:
                    pass
                self._start_playlist(items)
            else:
                self.status("情绪合成没有生成音频" if not errs else errs[0], "#b45309")
                try:
                    self.emo_status_lbl.configure(text="未生成音频")
                except Exception:
                    pass
                if errs:
                    messagebox.showerror(
                        "情绪试听失败",
                        "\n\n".join(errs[:3]) +
                        "\n\n排查顺序：① 换一个已下载的模型再试；② 点顶部「修复模型文件」补齐缺失文件；"
                        "③ 若选的是 ZipVoice，到「参考音库」确认参考文本与音频逐字对应；"
                        "④ 点顶部「声卡自检」确认能出声；⑤ 点「查看运行日志」把日志发给作者。")

    # ---------------- 结果与播放 ----------------
    def _add_result(self, item):
        iid = f"r{len(self.results) + 1}"
        self.results[iid] = item
        self.tree_res.insert("", "end", iid=iid, values=(
            item["time"], item["model"], item["title"],
            f"{item['dur']:.2f}s", f"{item['gen']:.2f}s", f"{item['rtf']:.2f}", ""))
        self.tree_res.selection_set(iid)
        self.tree_res.see(iid)
        self._last_wave = (item["samples"], item["sr"])
        self._draw_wave()
        extra = f" · 变体 {item['variant']}" if item.get("variant") else ""
        if item.get("gain", 1.0) > 1.01:
            extra += f" · 已自动放大 {item['gain']:.1f} 倍（原峰值 {item.get('peak', 0):.3f}）"
        self.lbl_wave.configure(
            text=f"{item['model']} · {item['title']} · {item['dur']:.1f} 秒{extra} · 文件 {item['path']}")

    def _selected_result(self):
        sel = self.tree_res.selection()
        if not sel:
            return None, None
        iid = sel[0]
        return iid, self.results.get(iid)

    def _on_result_select(self, _):
        _, item = self._selected_result()
        if item:
            self._last_wave = (item["samples"], item["sr"])
            self._draw_wave()

    def _start_playlist(self, items):
        self.playlist = list(items)
        self.status(f"正在播放 1/{len(self.playlist)}：{self.playlist[0]['model']}", ACCENT)
        self._play_next()

    def _play_next(self):
        if not self.playlist:
            self.status("播放结束")
            return
        item = self.playlist.pop(0)
        if not player.exists(item["path"]):
            self.status(f"音频文件不见了：{item['path']}", "#b91c1c")
            self._play_next()
            return
        ok = player.play(item["path"])
        info = player.last_info()
        eng = {"mci": "MCI", "winsound": "winsound", "shell": "系统播放器"}.get(
            info.get("engine"), info.get("engine") or "?")
        if ok:
            self.status(f"正在播放（{eng}）：{item['model']} · {item['title']} · {item['dur']:.1f} 秒", ACCENT)
            config.log(f"[播放] 成功 通道={info.get('engine')} wav={info.get('wav')} 文件={item['path']}")
        else:
            config.log(f"[播放] 全部通道失败 {info}")
            self.status("播放失败：所有播放通道都没成功，详情见运行日志", "#b91c1c")
            messagebox.showerror(
                "播放失败",
                f"三种播放方式都没能播出来：\n{info.get('err')}\n\n"
                f"音频其实已经合成好了，保存在：\n{item['path']}\n"
                "双击这个文件就能用系统播放器听。\n"
                f"详细记录见：{config.log_path()}")
        self._play_after = self.after(max(500, int(item["dur"] * 1000) + 350), self._play_next)

    def _play_selected(self):
        _, item = self._selected_result()
        if not item:
            messagebox.showinfo("提示", "先在听感记录里选一条")
            return
        self.playlist = []
        if self._play_after:
            try:
                self.after_cancel(self._play_after)
            except Exception:
                pass
            self._play_after = None
        ok = player.play(item["path"])
        info = player.last_info()
        eng = {"mci": "MCI", "winsound": "winsound", "shell": "系统播放器"}.get(
            info.get("engine"), info.get("engine") or "?")
        config.log(f"[重播] ok={ok} 通道={info.get('engine')} 文件={item['path']} err={info.get('err')}")
        if ok:
            self.status(f"重播（{eng}）：{item['model']} · {item['title']}", ACCENT)
        else:
            self.status("播放失败：所有播放通道都没成功，详情见运行日志", "#b91c1c")
            messagebox.showerror("播放失败", f"{info.get('err')}\n\n可以直接双击音频文件听：\n{item['path']}")

    def _draw_wave(self):
        c = self.canvas
        c.delete("all")
        if not self._last_wave:
            return
        samples, sr = self._last_wave
        w = max(c.winfo_width(), 400)
        h = max(c.winfo_height(), 80)
        c.create_line(0, h / 2, w, h / 2, fill="#1f2937")
        pts = engine.waveform_points(samples, width=w, height=h)
        if len(pts) >= 4:
            c.create_line(*pts, fill="#60a5fa", width=1)

    # ---------------- 模型档案 --------------
    def _build_catalog(self, tab):
        head = ttk.Frame(tab)
        head.pack(fill="x", padx=12, pady=(10, 6))
        ttk.Label(head, text="模型档案（中文）：体积 · 底座 · 采样率 · 三端部署 · 商用许可 · 星标 · 定位",
                  style="Title.TLabel").pack(anchor="w")
        ttk.Label(head, text="这里只列中文朗读模型；英文 / 中英混合模型请到「英文 / 混合」页签。"
                             "下载过的模型会显示实测参数量与 RTF；HF 模型可直接下载到试听台。"
                             "【环境要求：开箱即用=试听台能直接听；需转 ONNX / 需显卡环境=试听台听不了，仅作档案参考】",
                  style="Muted.TLabel", wraplength=1250).pack(anchor="w")
        self.lnk_support_zh = tk.Label(head, text="❓ 试听台只支持哪类技术模型？哪些听不了？点这里看支持范围说明",
                                       fg=ACCENT, bg=BG, font=self.f_small, cursor="hand2", anchor="w")
        self.lnk_support_zh.pack(anchor="w")
        self.lnk_support_zh.bind("<Button-1>", self._show_support_scope)

        cols = ("name", "status", "engine", "env", "backbone", "size", "sr", "spk", "deploy", "lic", "stars", "url")
        wrap = ttk.Frame(tab)
        wrap.pack(fill="both", expand=True, padx=12)
        self.tree_cat = ttk.Treeview(wrap, columns=cols, show="headings", selectmode="browse")
        for col, txt, w, anchor in (("name", "模型", 150, "w"), ("status", "状态", 70, "center"),
                                    ("engine", "引擎", 90, "w"),
                                    ("env", "环境要求", 86, "center"),
                                    ("backbone", "底座", 158, "w"), ("size", "体积", 108, "w"),
                                    ("sr", "采样率", 68, "center"), ("spk", "音色", 78, "w"),
                                    ("deploy", "三端 EXE/APK/WEB", 118, "center"),
                                    ("lic", "商用", 82, "center"), ("stars", "★", 50, "e"),
                                    ("url", "网址（点这列打开）", 196, "w")):
            self.tree_cat.heading(col, text=txt)
            self.tree_cat.column(col, width=w, anchor=anchor)
        self._cat_urls = {}
        sb = ttk.Scrollbar(wrap, orient="vertical", command=self.tree_cat.yview)
        sbx = ttk.Scrollbar(wrap, orient="horizontal", command=self.tree_cat.xview)
        self.tree_cat.configure(yscrollcommand=sb.set, xscrollcommand=sbx.set)
        self.tree_cat.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        sbx.pack(side="bottom", fill="x")
        self._bind_link_column(self.tree_cat, f"#{cols.index('url') + 1}", self._cat_urls)
        self.tree_cat.bind("<<TreeviewSelect>>", lambda e: self._show_entry())

        self.cat_text = tk.Text(tab, height=9, wrap="word", font=self.f_base, bd=0,
                                highlightthickness=1, highlightbackground="#e5e7eb", padx=10, pady=8)
        self.cat_text.pack(fill="both", expand=False, padx=12, pady=(8, 0))

        btn = ttk.Frame(tab)
        btn.pack(fill="x", padx=12, pady=8)
        ttk.Button(btn, text="复制仓库地址", command=self._copy_entry_url).pack(side="left")
        ttk.Button(btn, text="打开仓库页面", command=self._open_entry_url).pack(side="left", padx=8)
        self.btn_cat_dl = ttk.Button(btn, text="下载到试听台", style="Accent.TButton",
                                     command=self._download_entry)
        self.btn_cat_dl.pack(side="left", padx=8)
        ttk.Label(btn, text="档案数据：GitHub 星标与 SPDX 许可来自仓库公开信息（2026-11 采集），"
                            "商用前请以 LICENSE 原文为准", style="Muted.TLabel").pack(side="right")

        self._fill_catalog()

    def _fill_catalog(self):
        self.tree_cat.delete(*self.tree_cat.get_children())
        self._cat_urls.clear()
        for level, meta in envs.LEVELS.items():
            self.tree_cat.tag_configure("env-" + level, foreground=meta["color"])
        for e in catalog.ALL:
            if not catalog.in_scope(e, "zh"):
                continue
            lic = license.classify(e.get("license", ""))
            d = e.get("deploy") or {"exe": "✅", "apk": "✅", "web": "✅"}
            env = envs.of(e["id"])
            url = catalog.repo_url(e)
            self._cat_urls[e["id"]] = url
            self.tree_cat.insert("", "end", iid=e["id"], tags=("env-" + env["level"],), values=(
                e["name"], self._entry_status(e), e["engine"], env["label"], e.get("backbone", ""), e.get("size_text", ""),
                e.get("sr", "—"), e.get("speakers", "—"),
                "  ".join([d.get("exe", "—"), d.get("apk", "—"), d.get("web", "—")]),
                lic["level"], e.get("stars", "-") or "-", catalog.short_url(url, 29)))

    def _entry_card(self, e):
        lic = license.classify(e.get("license", ""))
        d = e.get("deploy") or {"exe": "✅", "apk": "✅", "web": "✅"}
        env = envs.of(e["id"])
        params = ""
        ddir = os.path.join(config.models_dir(), downloader.source_name(e["repo"]) if e["id"].startswith("hf-") else downloader.sanitize(e["repo"].split("/")[-1]))
        if e["id"].startswith("hf-") and os.path.isdir(ddir):
            try:
                spec = detect.detect(ddir)
                if spec["variants"]:
                    v = spec["variants"][0]
                    params = f"{bench.params_estimate(os.path.join(ddir, v), bench.is_quantized(v)):.1f} M（实测估算）"
            except Exception:
                params = ""
        if not params and e.get("params"):
            params = e["params"]
        lines = [
            f"{e['name']}　｜　{catalog.LANG_LABEL.get(catalog.lang_of(e), '中文')}　｜　{e['engine']}　｜　环境要求：{env['label']}",
            f"仓库：{e['repo']}",
            f"地址：{catalog.repo_url(e)}",
            f"环境：{env['runtime']}",
            f"依赖：{env['deps']}　｜　显存：{env['vram']}　｜　磁盘：{env['disk']}",
            f"说明：{env['level_desc']}" + (f"　{e['note']}" if env.get("note") and e.get("note") else ""),
            f"底座：{e.get('backbone', '—')}　｜　参数量：{params or '—'}"
            + (f"　｜　体积：{e.get('size_text', '')}" if e.get("size_text") else ""),
            f"采样率：{e.get('sr', '—')}　｜　音色：{e.get('speakers', '—')}"
            + (f"　｜　RTF(默认线程)：{e['rtf4']}" if e.get("rtf4") else ""),
            f"三端部署：EXE {d.get('exe', '—')}　APK {d.get('apk', '—')}　WEB {d.get('web', '—')}"
            + (f"　（{e['deploy_note']}）" if e.get("deploy_note") else ""),
            f"商用：{lic['level']}　｜　费用：{lic['fee']}　｜　许可：{lic['spdx']}",
            f"说明：{lic['note']}",
            f"定位 / 短板：{e.get('positioning') or ''}　{e.get('shortcoming', '')}".strip(),
        ]
        return "\n".join(lines)

    def _show_entry(self):
        sel = self.tree_cat.selection()
        if not sel:
            return
        e = next((x for x in catalog.ALL if x["id"] == sel[0]), None)
        if not e:
            return
        self.cat_text.delete("1.0", "end")
        self.cat_text.insert("1.0", self._entry_card(e))
        self._tag_links(self.cat_text, [catalog.repo_url(e)])
        self.cat_entry = e

    def _copy_entry_url(self):
        e = getattr(self, "cat_entry", None)
        if not e:
            messagebox.showinfo("提示", "先在表格里选一行模型")
            return
        self.clipboard_clear()
        self.clipboard_append(catalog.repo_url(e))
        self.status(f"仓库地址已复制：{catalog.repo_url(e)}", "#15803d")

    def _open_entry_url(self):
        e = getattr(self, "cat_entry", None)
        if not e:
            messagebox.showinfo("提示", "先在表格里选一行模型")
            return
        self._open_url(catalog.repo_url(e))

    def _download_entry(self):
        e = getattr(self, "cat_entry", None)
        if not e:
            messagebox.showinfo("提示", "先在表格里选一行模型")
            return
        if e["id"].startswith("gh-"):
            messagebox.showinfo("GitHub 模型",
                                f"{e['name']} 不是 ONNX 权重包，不能直接在本软件里跑。\n\n"
                                f"仓库：{catalog.repo_url(e)}\n"
                                f"部署建议：EXE {e['deploy']['exe']} / APK {e['deploy']['apk']} / "
                                f"WEB {e['deploy']['web']}\n{e.get('deploy_note', '')}\n\n"
                                "想直接在软件里试听，请选「模型档案」里的 HF 那几行（小雅、Matcha、繁宸等）。")
            return
        self.nb.select(1)
        self.src_var.set(e["repo"])
        self.endpoint_var.set(self.endpoint_var.get() or config.PRESET_ENDPOINTS[0])
        self._download()

    # ---------------- 测评台 --------------
    def _build_bench(self, tab):
        head = ttk.Frame(tab)
        head.pack(fill="x", padx=12, pady=(10, 4))
        ttk.Label(head, text="批量客观测评：RTF · 首段延迟 · 内存 · 读音缺口（OOV，逐字标色）· 截断 · 稳定性",
                  style="Title.TLabel").pack(anchor="w")
        ttk.Label(head, text="同一组文本跑全部已下载模型，结果自动入库并参与排行榜综合分。"
                             "测试文本可以自己改：勾选「自定义文本」后直接在框里改写。",
                  style="Muted.TLabel").pack(anchor="w")
        srow = ttk.Frame(head)
        srow.pack(anchor="w", pady=(4, 0))
        self.bench_scope = tk.StringVar(value="zh")
        ttk.Label(srow, text="测评范围：").pack(side="left")
        ttk.Radiobutton(srow, text="中文模型（原功能）", value="zh", variable=self.bench_scope,
                        command=self._on_bench_scope).pack(side="left")
        ttk.Radiobutton(srow, text="英文 / 中英混合模型", value="enmix", variable=self.bench_scope,
                        command=self._on_bench_scope).pack(side="left", padx=(10, 0))
        ttk.Label(srow, text="切换后：模型列表、测评文本组合、结果表都只显示对应语种，中英文结果互不混排",
                  style="Muted.TLabel").pack(side="left", padx=10)

        body = ttk.Frame(tab)
        body.pack(fill="x", padx=12, pady=(6, 0))
        body.columnconfigure(0, weight=1, minsize=340)
        body.columnconfigure(1, weight=1, minsize=300)

        g1 = ttk.LabelFrame(body, text=" 参与测评的模型（可多选） ", padding=8)
        g1.grid(row=0, column=0, sticky="nsew", padx=(0, 8))
        lw = ttk.Frame(g1)
        lw.pack(fill="both", expand=True)
        self.lb_bench = tk.Listbox(lw, height=7, selectmode="extended", exportselection=False,
                                   font=self.f_base, bd=0, highlightthickness=1,
                                   highlightbackground="#e5e7eb")
        sb = ttk.Scrollbar(lw, orient="vertical", command=self.lb_bench.yview)
        self.lb_bench.configure(yscrollcommand=sb.set)
        self.lb_bench.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        row = ttk.Frame(g1)
        row.pack(fill="x", pady=(6, 0))
        ttk.Button(row, text="全选", width=6, command=lambda: self.lb_bench.selection_set(0, "end")).pack(side="left")
        ttk.Button(row, text="清空", width=6,
                   command=lambda: self.lb_bench.selection_clear(0, "end")).pack(side="left", padx=6)
        ttk.Label(row, text="线程").pack(side="left", padx=(12, 2))
        self.var_threads = tk.IntVar(value=int(self.settings.get("threads", 0) or 0))
        self.sp_threads = ttk.Spinbox(row, from_=0, to=16, width=4, textvariable=self.var_threads,
                                      command=self._on_threads_changed)
        self.sp_threads.pack(side="left")
        self.sp_threads.bind("<FocusOut>", lambda e: self._on_threads_changed())
        self.lbl_threads = ttk.Label(row, text="", style="Muted.TLabel")
        self.lbl_threads.pack(side="left", padx=(6, 0))
        ttk.Label(row, text="重复").pack(side="left", padx=(10, 2))
        self.var_repeat = tk.IntVar(value=2)
        ttk.Spinbox(row, from_=1, to=5, width=4, textvariable=self.var_repeat).pack(side="left")
        self._on_threads_changed()

        g2 = ttk.LabelFrame(body, text=" 测试文本组合（中文 / 英文·混合 随测评范围切换） ", padding=8)
        g2.grid(row=0, column=1, sticky="nsew")
        # 中文测评组合（原功能，保持不变）
        self._sets_zh = [
            ("阶梯 5 级（短句→数字→多音字→混读→长文）", list(texts.LADDER)),
            ("新闻标题 3 条", texts.TEXTS["新闻标题"][:3]),
            ("小说叙事 1 段", texts.TEXTS["小说叙事"][:1]),
            ("散文朗读 1 段", texts.TEXTS["朗读·散文诗歌"][:1]),
            ("演讲致辞 1 段", texts.TEXTS["演讲致辞"][:1]),
        ]
        # 英文 / 中英混合组合（新功能，单独一套）
        self._sets_en = [list(x) for x in texts.BENCH_SETS_EN]
        self.bench_sets_frame = ttk.Frame(g2)
        self.bench_sets_frame.pack(fill="x")
        self.bench_sets = []
        self.bench_set_vars = []

        # —— 自定义文本：使用者自己改 ——
        self.var_custom = tk.BooleanVar(value=False)
        ttk.Checkbutton(g2, text="自定义文本（下面的内容可任意改写，会一起参与测评）",
                        variable=self.var_custom).pack(anchor="w", pady=(4, 2))
        self.bench_text = tk.Text(g2, height=3, wrap="word", font=self.f_base, bd=0,
                                  highlightthickness=1, highlightbackground="#e5e7eb", padx=6, pady=4)
        self.bench_text.pack(fill="x", padx=2)
        brow = ttk.Frame(g2)
        brow.pack(fill="x", pady=(3, 0))
        ttk.Button(brow, text="从试听台同步", width=13, command=self._sync_bench_text).pack(side="left")
        ttk.Button(brow, text="保存为常用文本", width=13,
                   command=self._save_bench_text).pack(side="left", padx=6)
        self.lbl_bench_text = ttk.Label(brow, text="0 字", style="Muted.TLabel")
        self.lbl_bench_text.pack(side="right")
        self.bench_text.bind("<KeyRelease>",
                             lambda e: self.lbl_bench_text.configure(
                                 text=f"{len(self.bench_text.get('1.0', 'end').strip())} 字"))

        act = ttk.Frame(tab)
        act.pack(fill="x", padx=12, pady=6)
        self.btn_bench = ttk.Button(act, text="▶  开始测评", style="Accent.TButton", command=self._start_bench)
        self.btn_bench.pack(side="left")
        ttk.Button(act, text="■ 停止", width=7, command=self._stop_all).pack(side="left", padx=8)
        ttk.Button(act, text="导出报告（HTML+CSV）", command=self._export_report).pack(side="left")
        ttk.Button(act, text="导出缺口报告", command=self._export_gaps).pack(side="left", padx=8)
        ttk.Button(act, text="清空测评结果", command=self._clear_bench).pack(side="left")
        ttk.Label(act, text="红底=词表没这个字/词会被丢掉；橙底=音素不被识别会读残",
                  style="Muted.TLabel").pack(side="right")

        cols = ("model", "engine", "sr", "size", "params", "rtf", "ttfa", "oov", "oovscore",
                "trunc", "stab", "mem", "score")
        wrap = ttk.Frame(tab)
        wrap.pack(fill="both", expand=True, padx=12, pady=(0, 4))
        self.tree_bench = ttk.Treeview(wrap, columns=cols, show="headings", selectmode="browse",
                                       height=6)
        for col, txt, w, anchor in (("model", "模型", 200, "w"), ("engine", "引擎", 96, "w"),
                                    ("sr", "采样率", 74, "center"), ("size", "体积MB", 66, "e"),
                                    ("params", "参数M", 62, "e"), ("rtf", "RTF", 56, "e"),
                                    ("ttfa", "首段ms", 66, "e"), ("oov", "缺口%", 60, "e"),
                                    ("oovscore", "缺口分", 60, "e"),
                                    ("trunc", "截断", 50, "center"), ("stab", "抖动%", 58, "e"),
                                    ("mem", "内存MB", 72, "e"), ("score", "综合分", 62, "e")):
            self.tree_bench.heading(col, text=txt)
            self.tree_bench.column(col, width=w, anchor=anchor)
        sb2 = ttk.Scrollbar(wrap, orient="vertical", command=self.tree_bench.yview)
        self.tree_bench.configure(yscrollcommand=sb2.set)
        self.tree_bench.pack(side="left", fill="both", expand=True)
        sb2.pack(side="right", fill="y")
        self.tree_bench.bind("<Double-1>", lambda e: self._show_bench_detail())
        self.tree_bench.bind("<<TreeviewSelect>>", lambda e: self._show_gap())

        # —— 缺口对照：把被吞掉的字直接标在文本里 ——
        gg = ttk.LabelFrame(tab, text=" 读音缺口对照：选中上面一行，看具体哪个字没读出来 ", padding=6)
        gg.pack(fill="x", padx=12, pady=(0, 8))
        self.gap_label = ttk.Label(gg, text="选一行查看；双击可看 RTF 明细", style="Muted.TLabel")
        self.gap_label.pack(anchor="w")
        self.gap_text = tk.Text(gg, height=6, wrap="word", font=self.f_base, bd=0,
                                highlightthickness=1, highlightbackground="#e5e7eb", padx=8, pady=6)
        self.gap_text.pack(fill="x", pady=(2, 0))
        self.gap_text.tag_configure("drop", background="#ffd5d5", foreground="#b91c1c")
        self.gap_text.tag_configure("weak", background="#ffe8bf", foreground="#92400e")
        self.gap_text.tag_configure("ok", foreground="#111827")
        self.gap_text.configure(state="disabled")

        self._apply_bench_scope(initial=True)

    def _on_bench_scope(self):
        self._apply_bench_scope()

    def _on_threads_changed(self, _=None):
        """线程填 0 = 自动（按 CPU 物理核心数，上限 8）；试听和测评共用这一个设置。"""
        try:
            v = int(self.var_threads.get() or 0)
        except Exception:
            v = 0
        v = max(0, min(16, v))
        try:
            self.var_threads.set(v)          # 填了非法值/超范围时回写成规范值
        except Exception:
            pass
        self.settings["threads"] = v
        config.save_settings(self.settings)
        real = config.threads_of(self.settings)
        auto = config.auto_threads()
        if v <= 0:
            txt = f"自动 → 本机 {real} 线程（{config.physical_cores()} 物理核，推荐）"
        elif v > auto:
            txt = f"实际 {real} 线程：超过本机建议 {auto}，反而更慢，建议填 0"
        else:
            txt = f"实际 {v} 线程（建议填 0 自动 = {auto}）"
        try:
            self.lbl_threads.configure(text=txt)
        except Exception:
            pass
        self._refresh_tb_hint()

    def _apply_bench_scope(self, initial=False):
        """切换测评语种范围：模型列表、文本组合、结果表全部跟着换，中英文互不混排。"""
        scope = self.bench_scope.get()
        for w in self.bench_sets_frame.winfo_children():
            w.destroy()
        self.bench_sets = list(self._sets_en if scope == "enmix" else self._sets_zh)
        self.bench_set_vars = []
        for i, (label, _) in enumerate(self.bench_sets):
            v = tk.BooleanVar(value=i in (0, 1))
            self.bench_set_vars.append(v)
            ttk.Checkbutton(self.bench_sets_frame, text=label, variable=v).pack(anchor="w", pady=2)
        self._refresh_bench_models()
        self._load_bench_table()
        try:
            self._show_gap()
        except Exception:
            pass
        if not initial:
            self.status("测评范围已切换：" + ("英文 / 中英混合模型（英文·混合文本库）" if scope == "enmix"
                                           else "中文模型（中文文本库）"), ACCENT)

    def _sync_bench_text(self):
        _, txt = self._current_text()
        self.bench_text.delete("1.0", "end")
        self.bench_text.insert("1.0", txt)
        self.var_custom.set(True)
        self.lbl_bench_text.configure(text=f"{len(txt)} 字")

    def _save_bench_text(self):
        body = self.bench_text.get("1.0", "end").strip()
        if not body:
            messagebox.showinfo("提示", "框里还没有文字")
            return
        texts.add_user_text("测评文本 " + datetime.datetime.now().strftime("%m%d %H%M"), body)
        self._reload_custom_list()
        self.status("已保存到「自定义」分类，下次可在试听台直接选", "#15803d")

    def _reload_custom_list(self):
        if getattr(self, "cat", "") == "自定义":
            self._on_cat(None)

    def _custom_bench_texts(self) -> list:
        body = self.bench_text.get("1.0", "end").strip()
        if not body:
            return []
        lines = [x.strip() for x in body.split("\n") if x.strip()]
        if len(lines) > 1 and all(len(x) <= 40 for x in lines):
            return [[f"自定义{i + 1}", x] for i, x in enumerate(lines)]
        return [["自定义文本", body]]

    def _load_bench_table(self):
        scope = self.bench_scope.get() if hasattr(self, "bench_scope") else "zh"
        self.tree_bench.delete(*self.tree_bench.get_children())
        results = bench.load_results()
        rows = ranking.build_rows(results, scope=scope)
        self._bench_by_repo = {r["repo"]: r["bench"] for r in rows if r["bench"]}
        shown = set()
        for r in rows:
            b = r["bench"]
            if not b:
                continue
            shown.add(r["repo"].split("/")[-1])
            self.tree_bench.insert("", "end", iid=r["repo"], values=(
                r["name"], b.get("engine", ""), f"{b.get('sample_rate', 0)}",
                f"{b.get('size_mb', 0):.0f}", f"{b.get('params_m', 0):.1f}",
                f"{b.get('rtf_avg', 0):.2f}", f"{b.get('ttfa_ms', 0)}",
                f"{b.get('oov_rate', 0) * 100:.1f}", f"{b.get('oov_score', 100):.1f}",
                b.get("trunc", 0),
                f"{b.get('stability', 0) * 100:.1f}", f"{b.get('mem_mb', 0):.0f}",
                f"{r['score']:.1f}" if r["score"] is not None else "—"))
        # 目录里没有的自定义模型也显示出来（按语种归类：旧结果没有 lang 字段按中文算）
        for key, b in results.items():
            if not b.get("ok") or key in shown:
                continue
            blang = b.get("lang") or "zh"
            if (blang == "zh") != (scope == "zh"):
                continue
            score = ranking.score_row(b, 1500.0, 1.0)
            iid = key if not self.tree_bench.exists(key) else f"{key}#extra"
            self.tree_bench.insert("", "end", iid=iid, values=(
                key, b.get("engine", ""), f"{b.get('sample_rate', 0)}",
                f"{b.get('size_mb', 0):.0f}", f"{b.get('params_m', 0):.1f}",
                f"{b.get('rtf_avg', 0):.2f}", f"{b.get('ttfa_ms', 0)}",
                f"{b.get('oov_rate', 0) * 100:.1f}", f"{b.get('oov_score', 100):.1f}",
                b.get("trunc", 0),
                f"{b.get('stability', 0) * 100:.1f}", f"{b.get('mem_mb', 0):.0f}",
                f"{score:.1f}"))

    def _refresh_bench_models(self):
        scope = self.bench_scope.get() if hasattr(self, "bench_scope") else "zh"
        self.bench_models = [m for m in self.models
                             if ((m["spec"].get("lang") or "zh") == "zh") == (scope == "zh")]
        self.lb_bench.delete(0, "end")
        for m in self.bench_models:
            self.lb_bench.insert("end", m["name"])
        if self.bench_models:
            self.lb_bench.selection_set(0, "end")

    def _selected_bench_models(self):
        idx = self.lb_bench.curselection()
        pool = getattr(self, "bench_models", None)
        if pool is None:
            pool = self.models
        return [pool[i] for i in idx if i < len(pool)]

    def _start_bench(self):
        if self.busy:
            return
        models = self._selected_bench_models()
        if not models:
            messagebox.showinfo("提示", "先在左侧选择至少一个已下载的模型")
            return
        items = []
        for i, v in enumerate(self.bench_set_vars):
            if v.get():
                items.extend(self.bench_sets[i][1])
        if self.var_custom.get():
            items.extend(self._custom_bench_texts())
        if not items:
            messagebox.showinfo("提示", "至少选一组测试文本（或勾选自定义文本并填内容）")
            return
        seen, uniq = set(), []
        for t in items:
            if t[0] in seen:
                continue
            seen.add(t[0])
            uniq.append(t)
        try:
            tv = max(0, min(16, int(self.var_threads.get() or 0)))
        except Exception:
            tv = 0
        self.settings["threads"] = tv
        config.save_settings(self.settings)
        threads = config.threads_of(self.settings)
        repeats = max(1, int(self.var_repeat.get()))

        self._set_busy(True)
        self.cancel_evt.clear()
        self.progress.configure(value=0)

        def progress(i, n, title):
            self.q.put(("bench_status", f"合成 {i + 1}/{n}：{title}"))

        def work():
            for i, m in enumerate(models, 1):
                if self.cancel_evt.is_set():
                    break
                self.q.put(("bench_status", f"({i}/{len(models)}) 测评 {m['name']}…"))
                try:
                    res = bench.bench_model(m["dir"], dict(m["spec"]), uniq, threads, repeats,
                                            progress=progress, cancel=self.cancel_evt)
                except Exception as e:
                    res = {"ok": False, "error": str(e)}
                if res.get("ok"):
                    bench.save_result(m["name"], res)
                    self.q.put(("bench_result", m["name"], res))
                elif res.get("cancelled") or self.cancel_evt.is_set():
                    break                      # 用户点了停止：已取消的半截结果不入库
                else:
                    self.q.put(("bench_err", f"{m['name']}：{res.get('error')}"))
            self.q.put(("bench_done", len(models)))

        threading.Thread(target=work, daemon=True).start()

    def _bench_res(self, iid):
        """把表格行（仓库地址或模型名）换算成测评结果。"""
        if not iid:
            return None
        if iid.endswith("#extra"):
            iid = iid[:-6]
        if getattr(self, "_bench_by_repo", None) and iid in self._bench_by_repo:
            return self._bench_by_repo[iid]
        results = bench.load_results()
        for key in (iid, iid.split("/")[-1]):
            if key in results and results[key].get("ok"):
                return results[key]
        return None

    def _show_gap(self):
        """把选中模型的问题字直接标在原文里，红=丢字，橙=读残。"""
        if not hasattr(self, "gap_text"):
            return
        sel = self.tree_bench.selection()
        res = self._bench_res(sel[0]) if sel else None
        self.gap_text.configure(state="normal")
        self.gap_text.delete("1.0", "end")
        if not res or not res.get("ok"):
            self.gap_text.insert("1.0", "选一行查看；双击可看 RTF 明细")
            self.gap_text.configure(state="disabled")
            return
        rows = res.get("rows", [])
        self.gap_label.configure(
            text=f"{res.get('model')}　｜　缺口率 {res.get('oov_rate', 0) * 100:.1f}%　｜　"
                 f"缺口得分 {res.get('oov_score', 100)}　｜　问题字/词："
                 f"{'、'.join(res.get('oov_words') or []) or '无'}　"
                 f"（红底=词表缺失会被丢掉，橙底=音素不被识别会读残；英文按整词染色）")
        for r in rows:
            marks = {m["i"]: m["kind"] for m in r.get("oov_marks", [])}
            self.gap_text.insert("end", f"【{r.get('title', '')}】缺口得分 {r.get('gap_score', 100)}"
                                       f"（{r.get('grade', 'A')}）　{r.get('oov', 0)} 字/词受影响\n", "ok")
            body = r.get("text") or r.get("src") or ""
            for i, ch in enumerate(body):
                kind = "drop" if marks.get(i) == "drop" else ("weak" if marks.get(i) == "weak" else "ok")
                self.gap_text.insert("end", ch, kind)
            self.gap_text.insert("end", "\n\n", "ok")
        self.gap_text.configure(state="disabled")

    def _show_bench_detail(self):
        sel = self.tree_bench.selection()
        if not sel:
            return
        res = self._bench_res(sel[0])
        if not res:
            return
        rows = res.get("rows", [])
        txt = [f"{res['model']}　｜　{res['engine']}　｜　{res['variant']}",
               f"采样率 {res['sample_rate']} Hz　｜　体积 {res['size_mb']} MB　｜　参数约 {res['params_m']} M"
               f"　｜　运行时内存峰值 {res['mem_mb']} MB　｜　线程 {res['threads']}",
               f"平均 RTF {res['rtf_avg']}（最大 {res['rtf_max']}）　｜　首段延迟 {res['ttfa_ms']} ms"
               f"（非流式模型的首段即整句延迟）　｜　OOV {res['oov_rate'] * 100:.1f}%　｜　截断 {res['trunc']} 条", ""]
        for r in rows:
            txt.append(f"· {r['title']}：{r['chars']} 字 → {r['dur']:.2f}s 音频，耗时 {r['gen']:.2f}s，"
                       f"RTF {r['rtf']:.2f}，缺口得分 {r.get('gap_score', 100)}（{r.get('grade', 'A')}）"
                       + (f"，问题字 {'、'.join(r['oov_chars'])}" if r.get("oov_chars") else "")
                       + ("，疑似截断" if r.get("trunc") else ""))
        messagebox.showinfo(f"{res['model']} 测评明细", "\n".join(txt))

    def _export_gaps(self):
        results = bench.load_results()
        if not any(v.get("ok") for v in results.values()):
            messagebox.showinfo("提示", "还没有测评结果，先跑一次测评")
            return
        path = os.path.join(config.outputs_dir(), "读音缺口对照报告.html")
        ranking.export_gaps_html(path, results)
        self.status(f"缺口报告已导出：{path}", "#15803d")
        try:
            os.startfile(path)
        except Exception:
            pass

    def _clear_bench(self):
        if not messagebox.askyesno("确认", "清空全部测评结果？（不影响排行榜的 Elo 与试听记录）"):
            return
        try:
            os.remove(bench.RESULTS_PATH)
        except Exception:
            pass
        self._load_bench_table()
        for fn in (lambda: self._refresh_rank(), lambda: self._refresh_rank_en()):
            try:
                fn()
            except Exception:
                pass
        self.status("测评结果已清空（排行榜已同步刷新）")

    def _export_report(self):
        rows = ranking.build_rows(bench.load_results(), scope="zh")
        out_dir = config.outputs_dir()
        html_path = os.path.join(out_dir, "中文朗读模型评测报告.html")
        csv_path = os.path.join(out_dir, "中文朗读模型排行榜.csv")
        ranking.export_html(html_path, rows)
        ranking.export_csv(csv_path, rows)
        self.status(f"报告已导出（仅中文模型）：{html_path}", "#15803d")
        try:
            os.startfile(html_path)
        except Exception:
            pass

    def _export_report_en(self):
        rows = ranking.build_rows(bench.load_results(), scope="enmix")
        out_dir = config.outputs_dir()
        html_path = os.path.join(out_dir, "英文混合朗读模型评测报告.html")
        csv_path = os.path.join(out_dir, "英文混合朗读模型排行榜.csv")
        ranking.export_html(html_path, rows, title="英文 / 中英混合朗读模型评测报告")
        ranking.export_csv(csv_path, rows)
        self.status(f"报告已导出（仅英文/混合模型）：{html_path}", "#15803d")
        try:
            os.startfile(html_path)
        except Exception:
            pass

    # ---------------- 排行榜 --------------
    def _build_rank(self, tab):
        head = ttk.Frame(tab)
        head.pack(fill="x", padx=12, pady=(10, 4))
        ttk.Label(head, text="中文朗读模型综合排行榜（仅中文模型；英文 / 混合模型请看「英文 / 混合」页签）",
                  style="Title.TLabel").pack(anchor="w")
        ttk.Label(head, text="综合分 = 速度25% + 准确(OOV)25% + 稳定15% + 轻量15% + 盲听 Elo 20%；"
                             "未测评的模型只展示档案信息，不参与打分。", style="Muted.TLabel").pack(anchor="w")

        act = ttk.Frame(tab)
        act.pack(fill="x", padx=12, pady=(6, 4))
        ttk.Button(act, text="刷新榜单", command=self._refresh_rank).pack(side="left")
        ttk.Button(act, text="🎧 盲听 A/B（累加 Elo）", style="Accent.TButton",
                   command=self._blind_test).pack(side="left", padx=8)
        ttk.Button(act, text="导出 HTML 报告", command=self._export_report).pack(side="left")
        ttk.Label(act, text="双击任意行看完整档案卡", style="Muted.TLabel").pack(side="right")

        cols = ("rank", "name", "env", "engine", "sr", "size", "params", "rtf", "spk", "deploy",
                "lic", "stars", "gap", "score", "elo", "url")
        wrap = ttk.Frame(tab)
        wrap.pack(fill="both", expand=True, padx=12)
        self.tree_rank = ttk.Treeview(wrap, columns=cols, show="headings", selectmode="browse")
        for col, txt, w, anchor in (("rank", "#", 38, "center"), ("name", "模型", 170, "w"),
                                    ("env", "环境", 82, "center"),
                                    ("engine", "引擎", 86, "w"), ("sr", "采样率", 68, "center"),
                                    ("size", "体积", 102, "w"), ("params", "参数M", 58, "e"),
                                    ("rtf", "RTF", 48, "e"), ("spk", "音色", 64, "w"),
                                    ("deploy", "三端", 92, "center"), ("lic", "商用", 76, "center"),
                                    ("stars", "★", 48, "e"), ("gap", "缺口分", 56, "e"),
                                    ("score", "综合分", 58, "e"), ("elo", "Elo", 50, "e"),
                                    ("url", "网址（点这列打开）", 180, "w")):
            self.tree_rank.heading(col, text=txt)
            self.tree_rank.column(col, width=w, anchor=anchor)
        self._rank_urls = {}
        sb = ttk.Scrollbar(wrap, orient="vertical", command=self.tree_rank.yview)
        sbx = ttk.Scrollbar(wrap, orient="horizontal", command=self.tree_rank.xview)
        self.tree_rank.configure(yscrollcommand=sb.set, xscrollcommand=sbx.set)
        self.tree_rank.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        sbx.pack(side="bottom", fill="x")
        self._bind_link_column(self.tree_rank, f"#{cols.index('url') + 1}", self._rank_urls,
                               dbl=self._rank_detail)

        self.rank_note = ttk.Label(tab, text="", style="Muted.TLabel", wraplength=1180)
        self.rank_note.pack(anchor="w", padx=12, pady=(6, 10))

        self._refresh_rank()

    def _refresh_rank(self):
        if not hasattr(self, "tree_rank"):
            return
        self.tree_rank.delete(*self.tree_rank.get_children())
        rows = ranking.build_rows(bench.load_results(), scope="zh")
        self.rank_rows = {r["repo"]: r for r in rows}
        self._rank_urls.clear()
        for i, r in enumerate(rows, 1):
            self._rank_urls[r["repo"]] = r["url"]
            self.tree_rank.insert("", "end", iid=r["repo"], values=(
                i, r["name"], r["env_label"], r["engine"], r["sr"], r["size"],
                "—" if r["params"] is None else f"{r['params']:.1f}",
                "—" if r["rtf"] is None else f"{r['rtf']:.2f}",
                r["speakers"], "  ".join([r["deploy"].get("exe", "—"), r["deploy"].get("apk", "—"),
                                          r["deploy"].get("web", "—")]),
                r["license"]["level"], r["stars"] or "-",
                "—" if r.get("oov_score") is None else f"{r['oov_score']:.1f}",
                "—" if r["score"] is None else f"{r['score']:.1f}",
                "—" if r["elo"] is None else f"{r['elo']:.0f}",
                catalog.short_url(r["url"], 28)))
        n_bench = sum(1 for r in rows if r["bench"])
        self.rank_note.configure(
            text=f"共 {len(rows)} 个模型，其中 {n_bench} 个已有实测数据；"
                 f"★ 为 GitHub 星标（HF 模型无星标）；RTF 为测评时线程数下的实测（线程数默认自动，"
                 f"可在「测评台」改），非实测显示「—」。参数量由 ONNX 字节数估算。"
                 f"「网址」列：GitHub 工程进 github.com，HF 权重包进 hf-mirror.com，点一下直接打开；"
                 f"双击任意行看完整档案卡。")

    def _extra_rank_text(self, r):
        """非内置档案（自己粘贴仓库下载）模型的排行详情卡。"""
        b = r.get("bench") or {}
        pv = "—" if r.get("params") is None else f"{r['params']:.1f} M"
        rv = "—" if r.get("rtf") is None else f"{r['rtf']:.2f}"
        tv = "—" if r.get("ttfa") is None else f"{r['ttfa']} ms"
        gv = "—" if r.get("oov_score") is None else f"{r['oov_score']:.1f}"
        sv = "—" if r.get("score") is None else f"{r['score']:.1f}"
        return "\n".join([
            f"模型：{r['name']}",
            f"仓库：{r.get('repo') or '—'}（不在内置档案里，凭本机实测成绩上榜）",
            f"语言：{r['lang_label']}　｜　环境：{r['env_label']}",
            f"引擎：{r['engine']}　｜　采样率：{r['sr']}　｜　音色：{r['speakers']}",
            f"体积：{r['size']}　｜　参数量：{pv}",
            f"实测 RTF：{rv}　｜　首段延迟：{tv}　｜　缺口分：{gv}　｜　综合分：{sv}",
            f"实测时间：{b.get('ts', '—')}（{b.get('texts', '—')} 段文本，{b.get('threads', '—')} 线程）",
            "",
            "说明：这个模型是你自己粘贴仓库地址下载的，不在软件内置档案表里，所以只展示本机实测数据；"
            "用它读英文/中文时可能遇到词典缺口，以 OOV 与缺口分为准。许可以仓库原文为准。",
        ])

    def _rank_detail(self):
        sel = self.tree_rank.selection()
        if not sel:
            return
        e = next((x for x in catalog.ALL if x["repo"] == sel[0]), None)
        if not e:
            r = getattr(self, "rank_rows", {}).get(sel[0])
            if r:
                EntryDialog(self, self._extra_rank_text(r), r["name"], url=r.get("url", ""))
            return
        EntryDialog(self, self._entry_card(e), e["name"], url=catalog.repo_url(e))

    def _blind_test(self):
        zh_models = [m for m in self.models if (m["spec"].get("lang") or "zh") == "zh"]
        if len(zh_models) < 2:
            messagebox.showinfo("提示", "盲听需要至少 2 个已下载的中文模型（英文/混合模型请到「英文 / 混合」页签盲听）")
            return
        self.blind = BlindDialog(self, zh_models, config.threads_of(self.settings),
                                 on_result=self._blind_result)

    def _blind_result(self, name_a, name_b, winner):
        ranking.elo_update(name_a, name_b, winner)
        self._refresh_rank()
        self._load_bench_table()
        try:
            self._refresh_rank_en()
        except Exception:
            pass
        self.status(f"已记录盲听：{name_a} vs {name_b} → {winner}", "#15803d")

    # ---------------- 英文 / 中英混合专区 ----------------
    def _build_enmix(self, tab):
        head = ttk.Frame(tab)
        head.pack(fill="x", padx=12, pady=(10, 4))
        ttk.Label(head, text="英文 / 中英混合朗读模型专区（与中文朗读功能隔离）",
                  style="Title.TLabel").pack(anchor="w")
        ttk.Label(head, text="这里只放英文与中英混合模型：档案、测评、排行榜各自独立，分数不和中文模型混排。"
                             "试听请到「试听台」选带蓝色（英文）或紫色（中英混合）标记的模型，文本库会自动切到 EN· / 中英混合 分类；"
                             "「测评台」顶部可把测评范围切到「英文 / 中英混合模型」。",
                  style="Muted.TLabel", wraplength=1150).pack(anchor="w")
        self.lnk_support_en = tk.Label(head, text="❓ 试听台能听哪些模型？哪些听不了？点这里看支持范围说明",
                                       fg=ACCENT, bg=BG, font=self.f_small, cursor="hand2", anchor="w")
        self.lnk_support_en.pack(anchor="w")
        self.lnk_support_en.bind("<Button-1>", self._show_support_scope)

        sub = ttk.Notebook(tab)
        sub.pack(fill="both", expand=True, padx=12, pady=(6, 10))
        p1 = ttk.Frame(sub)
        sub.add(p1, text="  模型档案（英文 / 混合）  ")
        p2 = ttk.Frame(sub)
        sub.add(p2, text="  排行榜（英文 / 混合）  ")
        self._build_en_catalog(p1)
        self._build_en_rank(p2)

    def _build_en_catalog(self, p):
        ttk.Label(p, text="英文 / 中英混合模型档案：语言标识 · 体积 · 底座 · 采样率 · 三端部署 · 商用许可 · 星标 · 定位（蓝=英文，紫=中英混合）"
                         "　【环境要求：开箱即用=试听台能直接听；需转 ONNX / 需显卡环境=试听台听不了，仅作档案参考】",
                  style="Muted.TLabel", wraplength=1250).pack(anchor="w", padx=8, pady=(6, 0))
        cols = ("name", "lang", "status", "engine", "env", "backbone", "size", "sr", "spk", "deploy", "lic", "stars", "url")
        wrap = ttk.Frame(p)
        wrap.pack(fill="both", expand=True, padx=8, pady=4)
        self.tree_cat_en = ttk.Treeview(wrap, columns=cols, show="headings", selectmode="browse")
        for col, txt, w, anchor in (("name", "模型", 166, "w"), ("lang", "语言", 62, "center"),
                                    ("status", "状态", 70, "center"),
                                    ("engine", "引擎", 86, "w"), ("env", "环境要求", 80, "center"),
                                    ("backbone", "底座", 150, "w"), ("size", "体积", 140, "w"),
                                    ("sr", "采样率", 68, "center"), ("spk", "音色", 62, "w"),
                                    ("deploy", "三端 EXE/APK/WEB", 112, "center"),
                                    ("lic", "商用", 80, "center"), ("stars", "★", 50, "e"),
                                    ("url", "网址（点这列打开）", 190, "w")):
            self.tree_cat_en.heading(col, text=txt)
            self.tree_cat_en.column(col, width=w, anchor=anchor)
        self._cat_urls_en = {}
        sb = ttk.Scrollbar(wrap, orient="vertical", command=self.tree_cat_en.yview)
        sbx = ttk.Scrollbar(wrap, orient="horizontal", command=self.tree_cat_en.xview)
        self.tree_cat_en.configure(yscrollcommand=sb.set, xscrollcommand=sbx.set)
        self.tree_cat_en.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        sbx.pack(side="bottom", fill="x")
        self._bind_link_column(self.tree_cat_en, f"#{cols.index('url') + 1}", self._cat_urls_en)
        self.tree_cat_en.bind("<<TreeviewSelect>>", lambda e: self._show_entry_en())

        self.cat_text_en = tk.Text(p, height=8, wrap="word", font=self.f_base, bd=0,
                                   highlightthickness=1, highlightbackground="#e5e7eb", padx=10, pady=8)
        self.cat_text_en.pack(fill="both", expand=False, padx=8, pady=(4, 0))

        btn = ttk.Frame(p)
        btn.pack(fill="x", padx=8, pady=8)
        ttk.Button(btn, text="复制仓库地址", command=self._copy_entry_url_en).pack(side="left")
        ttk.Button(btn, text="打开仓库页面", command=self._open_entry_url_en).pack(side="left", padx=8)
        ttk.Button(btn, text="下载到试听台", style="Accent.TButton",
                   command=self._download_entry_en).pack(side="left", padx=8)
        ttk.Label(btn, text="英文 Piper / Matcha 语音素化依赖 espeak-ng-data（模型仓库自带，缺了用 exe 内置兜底）；"
                            "英文 OOV 按单词查模型 lexicon 或内置 CMU 词表",
                  style="Muted.TLabel").pack(side="right")

        self._fill_catalog_en()

    def _fill_catalog_en(self):
        self.tree_cat_en.delete(*self.tree_cat_en.get_children())
        self._cat_urls_en.clear()
        self.tree_cat_en.tag_configure("lang-en", foreground="#1d4ed8")
        self.tree_cat_en.tag_configure("lang-mix", foreground="#7c3aed")
        for e in catalog.ALL:
            if not catalog.in_scope(e, "enmix"):
                continue
            lang = catalog.lang_of(e)
            lic = license.classify(e.get("license", ""))
            d = e.get("deploy") or {"exe": "✅", "apk": "✅", "web": "✅"}
            env = envs.of(e["id"])
            url = catalog.repo_url(e)
            self._cat_urls_en[e["id"]] = url
            self.tree_cat_en.insert("", "end", iid=e["id"], tags=("lang-" + lang,), values=(
                e["name"], catalog.LANG_LABEL.get(lang, ""), self._entry_status(e), e["engine"], env["label"],
                e.get("backbone", ""), e.get("size_text", ""), e.get("sr", "—"), e.get("speakers", "—"),
                "  ".join([d.get("exe", "—"), d.get("apk", "—"), d.get("web", "—")]),
                lic["level"], e.get("stars", "-") or "-", catalog.short_url(url, 28)))

    def _en_selected(self):
        sel = self.tree_cat_en.selection()
        if not sel:
            return None
        return next((x for x in catalog.ALL if x["id"] == sel[0]), None)

    def _show_entry_en(self):
        e = self._en_selected()
        if not e:
            return
        self.cat_text_en.delete("1.0", "end")
        self.cat_text_en.insert("1.0", self._entry_card(e))
        self._tag_links(self.cat_text_en, [catalog.repo_url(e)])
        self.cat_entry_en = e

    def _copy_entry_url_en(self):
        e = self._en_selected() or getattr(self, "cat_entry_en", None)
        if not e:
            messagebox.showinfo("提示", "先在表格里选一行")
            return
        url = catalog.repo_url(e)
        self.clipboard_clear()
        self.clipboard_append(url)
        self.status(f"已复制：{url}", "#15803d")

    def _open_entry_url_en(self):
        e = self._en_selected() or getattr(self, "cat_entry_en", None)
        if not e:
            messagebox.showinfo("提示", "先在表格里选一行")
            return
        self._open_url(catalog.repo_url(e))

    def _download_entry_en(self):
        e = self._en_selected()
        if not e:
            messagebox.showinfo("提示", "先在表格里选一行")
            return
        if e["id"].startswith("gh-"):
            messagebox.showinfo("GitHub 工程",
                                f"{e['name']} 是 GitHub 工程仓库，不是可直接运行的 ONNX 权重包。\n\n"
                                f"仓库：{catalog.repo_url(e)}\n"
                                f"部署建议：EXE {e['deploy']['exe']} / APK {e['deploy']['apk']} / "
                                f"WEB {e['deploy']['web']}\n{e.get('deploy_note', '')}\n\n"
                                "想直接在软件里试听英文/混合模型，请选本表里的 HF 行（Piper 英文、Matcha 英文、Melo、Kokoro）。")
            return
        self.nb.select(0)
        self.src_var.set(e["repo"])
        self.endpoint_var.set(self.endpoint_var.get() or config.PRESET_ENDPOINTS[0])
        self._download()

    def _build_en_rank(self, p):
        nb = ttk.Notebook(p)
        nb.pack(fill="both", expand=True, padx=2, pady=(2, 2))
        t1 = ttk.Frame(nb)
        nb.add(t1, text="  调研榜（GitHub 网络口碑 · 英文 / 混合）  ")
        t2 = ttk.Frame(nb)
        nb.add(t2, text="  实测榜（本机测评 · 英文 / 混合）  ")
        self._build_en_research(t1)
        self._build_en_rank_live(t2)

    # ---------- 英文/混合 调研榜（网上公开资料整理，不是本机实测） ----------
    def _build_en_research(self, p):
        head = ttk.Frame(p)
        head.pack(fill="x", padx=8, pady=(6, 2))
        ttk.Label(head, text=f"{en_research.TITLE}（{en_research.UPDATED}）",
                  style="Title.TLabel").pack(side="left")
        self.research_lang = tk.StringVar(value="all")
        for val, lab in (("all", "全部"), ("en", "只看英文"), ("mix", "只看中英混合")):
            ttk.Radiobutton(head, text=lab, value=val, variable=self.research_lang,
                            command=self._refresh_en_research).pack(side="left", padx=(10, 0))
        ttk.Label(p, text="数据来自网上公开盲听 Elo / MOS 评测文章 + GitHub 实时星标（2026-12 实测），"
                          "是「选型参考分」，不是本机实测分（本机实测在右边「实测榜」标签）。"
                          "点「GitHub 网址」列直接在浏览器打开仓库；双击任意行看优点、短板与数据来源。",
                  style="Muted.TLabel", wraplength=1150).pack(anchor="w", padx=8)

        cols = ("rank", "name", "lang", "kind", "stars", "license", "size", "score", "local", "url")
        wrap = ttk.Frame(p)
        wrap.pack(fill="both", expand=True, padx=8, pady=(4, 2))
        self.tree_erank = ttk.Treeview(wrap, columns=cols, show="headings", selectmode="browse")
        for col, txt, w, anchor in (("rank", "#", 36, "center"), ("name", "模型", 176, "w"),
                                    ("lang", "语言", 66, "center"), ("kind", "类型", 150, "w"),
                                    ("stars", "★", 58, "e"), ("license", "许可", 118, "w"),
                                    ("size", "体积 / 参数", 168, "w"), ("score", "调研分", 56, "e"),
                                    ("local", "软件内可试听", 170, "w"),
                                    ("url", "GitHub 网址（点这列打开）", 205, "w")):
            self.tree_erank.heading(col, text=txt)
            self.tree_erank.column(col, width=w, anchor=anchor)
        self.tree_erank.tag_configure("lang-en", foreground="#1d4ed8")
        self.tree_erank.tag_configure("lang-mix", foreground="#7c3aed")
        self._research_urls = {}
        self._research_rows = {}
        sb = ttk.Scrollbar(wrap, orient="vertical", command=self.tree_erank.yview)
        sbx = ttk.Scrollbar(wrap, orient="horizontal", command=self.tree_erank.xview)
        self.tree_erank.configure(yscrollcommand=sb.set, xscrollcommand=sbx.set)
        self.tree_erank.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        sbx.pack(side="bottom", fill="x")
        self._bind_link_column(self.tree_erank, f"#{cols.index('url') + 1}", self._research_urls,
                               dbl=self._research_detail)

        bar = ttk.Frame(p)
        bar.pack(fill="x", padx=8, pady=(2, 4))
        ttk.Button(bar, text="评分口径与数据来源", command=self._research_method).pack(side="left")
        self.research_note = ttk.Label(bar, text="", style="Muted.TLabel")
        self.research_note.pack(side="left", padx=10)
        self._refresh_en_research()

    def _refresh_en_research(self):
        if not hasattr(self, "tree_erank"):
            return
        lang = self.research_lang.get()
        rows = [r for r in en_research.rows() if lang == "all" or r["lang"] == lang]
        self.tree_erank.delete(*self.tree_erank.get_children())
        self._research_urls.clear()
        self._research_rows.clear()
        for i, r in enumerate(rows, 1):
            iid = f"res{i}"
            self._research_rows[iid] = r
            self._research_urls[iid] = r["url"]
            local_txt = "—"
            if r.get("local"):
                try:
                    local_txt = "✅已下载" if self._dir_downloaded(downloader.source_name(r["repo"])) else r["local_label"]
                except Exception:
                    local_txt = r["local_label"]
            self.tree_erank.insert("", "end", iid=iid, tags=("lang-" + r["lang"],), values=(
                i, r["name"], r["lang_label"], r["kind"], r["stars"], r["license"], r["size"],
                r["score"], local_txt,
                r["url"].replace("https://", "")))
        n_en = sum(1 for r in rows if r["lang"] == "en")
        n_mix = sum(1 for r in rows if r["lang"] == "mix")
        n_local = sum(1 for r in rows if r.get("local"))
        self.research_note.configure(
            text=f"共 {len(rows)} 个模型（英文 {n_en} ｜ 中英混合 {n_mix}），"
                 f"其中 {n_local} 个在本软件有对应下载/试听条目（见「软件内可试听」列）")

    def _research_detail(self):
        sel = self.tree_erank.selection()
        r = self._research_rows.get(sel[0]) if sel else None
        if not r:
            return
        EntryDialog(self, en_research.detail_text(r), f"{r['name']} · 调研档案", url=r["url"])

    def _show_support_scope(self, _=None):
        """明确说明试听台能听哪些模型、听不了哪些模型（点试听台/档案页的提示文字打开）。"""
        n_zh = sum(1 for e in catalog.ALL if e["id"].startswith("hf-") and catalog.lang_of(e) == "zh")
        n_en = sum(1 for e in catalog.ALL if e["id"].startswith("hf-") and catalog.lang_of(e) == "en")
        n_mix = sum(1 for e in catalog.ALL if e["id"].startswith("hf-") and catalog.lang_of(e) == "mix")
        pre_zh = sum(1 for p in presets.ZH_PRESETS)
        pre_en = sum(1 for p in presets.EN_PRESETS if p[0].startswith("【英】"))
        pre_mix = sum(1 for p in presets.EN_PRESETS if p[0].startswith("【中英】"))
        lines = [
            "试听台支持范围：哪些模型能听，哪些听不了",
            "════════════════════════════════════════════",
            "试听台内置的是 sherpa-onnx（ONNX Runtime）纯 CPU 推理内核，只认「sherpa-onnx 结构的 ONNX 权重包」，",
            "不是 GitHub 上所有语音模型都能听。",
            "",
            "✅ 能试听（开箱即用：下载后点「试听当前模型」就出声，不用装 Python、不用配环境、不用显卡）",
            "需同时满足三条：",
            "  1）目录里有主模型 *.onnx + tokens.txt（多语种/多说话人还需要 voices.bin、lexicon-*.txt、dict/ 等）；",
            "  2）模型结构属于本软件已装配的七类：",
            "     · VITS / Piper：vits-piper-*（Piper 各音色）、vits-coqui-*、vits-inflect-*、vits-melo-*、MeloTTS ONNX 导出、中文 vits-* 等；",
            "     · Matcha-icefall（流匹配蒸馏）：matcha-icefall-*，需外挂 54 MB 声码器（软件自动下载补齐，与中/英文共用）；",
            "     · Kokoro：kokoro-multi-lang-*（多语种 / 中英混合，带 voices.bin + 词典）；",
            "     · KittenTTS：kitten-*-en-v0_8*（24 kHz、8 音色，英文词典用 exe 内置 CMU 词表自动补齐）；",
            "     · Supertonic / Supertonic 3：sherpa-onnx-supertonic-*-int8-*（44.1 kHz、10 音色，6 个 ONNX 分片 + voice.bin）；",
            "     · Pocket TTS：sherpa-onnx-pocket-tts-int8-*（24 kHz 克隆式，软件内置一段参考音，下载完直接听）；",
            "     · ZipVoice（克隆 / 声音复刻 · v1.6.0 新增）：sherpa-onnx-zipvoice-*-zh-en-emilia（24 kHz 中英双语零样本克隆，",
            "       只读英文参考音不够—— ZipVoice 必须同时给「参考音频 wav + 这段音频的逐字文本」；软件内置 16 段中英文参考音（含 12 段情绪参考音），",
            "       首次使用自动补下载 vocos_24khz.onnx（约 52 MB 声码器）与 lexicon-en-us.txt（约 6 MB 英文词典））；",
            "  3）有音素词典：仓库自带 lexicon*.txt 的直接用；英文 Piper / Coqui / Inflect / Kitten 不带词典的，",
            "     软件用内置 CMU 英文词典（压缩约 0.86 MB，随 exe 携带）首次试听时自动释放到模型目录。",
            "  · 以上七类都是纯 CPU ONNX（A 档扩展），共享底座 sherpa-onnx 2.0.2、numpy、onnx、soundfile、espeak-ng-data",
            "    与英文词典都已打进 exe，不需要另装 Python 包，也不需要显卡。",
            "",
            f"现在本软件里「开箱即用、实测有声」的 ONNX 模型：中文 {n_zh} 个、英文 {n_en} 个、中英混合 {n_mix} 个",
            f"（试听台左栏推荐：中文 {pre_zh} 个、英文 {pre_en} 个、中英混合 {pre_mix} 个；档案见「模型档案」页环境要求=开箱即用的行）。",
            f"克隆类（v1.6.0 新增第 7 页签「克隆 / 声音复刻」，与中文/英文/混合完全隔离）：可下载试听 {len(clone_catalog.DOWNLOADABLE)} 档"
            f"（ZipVoice 4 档：中文 / 中英混合克隆；Pocket TTS 2 档：英文克隆），仅档案·听不了 {len(clone_catalog.ARCHIVE_ONLY)} 条。",
            "情绪 / 台词（v1.7.0 新增第 8 页签「🎭 情绪 / 台词」，独立隔离）：先把文本逐句分析成情绪脚本（9 种情绪 / 强度 / 重读 / 语速 / 音高，可逐句改）；",
            "  · 当前 sherpa-onnx 模型没有原生情绪参数 → 用「近似效果」（语速、移调、重读词单独慢读加重、句间停顿、响度），界面明确标「近似效果，不是原生情绪」；",
            "  · 原生支持情绪 / 重读的模型（当前只做对照与标记预览，需独立引擎包，仍未内置）：KittenTTS 2（[joyful] <laugh> (((重读)))）、"
            "IndexTTS2/2.5（emo_vector / emo_alpha / emo_text / duration_factor）、CosyVoice（instruct）、Qwen3-TTS（自然语言指令）、fish-speech（括号标记）；",
            "  · 参考音库内置 16 段（4 段普通 + 12 段中英情绪参考音），ZipVoice 可直接用情绪参考音表达情绪。",
            "语言范围：中文模型读中文；英文模型读英文（数字自动转英文读法）；Melo / Kokoro / Matcha zh-en / ZipVoice 可中英混读。",
            "体积范围：约 16 MB（Inflect nano）～ 430 MB（Kokoro 多语种 fp32）；A 档新结构 28 MB（Kitten Nano）～ 198 MB（Pocket）。",
            "",
            "❌ 听不了（别浪费时间下载：下载了也跑不起来，档案里只作「参考档案」）",
            "  1）PyTorch / 其他框架源码工程，没有导出 ONNX：",
            "     GPT-SoVITS、ChatTTS、Fish-Speech、CosyVoice、F5-TTS、IndexTTS、Spark-TTS、Bert-VITS2、EmotiVoice、MegaTTS3、",
            "     PaddleSpeech（需自行导出）、StyleTTS2（需导出）、原版 VITS（需导出）、XTTS v2 / Bark、Chatterbox、",
            "     VibeVoice、VoxCPM、Qwen3-TTS、Dia、Orpheus-TTS；",
            "     （KittenTTS / Supertonic / Pocket / MeloTTS ONNX 已在 v1.5.0 接入 A 档，改用 sherpa-onnx 导出版即可听。）",
            "  2）大模型 / 克隆 / 对话类：参数量 0.5B～3B 以上、要 6～16 GB 显存（VibeVoice、VoxCPM、Qwen3-TTS、Dia、",
            "     Orpheus、Chatterbox 等）——不是蒸馏/量化小模型，CPU 跑不动。",
            "  3）ncnn 权重仓库（名字以 ncnn- 开头，文件是 .param/.bin）：本软件用 onnxruntime，不能直接跑 ncnn。",
            "  4）仓库里没有 .onnx 的（如 kokoro-en-v0_19 只有 PyTorch 权重），或只有代码没有权重。",
            "  5）仓库缺关键文件的：如 vits-piper-zh_CN-huayan-medium（没有 lexicon、没有可用音素数据，加载会报错）。",
            "  6）只贴单个 .onnx 直链、不带 tokens.txt 的，或压缩包里没有 tokens.txt 的——必须整包。",
            "  7）A 档（v1.5.0）已接入 Kitten / Supertonic / Pocket / MeloTTS ONNX；",
            "     Kitten / Supertonic / Pocket 的纯 ONNX 结构现在能听，但只读英文，且 Supertonic 需要 6 个 ONNX 分片齐全。",
            "",
            "🔍 三秒判断法",
            "  · 看「模型档案」的「环境要求」列：开箱即用（绿）= 能直接试听；需转 ONNX / 需显卡环境 = 听不了。",
            "  · 看「推荐模型」列表（试听台左栏 ②）：带【英】/【中英】标记的英文、中英混合模型和中文推荐都实测出声。",
            "  · 自己贴仓库：到 hf-mirror.com 看 Files，有 *.onnx + tokens.txt、不是 ncnn- 前缀、不是成堆 .pth/.safetensors → 大概率能听；",
            "    PyTorch 源码仓库在试听台粘贴会直接弹窗说明不能跑。",
            "  · 更细的官方模型清单：https://k2-fsa.github.io/sherpa/onnx/tts/index.html",
        ]
        dlg = tk.Toplevel(self)
        dlg.title("试听台支持范围：能听 / 听不了哪些模型")
        dlg.configure(bg=CARD)
        dlg.geometry("960x660")
        t = tk.Text(dlg, wrap="word", font=self.f_base, bd=0, padx=14, pady=12,
                    highlightthickness=1, highlightbackground="#e5e7eb")
        t.pack(fill="both", expand=True, padx=12, pady=12)
        t.insert("1.0", "\n".join(lines))
        self._tag_links(t, ["https://k2-fsa.github.io/sherpa/onnx/tts/index.html"])
        t.configure(state="disabled")
        ttk.Button(dlg, text="关闭", command=dlg.destroy).pack(pady=(0, 10))

    def _research_method(self):
        lines = [en_research.TITLE, f"数据截至 {en_research.UPDATED}", "",
                 "调研分（满分 100）= " + " + ".join(f"{lab} {m}" for _, lab, m in en_research.DIMS),
                 "· 自然度：参考公开盲听 Elo（TTS Arena 汇总）与第三方 MOS / 评测文章；",
                 "· 中文/混读：能否读中文或中英混排，中文是否母语可用；",
                 "· 轻量·CPU：参数量、是否官方 ONNX、普通笔记本 CPU 能否实时；",
                 "· 社区热度：GitHub 星标按对数分档（2026-12-19 用 api.github.com 实测）；",
                 "· 许可：MIT / Apache-2.0 满分，GPL / 非商用 / 未声明协议扣分。",
                 "调研分只用于横向选型参考，不等于本机实测；本机实测请用「实测榜」或「测评台」。", "",
                 "数据来源（点击网址在浏览器打开）："]
        for title, url in en_research.SOURCES:
            lines += [f"· {title}", f"  {url}"]
        dlg = tk.Toplevel(self)
        dlg.title("评分口径与数据来源")
        dlg.configure(bg=CARD)
        dlg.geometry("880x540")
        t = tk.Text(dlg, wrap="word", font=self.f_base, bd=0, padx=14, pady=12,
                    highlightthickness=1, highlightbackground="#e5e7eb")
        t.pack(fill="both", expand=True, padx=12, pady=12)
        t.insert("1.0", "\n".join(lines))
        self._tag_links(t, [u for _, u in en_research.SOURCES])
        t.configure(state="disabled")
        ttk.Button(dlg, text="关闭", command=dlg.destroy).pack(pady=(0, 10))

    def _build_en_rank_live(self, p):
        act = ttk.Frame(p)
        act.pack(fill="x", padx=8, pady=(6, 4))
        ttk.Label(act, text="英文 / 中英混合朗读模型·本机实测排行榜（单列，不与中文榜混排）",
                  style="Title.TLabel").pack(side="left")
        ttk.Label(p, text="综合分 = 速度25% + 准确(OOV 按词)25% + 稳定15% + 轻量15% + 盲听 Elo 20%；"
                          "只在英文/混合模型内部比较，未测评只展示档案信息。",
                  style="Muted.TLabel").pack(anchor="w", padx=8)

        bar = ttk.Frame(p)
        bar.pack(fill="x", padx=8, pady=(6, 4))
        ttk.Button(bar, text="刷新榜单", command=self._refresh_rank_en).pack(side="left")
        ttk.Button(bar, text="🎧 盲听 A/B（仅英/混，累加 Elo）", style="Accent.TButton",
                   command=self._blind_test_en).pack(side="left", padx=8)
        ttk.Button(bar, text="去英文测评台", command=self._goto_bench_en).pack(side="left")
        ttk.Button(bar, text="导出 HTML 报告", command=self._export_report_en).pack(side="left", padx=8)
        ttk.Label(bar, text="点「网址」列打开仓库，双击任意行看完整档案卡",
                  style="Muted.TLabel").pack(side="right")

        cols = ("rank", "name", "lang", "env", "engine", "sr", "size", "params", "rtf", "spk",
                "deploy", "lic", "stars", "gap", "score", "elo", "url")
        wrap = ttk.Frame(p)
        wrap.pack(fill="both", expand=True, padx=8)
        self.tree_rank_en = ttk.Treeview(wrap, columns=cols, show="headings", selectmode="browse")
        for col, txt, w, anchor in (("rank", "#", 36, "center"), ("name", "模型", 150, "w"),
                                    ("lang", "语言", 62, "center"), ("env", "环境", 78, "center"),
                                    ("engine", "引擎", 80, "w"), ("sr", "采样率", 66, "center"),
                                    ("size", "体积", 112, "w"), ("params", "参数M", 54, "e"),
                                    ("rtf", "RTF", 46, "e"), ("spk", "音色", 56, "w"),
                                    ("deploy", "三端", 74, "center"), ("lic", "商用", 76, "center"),
                                    ("stars", "★", 46, "e"), ("gap", "缺口分", 54, "e"),
                                    ("score", "综合分", 56, "e"), ("elo", "Elo", 48, "e"),
                                    ("url", "网址（点这列打开）", 170, "w")):
            self.tree_rank_en.heading(col, text=txt)
            self.tree_rank_en.column(col, width=w, anchor=anchor)
        self._rank_urls_en = {}
        sb = ttk.Scrollbar(wrap, orient="vertical", command=self.tree_rank_en.yview)
        sbx = ttk.Scrollbar(wrap, orient="horizontal", command=self.tree_rank_en.xview)
        self.tree_rank_en.configure(yscrollcommand=sb.set, xscrollcommand=sbx.set)
        self.tree_rank_en.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        sbx.pack(side="bottom", fill="x")
        self.tree_rank_en.tag_configure("lang-en", foreground="#1d4ed8")
        self.tree_rank_en.tag_configure("lang-mix", foreground="#7c3aed")
        self._bind_link_column(self.tree_rank_en, f"#{cols.index('url') + 1}", self._rank_urls_en,
                               dbl=self._rank_detail_en)

        self.rank_note_en = ttk.Label(p, text="", style="Muted.TLabel", wraplength=1180)
        self.rank_note_en.pack(anchor="w", padx=8, pady=(6, 10))
        self._refresh_rank_en()

    def _refresh_rank_en(self):
        if not hasattr(self, "tree_rank_en"):
            return
        self.tree_rank_en.delete(*self.tree_rank_en.get_children())
        rows = ranking.build_rows(bench.load_results(), scope="enmix")
        self.rank_rows_en = {r["repo"]: r for r in rows}
        self._rank_urls_en.clear()
        for i, r in enumerate(rows, 1):
            self._rank_urls_en[r["repo"]] = r["url"]
            self.tree_rank_en.insert("", "end", iid=r["repo"], tags=("lang-" + r["lang"],), values=(
                i, r["name"], r["lang_label"], r["env_label"], r["engine"], r["sr"], r["size"],
                "—" if r["params"] is None else f"{r['params']:.1f}",
                "—" if r["rtf"] is None else f"{r['rtf']:.2f}",
                r["speakers"], "  ".join([r["deploy"].get("exe", "—"), r["deploy"].get("apk", "—"),
                                          r["deploy"].get("web", "—")]),
                r["license"]["level"], r["stars"] or "-",
                "—" if r.get("oov_score") is None else f"{r['oov_score']:.1f}",
                "—" if r["score"] is None else f"{r['score']:.1f}",
                "—" if r["elo"] is None else f"{r['elo']:.0f}",
                catalog.short_url(r["url"], 27)))
        n_bench = sum(1 for r in rows if r["bench"])
        self.rank_note_en.configure(
            text=f"共 {len(rows)} 个英文/中英混合模型，其中 {n_bench} 个已有本机实测数据；"
                 f"英文模型缺口分按「英文单词」统计（词不在模型 lexicon 或内置 CMU 词表里算缺口），"
                 f"中英混合模型汉字按字、英文按词分别统计。RTF 为测评时线程数下的实测（默认自动）；"
                 f"「网址」列点一下打开仓库。网上口碑排名请看左边「调研榜」标签。")

    def _rank_detail_en(self):
        sel = self.tree_rank_en.selection()
        if not sel:
            return
        e = next((x for x in catalog.ALL if x["repo"] == sel[0]), None)
        if not e:
            r = getattr(self, "rank_rows_en", {}).get(sel[0])
            if r:
                EntryDialog(self, self._extra_rank_text(r), r["name"], url=r.get("url", ""))
            return
        EntryDialog(self, self._entry_card(e), e["name"], url=catalog.repo_url(e))

    def _blind_test_en(self):
        en_models = [m for m in self.models if (m["spec"].get("lang") or "zh") in ("en", "mix")]
        if len(en_models) < 2:
            messagebox.showinfo("提示", "盲听需要至少 2 个已下载的英文/中英混合模型。\n"
                                      "可在本页档案里下载 HF 行，或在试听台左栏推荐列表选【英】【中英】模型。")
            return
        self.blind = BlindDialog(self, en_models, config.threads_of(self.settings),
                                 on_result=self._blind_result, text=texts.LADDER_EN[2][1])

    def _goto_bench_en(self):
        self.nb.select(2)
        self.bench_scope.set("enmix")
        self._apply_bench_scope()

    # ---------------- 镜像与加速 ----------------
    # ================= v1.6.0 克隆 / 声音复刻（第 7 页签，与前面 6 个页签隔离） =================
    def _build_clone(self, tab):
        head = ttk.Frame(tab)
        head.pack(fill="x", padx=12, pady=(8, 2))
        ttk.Label(head, text="克隆 / 声音复刻：ZipVoice（中英混合克隆） · Pocket TTS（英文克隆）——独立目录、独立榜单、独立文本库",
                  style="Title.TLabel").pack(side="left")
        ttk.Label(tab, text="克隆模型必须有参考音频 wav；ZipVoice 还必须同时有「这段音频的逐字文本」，缺一不可。"
                            "软件内置 16 段参考音（4 段普通中英男女声 + 12 段中英情绪参考音，用软件自己的模型合成），"
                            "可导入 WAV / MP3 / FLAC 或现场录音替换；参考音建议 3–10 秒（2–15 秒可用，最长录 15 秒）。"
                            "标识：[克隆·混合] 紫色 = 中英混读，[克隆·英] 蓝色 = 只读英文；✅已下载 = 本地已下载完成。",
                  style="Muted.TLabel", wraplength=1250).pack(anchor="w", padx=12)

        self.clone_results = {}
        self._clone_ref_map = {}
        self._clone_model_map = {}
        self._clone_cat_map = {}
        self._clone_rank_map = {}
        self._clone_research_map = {}
        self._clone_urls = {}
        self._clone_research_urls = {}
        self._clone_cat_urls = {}
        self._clone_rank_urls = {}
        self._clone_dl_entry = None
        self._recorder = None
        self._clone_texts_list = []
        self._clone_custom_selected = -1

        self.clone_nb = ttk.Notebook(tab)
        self.clone_nb.pack(fill="both", expand=True, padx=8, pady=(4, 6))
        p_aud = ttk.Frame(self.clone_nb)
        self.clone_nb.add(p_aud, text="  克隆试听  ")
        p_cat = ttk.Frame(self.clone_nb)
        self.clone_nb.add(p_cat, text="  克隆目录（可下载）  ")
        p_rank = ttk.Frame(self.clone_nb)
        self.clone_nb.add(p_rank, text="  克隆排行榜  ")
        p_refs = ttk.Frame(self.clone_nb)
        self.clone_nb.add(p_refs, text="  参考音库  ")
        p_text = ttk.Frame(self.clone_nb)
        self.clone_nb.add(p_text, text="  克隆文本库  ")
        self._build_clone_audition(p_aud)
        self._build_clone_catalog(p_cat)
        self._build_clone_rank(p_rank)
        self._build_clone_refs(p_refs)
        self._build_clone_texts(p_text)
        try:
            clone.ensure_builtin()
        except Exception:
            pass
        self._refresh_clone_refs()
        self._refresh_clone_models()
        self._refresh_clone_catalog()
        self._refresh_clone_rank()

    # ---------- 克隆试听 ----------
    def _build_clone_audition(self, p):
        top = ttk.LabelFrame(p, text=" ① 选克隆模型 + 参考音 + 克隆文本 → 试听 ", padding=8)
        top.pack(fill="x", padx=8, pady=(6, 2))
        row1 = ttk.Frame(top)
        row1.pack(fill="x")
        ttk.Label(row1, text="克隆模型（只列已下载的 ZipVoice / Pocket TTS）:").pack(side="left")
        self.clone_model_var = tk.StringVar()
        self.cb_clone_model = ttk.Combobox(row1, textvariable=self.clone_model_var, state="readonly", width=62)
        self.cb_clone_model.pack(side="left", padx=6)
        self.cb_clone_model.bind("<<ComboboxSelected>>", self._on_clone_model_pick)
        ttk.Button(row1, text="刷新", width=6, command=self._refresh_clone_models).pack(side="left")
        ttk.Button(row1, text="↓ 去克隆目录下载模型", command=lambda: self.clone_nb.select(1)).pack(side="left", padx=6)

        row2 = ttk.Frame(top)
        row2.pack(fill="x", pady=(6, 0))
        ttk.Label(row2, text="参考音（音色）:").pack(side="left")
        self.clone_ref_var = tk.StringVar()
        self.cb_clone_ref = ttk.Combobox(row2, textvariable=self.clone_ref_var, state="readonly", width=44)
        self.cb_clone_ref.pack(side="left", padx=6)
        self.cb_clone_ref.bind("<<ComboboxSelected>>", self._on_clone_ref_pick)
        ttk.Button(row2, text="▶ 试听参考音", command=self._clone_preview_ref).pack(side="left")
        ttk.Button(row2, text="＋ 导入参考音", command=self._clone_import_ref).pack(side="left", padx=(6, 0))
        ttk.Button(row2, text="● 现场录音", command=self._clone_record_ref).pack(side="left", padx=(6, 0))
        ttk.Button(row2, text="打开参考音库", command=lambda: self.clone_nb.select(3)).pack(side="left", padx=(6, 0))

        self.clone_ref_hint = ttk.Label(top, text="", style="Muted.TLabel", wraplength=1180)
        self.clone_ref_hint.pack(anchor="w", pady=(4, 0))

        row3 = ttk.Frame(top)
        row3.pack(fill="both", expand=True, pady=(8, 0))
        lf = ttk.Frame(row3)
        lf.pack(side="left", fill="y")
        self.clone_text_cat = tk.StringVar(value="克隆·中文")
        for c in ("克隆·中文", "克隆·英文", "克隆·中英混合", "克隆·自定义"):
            ttk.Radiobutton(lf, text=c, value=c, variable=self.clone_text_cat,
                            command=self._clone_fill_texts).pack(anchor="w")
        mid = ttk.Frame(row3)
        mid.pack(side="left", fill="y", padx=(8, 4))
        self.lb_clone_items = tk.Listbox(mid, height=7, width=20, font=self.f_base, exportselection=False,
                                         activestyle="none", highlightthickness=1, highlightbackground="#d1d5db")
        self.lb_clone_items.pack(fill="y", expand=True)
        self.lb_clone_items.bind("<<ListboxSelect>>", self._on_clone_text_pick)
        rf = ttk.Frame(row3)
        rf.pack(side="left", fill="both", expand=True)
        self.clone_editor = tk.Text(rf, height=6, wrap="word", font=self.f_base, bd=0,
                                    highlightthickness=1, highlightbackground="#e5e7eb", padx=8, pady=6)
        self.clone_editor.pack(fill="both", expand=True)
        self.clone_editor.tag_configure("oov_drop", background="#fee2e2", foreground="#b91c1c")
        self.clone_editor.tag_configure("oov_weak", background="#ffedd5", foreground="#9a3412")
        self.clone_editor.bind("<KeyRelease>", self._clone_update_oov)
        meta = ttk.Frame(rf)
        meta.pack(fill="x", pady=(3, 0))
        self.lbl_clone_count = ttk.Label(meta, text="", style="Muted.TLabel")
        self.lbl_clone_count.pack(side="left")
        self.lbl_clone_oov = ttk.Label(meta, text="", style="Muted.TLabel", wraplength=860)
        self.lbl_clone_oov.pack(side="left", padx=10)

        act = ttk.Frame(p)
        act.pack(fill="x", padx=8, pady=(6, 2))
        self.btn_clone_test = ttk.Button(act, text="▶ 试听克隆（当前模型 + 当前参考音）", style="Accent.TButton",
                                         command=self._clone_test_current)
        self.btn_clone_test.pack(side="left")
        self.btn_clone_stop = ttk.Button(act, text="■ 停止", width=8, command=self._stop_all)
        self.btn_clone_stop.pack(side="left", padx=(8, 0))
        ttk.Button(act, text="打开输出文件夹", command=lambda: os.startfile(config.outputs_dir())).pack(side="left", padx=(8, 0))
        self.clone_status_lbl = ttk.Label(act, text="", style="Muted.TLabel")
        self.clone_status_lbl.pack(side="left", padx=10)

        cols = ("time", "model", "ref", "title", "dur", "gen", "rtf", "sim")
        wrap = ttk.Frame(p)
        wrap.pack(fill="both", expand=True, padx=8, pady=(2, 6))
        ttk.Label(wrap, text="克隆听感记录（双击任意一行重播）", style="Muted.TLabel").pack(anchor="w")
        self.tree_clone_res = ttk.Treeview(wrap, columns=cols, show="headings", height=5, selectmode="browse")
        for col, txt, w, anchor in (("time", "时间", 62, "center"), ("model", "克隆模型", 190, "w"),
                                    ("ref", "参考音（音色）", 150, "w"), ("title", "克隆文本", 120, "w"),
                                    ("dur", "时长", 62, "e"), ("gen", "合成耗时", 70, "e"),
                                    ("rtf", "RTF", 52, "e"), ("sim", "音色相似(近似)", 100, "e")):
            self.tree_clone_res.heading(col, text=txt)
            self.tree_clone_res.column(col, width=w, anchor=anchor)
        sb = ttk.Scrollbar(wrap, orient="vertical", command=self.tree_clone_res.yview)
        self.tree_clone_res.configure(yscrollcommand=sb.set)
        self.tree_clone_res.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        self.tree_clone_res.bind("<Double-1>", self._clone_replay_result)
        self._clone_fill_texts()

    def _refresh_clone_refs(self):
        """刷新参考音下拉框 + 参考音库表格（内置 4 段始终在前）。"""
        try:
            clone.ensure_builtin()
            refs = clone.list_refs()
        except Exception:
            refs = []
        self._clone_ref_map = {}
        displays = []
        is_first_refresh = not hasattr(self, "tree_refs")
        for r in refs:
            lang_label = {"zh": "中文", "en": "英文", "mix": "中英混合"}.get(r.get("lang"), "中文")
            disp = f"{r['name']}（{lang_label} · {float(r.get('duration') or 0):.1f}s · {r.get('source', '')}）"
            self._clone_ref_map[disp] = r
            displays.append(disp)
        if hasattr(self, "cb_clone_ref"):
            self.cb_clone_ref.configure(values=displays)
            cur_id = getattr(self, "clone_ref_id", "") or self.settings.get("clone_ref", "")
            chosen = next((d for d, r in self._clone_ref_map.items() if r["id"] == cur_id), "")
            if not chosen and displays:
                try:
                    eng = engine.get_clone_ref()
                    chosen = next((d for d, r in self._clone_ref_map.items() if eng and r["id"] == eng.get("id")), "")
                except Exception:
                    chosen = ""
            if not chosen and displays:
                chosen = displays[0]
            self.clone_ref_var.set(chosen)
            self._on_clone_ref_pick(None, quiet=True)
        if is_first_refresh:
            return
        # 参考音库表格
        try:
            self.tree_refs.delete(*self.tree_refs.get_children())
        except Exception:
            return
        self._refs_rows = {}
        for r in refs:
            iid = r["id"]
            self._refs_rows[iid] = r
            lang_label = {"zh": "中文", "en": "英文", "mix": "中英混合"}.get(r.get("lang"), "中文")
            txt = (r.get("text") or "").replace("\n", " ")
            self.tree_refs.insert("", "end", iid=iid, values=(
                r["name"], lang_label, f"{float(r.get('duration') or 0):.1f} 秒", f"{r.get('sr', '?')} Hz",
                r.get("source", ""), "✅内置" if r.get("builtin") else "我的",
                (txt[:34] + "…") if len(txt) > 34 else (txt or "（未填）")))
        # 保持选中
        sel = self.ref_sel_id if getattr(self, "ref_sel_id", "") in self._refs_rows else ""
        if not sel and refs:
            cur = self._clone_selected_ref()
            sel = cur.get("id", "") if cur else refs[0]["id"]
        if sel:
            try:
                self.tree_refs.selection_set(sel)
                self.tree_refs.see(sel)
                self._on_ref_select(None)
            except Exception:
                pass

    def _clone_selected_ref(self) -> dict:
        try:
            return self._clone_ref_map.get(self.clone_ref_var.get(), {}) or {}
        except Exception:
            return {}

    def _on_clone_ref_pick(self, _=None, quiet=False):
        r = self._clone_selected_ref()
        if not r:
            return
        self.clone_ref_id = r["id"]
        self.ref_sel_id = r["id"]
        try:
            self.settings["clone_ref"] = r["id"]
            config.save_settings(self.settings)
        except Exception:
            pass
        engine.set_clone_ref(r)
        self._clone_update_oov()
        self._clone_model_hint()

    def _clone_model_hint(self):
        m = self._clone_selected_model()
        r = self._clone_selected_ref()
        if not hasattr(self, "clone_ref_hint"):
            return
        if not m:
            self.clone_ref_hint.configure(text="还没有已下载的克隆模型：请到「克隆目录（可下载）」下载 ZipVoice 蒸馏 int8（首推，约 162 MB）或 Pocket TTS int8（约 94 MB）。")
            return
        spec = m["spec"]
        rtext = (r.get("text") or "").strip() if r else ""
        if spec.get("type") == "zipvoice":
            tip = (f"当前参考音「{r.get('name', '—')}」：{float(r.get('duration') or 0):.1f} 秒"
                   f"；参考文本 {len(rtext)} 字。ZipVoice 要求这段文本与音频逐字对应（不对应会读错/吞字）；"
                   "可在「参考音库」或下方参考文本里修改。")
        else:
            tip = "Pocket TTS 只需要参考音、不需要参考文本：软件用内置英文参考音播放（换参考音只影响“音色相似”对照分）。"
        self.clone_ref_hint.configure(text=tip)

    def _clone_fill_texts(self):
        cat = self.clone_text_cat.get()
        self._clone_custom_selected = -1
        if cat == "克隆·自定义":
            items = texts.clone_custom_items()
        else:
            items = texts.clone_items(cat)
        self._clone_texts_list = items
        try:
            self.lb_clone_items.delete(0, "end")
            for it in items:
                self.lb_clone_items.insert("end", it[0])
            if items:
                self.lb_clone_items.selection_set(0)
        except Exception:
            pass
        self._clone_load_text(0)

    def _on_clone_text_pick(self, _=None):
        sel = self.lb_clone_items.curselection()
        if sel:
            self._clone_load_text(sel[0])

    def _clone_load_text(self, idx: int):
        items = getattr(self, "_clone_texts_list", [])
        if not (0 <= idx < len(items)):
            return
        self._clone_custom_selected = idx if self.clone_text_cat.get() == "克隆·自定义" else -1
        try:
            self.clone_editor.delete("1.0", "end")
            self.clone_editor.insert("1.0", items[idx][1])
        except Exception:
            return
        self._clone_update_oov()

    def _clone_editor_lang(self) -> str:
        cat = self.clone_text_cat.get()
        if cat == "克隆·自定义":
            t = self.clone_editor.get("1.0", "end-1c")
            has_cjk = any("\u4e00" <= ch <= "\u9fff" for ch in t)
            has_en = any(("a" <= ch.lower() <= "z") for ch in t)
            return "mix" if (has_cjk and has_en) else ("en" if has_en else "zh")
        return texts.clone_category_lang(cat)

    def _clone_vocab(self, m: dict):
        if not m:
            return None
        try:
            key = m["dir"]
            cache = getattr(self, "_clone_vocab_cache", None)
            if cache is None:
                cache = self._clone_vocab_cache = {}
            if key not in cache:
                cache[key] = bench.load_vocab(m["dir"], m["spec"])
            return cache[key]
        except Exception:
            return None

    def _clone_update_oov(self, *_):
        """克隆文本 OOV 染色：ZipVoice/Pocket 词表缺的字或词直接标红（会静默跳过），橙=读音会残。"""
        if not hasattr(self, "clone_editor"):
            return
        try:
            self.clone_editor.tag_remove("oov_drop", "1.0", "end")
            self.clone_editor.tag_remove("oov_weak", "1.0", "end")
        except Exception:
            return
        text = self.clone_editor.get("1.0", "end-1c")
        n_cjk = sum(1 for ch in text if "\u4e00" <= ch <= "\u9fff")
        n_en = len(__import__("re").findall(r"[A-Za-z]+", text))
        self.lbl_clone_count.configure(text=f"{len(text.strip())} 字符（汉字 {n_cjk} · 英文词 {n_en}）")
        m = self._clone_selected_model()
        vocab = self._clone_vocab(m)
        if not m or not vocab or not text.strip():
            self.lbl_clone_oov.configure(text="")
            return
        lang = self._clone_editor_lang()
        if lang == "zh" and not vocab.get("chars"):
            self.lbl_clone_oov.configure(text="")
            return
        if lang == "en" and not (vocab.get("words") or bench.en_dict()):
            self.lbl_clone_oov.configure(text="")
            return
        n, rate, missing, marks = bench.count_oov(vocab, text, lang)
        for mk in marks:
            tag = "oov_drop" if mk["kind"] == "drop" else "oov_weak"
            self.clone_editor.tag_add(tag, f"1.0+{mk['i']}c", f"1.0+{mk['i'] + 1}c")
        if n:
            score, grade = bench.gap_score(rate)
            unit = {"en": "词", "mix": "字/词"}.get(lang, "字")
            self.lbl_clone_oov.configure(
                text=f"⚠ 当前克隆模型读不全 {n} {unit}：{'、'.join(missing)}（红底=词表没有会被静默跳过，橙底=读音会残）"
                     f"　｜　缺口分 {score}（{grade}）")
        else:
            self.lbl_clone_oov.configure(text="当前克隆模型词表能覆盖这段文本的全部字/词")

    def _refresh_clone_models(self):
        if not hasattr(self, "cb_clone_model"):
            return
        old = self.clone_model_var.get() if hasattr(self, "clone_model_var") else ""
        old_name = self._clone_model_map.get(old, {}).get("name", "") if self._clone_model_map else ""
        models = [m for m in self.models if m["spec"].get("type") in ("zipvoice", "pocket")]
        self._clone_model_map = {}
        disp_list = []
        for m in models:
            cloneable = m["spec"].get("type") == "zipvoice" or m["spec"].get("type") == "pocket"
            if not cloneable:
                continue
            disp = f"✅已下载 · {m['name']}（{detect.ENGINE_LABEL.get(m['spec'].get('type'), '')}）"
            self._clone_model_map[disp] = m
            disp_list.append(disp)
        self.cb_clone_model.configure(values=disp_list)
        pick = ""
        if old in disp_list:
            pick = old
        elif old_name:
            pick = next((d for d, m in self._clone_model_map.items() if m["name"] == old_name), "")
        if not pick and disp_list:
            zipv = next((d for d, m in self._clone_model_map.items() if m["spec"].get("type") == "zipvoice"), "")
            pick = zipv or disp_list[0]
        self.clone_model_var.set(pick)
        self._on_clone_model_pick(None)

    def _clone_selected_model(self) -> dict:
        try:
            return self._clone_model_map.get(self.clone_model_var.get(), {}) or {}
        except Exception:
            return {}

    def _on_clone_model_pick(self, _=None):
        m = self._clone_selected_model()
        if not m:
            self._clone_model_hint()
            self._clone_update_oov()
            return
        spec = m["spec"]
        cat_var = self.clone_text_cat
        if spec.get("type") == "pocket" and cat_var.get() in ("克隆·中文", "克隆·中英混合"):
            cat_var.set("克隆·英文")
            self._clone_fill_texts()
        elif spec.get("type") == "zipvoice" and cat_var.get() == "克隆·英文":
            cat_var.set("克隆·中英混合")
            self._clone_fill_texts()
        # 参考音：ZipVoice 默认用中文内置参考音；Pocket 用英文内置参考音（仅作相似度对照）
        r = self._clone_selected_ref()
        want_lang = "en" if spec.get("type") == "pocket" else "zh"
        if not r or r.get("lang") != want_lang:
            try:
                br = clone.best_ref(want_lang)
                if br:
                    disp = next((d for d, x in self._clone_ref_map.items() if x["id"] == br["id"]), "")
                    if disp:
                        self.clone_ref_var.set(disp)
                        self._on_clone_ref_pick(None, quiet=True)
            except Exception:
                pass
        self._clone_model_hint()
        self._clone_update_oov()

    def _clone_preview_ref(self):
        r = self._clone_selected_ref()
        if not r:
            messagebox.showinfo("提示", "参考音库是空的，请先点「＋ 导入参考音」或「● 现场录音」")
            return
        ok = player.play(r["path"])
        if ok:
            self.status(f"正在播放参考音：{r['name']}（{float(r.get('duration') or 0):.1f} 秒）", ACCENT)
        else:
            messagebox.showwarning("播放失败", f"参考音播放失败：{player.last_info().get('err', '')}")

    def _clone_test_current(self):
        if self.busy:
            return
        m = self._clone_selected_model()
        if not m:
            messagebox.showinfo("还没有克隆模型",
                                "还没有已下载的克隆模型。\n\n请到「克隆目录（可下载）」下载：\n"
                                "· ZipVoice 蒸馏 int8（首推，约 162 MB，中英混合克隆）\n"
                                "· Pocket TTS int8（约 94 MB，英文克隆）\n"
                                "下载完点「✅已下载」的模型，再回来点「▶ 试听克隆」。")
            self.clone_nb.select(1)
            return
        text = self.clone_editor.get("1.0", "end-1c").strip()
        if not text:
            messagebox.showinfo("提示", "克隆文本是空的：先在左边选一条文本，或在右边输入要克隆朗读的内容")
            return
        spec = m["spec"]
        r = self._clone_selected_ref()
        if spec.get("type") == "zipvoice":
            if not r:
                messagebox.showwarning("缺少参考音", "ZipVoice 需要参考音频：请先选一段参考音，或导入 / 现场录音。")
                return
            if not (r.get("text") or "").strip():
                messagebox.showwarning("缺少参考文本",
                                       f"ZipVoice 需要「参考文本」：\n\n请到「参考音库」选中「{r['name']}」，"
                                       "在「参考文本（与音频逐字对应）」框里把音频里念的字原样填上并点「保存参考文本」。")
                self.clone_nb.select(3)
                return
            engine.set_clone_ref(r)
        m_copy = {"name": m["name"], "dir": m["dir"], "spec": dict(spec)}
        title = "克隆·自定义"
        sel = self.lb_clone_items.curselection()
        if sel and 0 <= sel[0] < len(self._clone_texts_list):
            title = self._clone_texts_list[sel[0]][0]
        self._set_busy(True)
        try:
            self.btn_clone_test.configure(state="disabled")
        except Exception:
            pass
        self.cancel_evt.clear()
        self.progress.configure(value=0)
        self.clone_status_lbl.configure(text="准备克隆合成…")
        threads = config.threads_of(self.settings)
        lang = spec.get("lang") or "mix"

        def work():
            try:
                self.q.put(("clone_status", f"加载克隆模型 {m_copy['name']}…"))
                sp = dict(m_copy["spec"])
                err = engine.ensure_ready(m_copy["dir"], sp)
                if err:
                    raise RuntimeError(err)
                m_copy["spec"] = sp
                variants = list(sp.get("variants") or [])
                tts, chosen, errs = None, "", []
                for v in variants:
                    if self.cancel_evt.is_set():
                        break
                    try:
                        tts = engine.get_tts(m_copy["dir"], sp, v, threads)
                        chosen = v
                        break
                    except Exception as ve:
                        errs.append(f"{os.path.basename(v) or '默认'}：{ve}")
                if tts is None:
                    raise RuntimeError("；".join(errs) or "克隆模型加载失败")
                if sp["type"] == "zipvoice":
                    ref = engine.get_clone_ref()
                    ref_audio, ref_sr = clone.read_audio(ref["path"])
                    ref_name = ref.get("name", "参考音")
                else:
                    ref_audio, ref_sr = clone.read_audio(engine.pocket_ref_path())
                    ref_name = "Pocket 内置英文参考音"
                self.q.put(("clone_status", f"正在克隆合成（{m_copy['name']} · {os.path.basename(chosen)}）…"))

                def cb(pg):
                    self.q.put(("progress", pg, f"克隆合成中 {int(pg * 100)}%"))

                t0 = datetime.datetime.now()
                s2, sr2 = engine.synthesize(tts, text, 0, 1.0, cb, self.cancel_evt, lang=lang)
                dt = (datetime.datetime.now() - t0).total_seconds()
                if self.cancel_evt.is_set() and len(s2) == 0:
                    raise RuntimeError("已取消")
                qmsg = engine.synth_quality(s2, sr2)
                if qmsg:
                    raise RuntimeError(qmsg)
                sim = clone.color_similarity(ref_audio, ref_sr, s2, sr2)
                raw_peak = engine.peak_level(s2)
                s2, gain, _p = engine.boost_loudness(s2)
                dur = len(s2) / sr2
                stamp = datetime.datetime.now().strftime("%H%M%S")
                safe = downloader.sanitize(m_copy["name"])
                path = os.path.join(config.outputs_dir(), f"clone_{safe}_{stamp}.wav")
                engine.save_wav(s2, sr2, path)
                config.log(f"[克隆合成] {m_copy['name']} · 变体 {os.path.basename(chosen)} · 参考音 {ref_name} · "
                           f"采样率 {sr2} · 时长 {dur:.2f}s · 耗时 {dt:.2f}s · 音色相似(近似) {sim} → {path}")
                item = {"path": path, "model": m_copy["name"], "ref": ref_name, "title": title,
                        "dur": dur, "gen": dt, "rtf": dt / max(dur, 0.01), "sim": sim,
                        "samples": s2, "sr": sr2, "peak": raw_peak, "gain": gain,
                        "time": datetime.datetime.now().strftime("%H:%M:%S")}
                self.q.put(("clone_result", item))
                self.q.put(("clone_done", [item]))
            except Exception as e:
                config.log(f"[克隆合成失败] {m_copy['name']}：{e}")
                self.q.put(("clone_task_err", f"{m_copy['name']}：{e}"))
                self.q.put(("clone_done", []))

        threading.Thread(target=work, daemon=True).start()

    def _add_clone_result(self, item):
        iid = f"c{len(self.clone_results) + 1}"
        self.clone_results[iid] = item
        self.tree_clone_res.insert("", "end", iid=iid, values=(
            item["time"], item["model"], item["ref"], item["title"],
            f"{item['dur']:.2f}s", f"{item['gen']:.2f}s", f"{item['rtf']:.2f}", f"{item['sim']:.1f}"))
        self.tree_clone_res.selection_set(iid)
        self.tree_clone_res.see(iid)
        self.lbl_clone_result = getattr(self, "lbl_clone_result", None)

    def _clone_replay_result(self, _=None):
        sel = self.tree_clone_res.selection()
        if not sel:
            return
        item = self.clone_results.get(sel[0])
        if not item:
            return
        if player.play(item["path"]):
            self.status(f"正在重播（克隆）：{item['model']} · {item['title']} · {item['dur']:.1f} 秒", ACCENT)
        else:
            messagebox.showwarning("播放失败", player.last_info().get("err", ""))

    # ---------- 克隆目录（可下载） ----------
    def _build_clone_catalog(self, p):
        head = ttk.Frame(p)
        head.pack(fill="x", padx=8, pady=(6, 2))
        ttk.Label(head, text="克隆目录：下载后就能在「克隆试听」里出声（只收 sherpa-onnx 结构）",
                  style="Title.TLabel").pack(side="left")
        self.clone_lang_filter = tk.StringVar(value="all")
        for val, lab in (("all", "全部"), ("zh", "中文克隆"), ("en", "英文克隆"), ("mix", "中英混读克隆")):
            ttk.Radiobutton(head, text=lab, value=val, variable=self.clone_lang_filter,
                            command=self._refresh_clone_catalog).pack(side="left", padx=(8, 0))
        ttk.Label(p, text="标识：[克隆·混合] 紫色 = 中英混读（ZipVoice）；[克隆·英] 蓝色 = 只读英文（Pocket TTS）。"
                          "✅已下载 = 本地已下载完成。带「仅档案·听不了」的（GPT-SoVITS / CosyVoice / F5-TTS / IndexTTS / Spark-TTS / Chatterbox 等）"
                          "需要 PyTorch 或显卡，本软件跑不了，只作选型参考。",
                  style="Muted.TLabel", wraplength=1250).pack(anchor="w", padx=8)
        cols = ("name", "lang", "engine", "refs", "size", "lic", "research", "stars", "status", "url")
        wrap = ttk.Frame(p)
        wrap.pack(fill="both", expand=True, padx=8, pady=(4, 2))
        self.tree_clone_cat = ttk.Treeview(wrap, columns=cols, show="headings", selectmode="browse")
        for col, txt, w, anchor in (("name", "模型", 232, "w"), ("lang", "语言", 86, "center"),
                                    ("engine", "引擎", 168, "w"), ("refs", "参考音要求", 150, "w"),
                                    ("size", "体积", 150, "w"), ("lic", "许可", 108, "w"),
                                    ("research", "调研分", 52, "e"), ("stars", "★", 52, "e"),
                                    ("status", "状态", 92, "center"), ("url", "网址 / 权重地址（点这列打开）", 170, "w")):
            self.tree_clone_cat.heading(col, text=txt)
            self.tree_clone_cat.column(col, width=w, anchor=anchor)
        self.tree_clone_cat.tag_configure("lang-mix", foreground="#7c3aed")
        self.tree_clone_cat.tag_configure("lang-en", foreground="#1d4ed8")
        self.tree_clone_cat.tag_configure("lang-zh", foreground="#b45309")
        self.tree_clone_cat.tag_configure("archived", foreground="#6b7280")
        sb = ttk.Scrollbar(wrap, orient="vertical", command=self.tree_clone_cat.yview)
        sbx = ttk.Scrollbar(wrap, orient="horizontal", command=self.tree_clone_cat.xview)
        self.tree_clone_cat.configure(yscrollcommand=sb.set, xscrollcommand=sbx.set)
        self.tree_clone_cat.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        sbx.pack(side="bottom", fill="x")
        self._bind_link_column(self.tree_clone_cat, f"#{cols.index('url') + 1}", self._clone_cat_urls,
                               dbl=self._clone_cat_detail)
        self.tree_clone_cat.bind("<<TreeviewSelect>>", lambda e: self._clone_show_cat())

        self.clone_cat_text = tk.Text(p, height=7, wrap="word", font=self.f_base, bd=0,
                                      highlightthickness=1, highlightbackground="#e5e7eb", padx=10, pady=6)
        self.clone_cat_text.pack(fill="both", expand=False, padx=8, pady=(4, 0))

        btn = ttk.Frame(p)
        btn.pack(fill="x", padx=8, pady=6)
        self.btn_clone_dl = ttk.Button(btn, text="⬇ 下载并加入试听台（✅已下载 会自动跳过）", style="Accent.TButton",
                                       command=self._clone_download_selected)
        self.btn_clone_dl.pack(side="left")
        ttk.Button(btn, text="复制下载地址", command=self._clone_copy_url).pack(side="left", padx=(8, 0))
        ttk.Button(btn, text="打开网址", command=self._clone_open_url).pack(side="left", padx=(8, 0))
        self.btn_clone_bench = ttk.Button(btn, text="⚡ 实测所选克隆模型（写入克隆实测榜）",
                                          command=self._clone_bench_selected)
        self.btn_clone_bench.pack(side="left", padx=(8, 0))
        ttk.Button(btn, text="去克隆试听", command=lambda: self.clone_nb.select(0)).pack(side="left", padx=(8, 0))
        self.clone_dl_status = ttk.Label(p, text="", style="Muted.TLabel")
        self.clone_dl_status.pack(anchor="w", padx=10)

    def _refresh_clone_catalog(self):
        if not hasattr(self, "tree_clone_cat"):
            return
        flt = self.clone_lang_filter.get()
        self.tree_clone_cat.delete(*self.tree_clone_cat.get_children())
        self._clone_cat_map.clear()
        self._clone_cat_urls.clear()
        entries = clone_catalog.all_models()
        n_dl = 0
        for i, e in enumerate(entries):
            if flt != "all" and e.get("lang") != flt:
                continue
            iid = e.get("id") or f"cv-arch-{i}"
            self._clone_cat_map[iid] = e
            if e.get("downloadable"):
                if e.get("downloaded"):
                    n_dl += 1
                self._clone_cat_urls[iid] = e.get("weight_url") or e.get("archive", "")
                refs_txt = "参考音 + 逐字文本" if e.get("needs_text") else "只要参考音（不需要文本）"
                tag = ("lang-" + e.get("lang", "mix"),)
                vals = (clone_catalog.tagged_name(e), clone_catalog.LANG_LABEL.get(e.get("lang"), ""),
                        e.get("engine", ""), refs_txt, e.get("size_text", ""), e.get("license", ""),
                        clone_catalog.RESEARCH_SCORE.get(e["id"], 70), e.get("stars", 0),
                        e.get("status", ""), e.get("repo_url", "").replace("https://", ""))
            else:
                self._clone_cat_urls[iid] = e.get("url", "")
                refs_txt = "PyTorch / 显卡环境"
                tag = ("archived",)
                vals = (f"[克隆·{'英' if e.get('lang') == 'en' else '混合'}] {e['name']}", e.get("lang_label", ""),
                        e.get("kind", ""), refs_txt, e.get("size", ""), e.get("license", ""),
                        e.get("score", 0), e.get("stars", 0), "仅档案·听不了",
                        (e.get("url") or "").replace("https://", ""))
            self.tree_clone_cat.insert("", "end", iid=iid, tags=tag, values=vals)
        if not hasattr(self, "clone_dl_status"):
            return
        self.clone_dl_status.configure(
            text=f"共 {len(self._clone_cat_map)} 条（可下载试听 {len(clone_catalog.DOWNLOADABLE)} 档，其中本地 ✅已下载 {n_dl} 档；"
                 f"仅档案·听不了 {len(clone_catalog.ARCHIVE_ONLY)} 条）")

    def _clone_show_cat(self):
        sel = self.tree_clone_cat.selection()
        if not sel:
            return
        e = self._clone_cat_map.get(sel[0])
        if not e:
            return
        self._clone_dl_entry = e
        self.clone_cat_text.delete("1.0", "end")
        if e.get("downloadable"):
            txt = clone_rank._downloadable_detail(e)
            txt = txt.replace("下载地址：", "下载地址：")
            status_line = ("本地状态：✅已下载（可直接去「克隆试听」使用）" if e.get("downloaded")
                           else "本地状态：未下载（点下方「⬇ 下载并加入试听台」）")
            txt = txt.replace("定位：", status_line + "\n定位：")
        else:
            txt = clone_rank._archive_detail(e)
        self.clone_cat_text.insert("1.0", txt)
        self._tag_links(self.clone_cat_text, [self._clone_cat_urls.get(sel[0], "")])

    def _clone_cat_detail(self):
        sel = self.tree_clone_cat.selection()
        if not sel:
            return
        e = self._clone_cat_map.get(sel[0]) or {}
        url = self._clone_cat_urls.get(sel[0], "")
        text = self.clone_cat_text.get("1.0", "end-1c")
        EntryDialog(self, text, f"{e.get('name', '克隆模型')} · 克隆档案", url=url or None)

    def _clone_copy_url(self):
        sel = self.tree_clone_cat.selection()
        url = self._clone_cat_urls.get(sel[0]) if sel else ""
        if not url:
            messagebox.showinfo("提示", "先在表格里选一行")
            return
        self.clipboard_clear()
        self.clipboard_append(url)
        self.status(f"已复制：{url}", "#15803d")

    def _clone_open_url(self):
        sel = self.tree_clone_cat.selection()
        url = self._clone_cat_urls.get(sel[0]) if sel else ""
        if not url:
            messagebox.showinfo("提示", "先在表格里选一行")
            return
        self._open_url(url)

    def _clone_download_selected(self):
        if self.busy:
            return
        sel = self.tree_clone_cat.selection()
        e = self._clone_cat_map.get(sel[0]) if sel else None
        if not e:
            messagebox.showinfo("提示", "先在「克隆目录」表格里选一行模型")
            return
        if not e.get("downloadable"):
            messagebox.showinfo(
                "仅档案 · 听不了",
                f"{e['name']} 需要 PyTorch / 显卡环境，不是 sherpa-onnx 的 ONNX 结构，本软件下载了也跑不起来。\n\n"
                f"原因：{e.get('why', '')}\n仓库：{e.get('url') or '（无）'}\n\n"
                "想在软件内直接试听克隆，请在目录上半部分选 ZipVoice（中英混合克隆）或 Pocket TTS（英文克隆）。")
            return
        if clone_catalog.is_downloaded(e):
            msg = f"{clone_catalog.tagged_name(e)} 本地已下载完成（✅已下载），无需重复下载。"
            self.clone_dl_status.configure(text=msg)
            self.status(msg, "#15803d")
            self.clone_nb.select(0)
            self._select_clone_model_by_name(e["dir_name"])
            return
        entry = dict(e)
        self._set_busy(True)
        self.cancel_evt.clear()
        self.progress.configure(value=0)
        self.clone_dl_status.configure(text=f"准备下载 {entry['name']}（{entry['size_text']}）…")

        def work():
            try:
                self.q.put(("clone_status", f"下载 {entry['name']}：{entry['size_text']}"))
                self.q.put(("clone_dl_status", f"下载 {entry['name']}：{entry['size_text']}"))

                def cb(d, t):
                    self.q.put(("dl", d, t))
                    self.q.put(("clone_dl_status", f"下载 {entry['name']}：{d / 1e6:.1f} / {t / 1e6:.1f} MB（{min(d / max(t, 1), 1) * 100:.0f}%）"))

                dest = downloader.fetch_archive_as(entry["archive"], entry["dir_name"], cb, self.cancel_evt)
                if self.cancel_evt.is_set():
                    raise RuntimeError("已取消下载")
                if entry.get("engine_type") == "zipvoice":
                    self.q.put(("clone_status", "补齐 ZipVoice 共享文件：vocos_24khz.onnx（约 52 MB）+ lexicon-en-us.txt（约 6 MB）…"))
                    self.q.put(("clone_dl_status", "补齐 ZipVoice 共享文件：vocos_24khz.onnx（约 52 MB）+ lexicon-en-us.txt（约 6 MB）…"))

                    def cb2(d, t):
                        self.q.put(("clone_dl_status", f"补齐共享文件：{d / 1e6:.1f} / {t / 1e6:.1f} MB"))

                    err = downloader.ensure_zipvoice_assets(dest, cb2, self.cancel_evt)
                    if err:
                        raise RuntimeError(err)
                downloader.remember_source(entry["dir_name"], entry["archive"])
                spec = detect.detect(dest)
                if not spec.get("variants"):
                    raise RuntimeError("压缩包下载完了，但没有识别到可运行的 ONNX 权重（可能压缩包结构变了），请到「镜像与加速」换源重试")
                self.q.put(("clone_dl_done", entry["dir_name"], entry["id"], dest, entry["name"]))
            except Exception as ex:
                config.log(f"[克隆下载失败] {entry['name']}：{ex}")
                self.q.put(("clone_dl_err", str(ex)))

        threading.Thread(target=work, daemon=True).start()

    def _select_clone_model_by_name(self, name: str):
        for d, m in getattr(self, "_clone_model_map", {}).items():
            if m["name"] == name:
                self.clone_model_var.set(d)
                self._on_clone_model_pick(None)
                return True
        return False

    # ---------- 克隆排行榜 ----------
    def _build_clone_rank(self, p):
        nb = ttk.Notebook(p)
        nb.pack(fill="both", expand=True, padx=2, pady=(2, 2))
        t1 = ttk.Frame(nb)
        nb.add(t1, text="  克隆实测榜（本机 · ZipVoice / Pocket）  ")
        t2 = ttk.Frame(nb)
        nb.add(t2, text="  克隆调研榜（网络资料 · 可下载 + 仅档案）  ")
        self._build_clone_rank_live(t1)
        self._build_clone_rank_research(t2)

    def _build_clone_rank_live(self, p):
        head = ttk.Frame(p)
        head.pack(fill="x", padx=8, pady=(6, 2))
        ttk.Label(head, text="克隆实测榜（单独排序，不与中文榜 / 英文混合榜混排）", style="Title.TLabel").pack(side="left")
        self.clone_rank_scope = tk.StringVar(value="all")
        for val, lab in (("all", "全部克隆"), ("zh", "中文克隆"), ("en", "英文克隆"), ("mix", "中英混读克隆")):
            ttk.Radiobutton(head, text=lab, value=val, variable=self.clone_rank_scope,
                            command=self._refresh_clone_rank).pack(side="left", padx=(8, 0))
        ttk.Label(p, text="综合分（0–100）= 速度 RTF 20% + 缺口分(OOV，缺的字/词越少越高) 20% + 音色相似(近似) 20% + 稳定 15% + 轻量 10% + 盲听 Elo 15%。"
                          "「音色相似(近似)」= 参考音 vs 生成音的 对数 Mel 谱 均值/标准差 余弦（纯 numpy 近似指标，0–100，越高越像；不是专业说话人向量，只作参考）。"
                          "还没下载 / 没实测的显示「未实测」；点「⚡ 实测所选」可补测。",
                  style="Muted.TLabel", wraplength=1250).pack(anchor="w", padx=8)
        bar = ttk.Frame(p)
        bar.pack(fill="x", padx=8, pady=(4, 2))
        ttk.Button(bar, text="刷新榜单", command=self._refresh_clone_rank).pack(side="left")
        self.btn_clone_bench2 = ttk.Button(bar, text="⚡ 实测所选克隆模型（写入克隆榜）", style="Accent.TButton",
                                           command=self._clone_bench_selected)
        self.btn_clone_bench2.pack(side="left", padx=8)
        ttk.Button(bar, text="导出克隆榜 CSV", command=self._clone_export_csv).pack(side="left")
        ttk.Button(bar, text="去克隆试听", command=lambda: self.clone_nb.select(0)).pack(side="left", padx=8)
        ttk.Label(bar, text="点「网址」列打开仓库，双击任意行看完整档案卡", style="Muted.TLabel").pack(side="right")

        cols = ("rank", "name", "lang", "engine", "size", "rtf", "gap", "sim", "stab", "score", "elo", "research", "status", "url")
        wrap = ttk.Frame(p)
        wrap.pack(fill="both", expand=True, padx=8)
        self.tree_clone_rank = ttk.Treeview(wrap, columns=cols, show="headings", selectmode="browse")
        for col, txt, w, anchor in (("rank", "#", 34, "center"), ("name", "克隆模型", 236, "w"),
                                    ("lang", "语言", 92, "center"), ("engine", "引擎 / 底座", 176, "w"),
                                    ("size", "体积", 110, "e"), ("rtf", "RTF", 50, "e"),
                                    ("gap", "缺口分", 54, "e"), ("sim", "音色相似(近似)", 92, "e"),
                                    ("stab", "稳定抖动%", 68, "e"), ("score", "综合分", 58, "e"),
                                    ("elo", "Elo", 46, "e"), ("research", "调研分", 50, "e"),
                                    ("status", "状态", 84, "center"), ("url", "网址（点这列打开）", 170, "w")):
            self.tree_clone_rank.heading(col, text=txt)
            self.tree_clone_rank.column(col, width=w, anchor=anchor)
        self.tree_clone_rank.tag_configure("lang-zh", foreground="#b45309")
        self.tree_clone_rank.tag_configure("lang-en", foreground="#1d4ed8")
        self.tree_clone_rank.tag_configure("lang-mix", foreground="#7c3aed")
        self.tree_clone_rank.tag_configure("unmeasured", foreground="#6b7280")
        sb = ttk.Scrollbar(wrap, orient="vertical", command=self.tree_clone_rank.yview)
        sbx = ttk.Scrollbar(wrap, orient="horizontal", command=self.tree_clone_rank.xview)
        self.tree_clone_rank.configure(yscrollcommand=sb.set, xscrollcommand=sbx.set)
        self.tree_clone_rank.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        sbx.pack(side="bottom", fill="x")
        self._bind_link_column(self.tree_clone_rank, f"#{cols.index('url') + 1}", self._clone_rank_urls,
                               dbl=self._clone_rank_detail)
        self.clone_rank_note = ttk.Label(p, text="", style="Muted.TLabel", wraplength=1250)
        self.clone_rank_note.pack(anchor="w", padx=8, pady=(2, 4))

    def _refresh_clone_rank(self):
        if not hasattr(self, "tree_clone_rank"):
            return
        scope = self.clone_rank_scope.get()
        rows = clone_rank.build_rows(scope=scope)
        self.tree_clone_rank.delete(*self.tree_clone_rank.get_children())
        self._clone_rank_map.clear()
        self._clone_rank_urls.clear()
        for i, r in enumerate(rows, 1):
            iid = f"cr{i}"
            self._clone_rank_map[iid] = r
            url = r.get("url") or r.get("weight_url") or ""
            self._clone_rank_urls[iid] = url
            b = r.get("bench") or {}
            tags = ("lang-" + r.get("lang", "mix"),) if r.get("score") is not None else ("unmeasured",)
            self.tree_clone_rank.insert("", "end", iid=iid, tags=tags, values=(
                i, r["name"], r.get("lang_label", ""), f"{r.get('engine', '')} · {r.get('backbone', '')}",
                f"{float(r.get('size_mb') or 0):.1f} MB",
                "—" if r.get("rtf") is None else f"{r['rtf']:.2f}",
                "—" if r.get("gap") is None else f"{r['gap']:.1f}",
                "—" if r.get("sim") is None else f"{r['sim']:.1f}",
                "—" if not b else f"{(b.get('stability') or 0) * 100:.1f}",
                "未实测" if r.get("score") is None else f"{r['score']:.1f}",
                "—" if r.get("elo") is None else f"{r['elo']:.0f}",
                r.get("research_score") or "—", r.get("status", ""),
                (url or "").replace("https://", "")))
        n_measured = sum(1 for r in rows if r.get("score") is not None)
        self.clone_rank_note.configure(
            text=f"共 {len(rows)} 行，其中本机实测出分 {n_measured} 个；未实测的模型下载后在克隆试听里跑一次，"
                 "点「⚡ 实测所选克隆模型」即可写入克隆实测榜（单独存 data/clone_bench.json，不改原有榜数据）。")
        self._refresh_clone_research()

    def _clone_rank_detail(self):
        sel = self.tree_clone_rank.selection()
        r = self._clone_rank_map.get(sel[0]) if sel else None
        if not r:
            return
        b = r.get("bench") or {}
        lines = [
            f"{r['name']}　｜　{r.get('lang_label', '')}　｜　{r.get('engine', '')}",
            f"底座：{r.get('backbone', '—')}　｜　采样率：{r.get('sr', '—')}　｜　音色：{r.get('speakers', '克隆音色')}",
            f"体积：{r.get('size', '')}　｜　许可：{(r.get('license') or {}).get('level', '—') if isinstance(r.get('license'), dict) else r.get('license', '—')}"
            f"　｜　★ {r.get('stars', 0)}",
            f"仓库 / 来源：{r.get('repo_url') or r.get('url') or '—'}",
            f"参考音要求：{'参考音频 wav + 这段音频的逐字文本' if r.get('needs_text') else '只需要参考音频 wav（不需要文本）'}",
            f"定位：{r.get('positioning', '')}",
            f"短板：{r.get('short', '')}",
            "",
        ]
        if b:
            lines += [
                f"—— 本机实测（{b.get('ts', '')}，{b.get('threads', '?')} 线程，{b.get('variant', '')}）——",
                f"综合分：{r.get('score')}　｜　RTF 平均：{b.get('rtf_avg')}（最大 {b.get('rtf_max')}）　｜　首字延迟：{b.get('ttfa_ms')} ms",
                f"缺口分：{r.get('gap')}（缺口率 {b.get('oov_rate')}）　｜　音色相似(近似)：{r.get('sim')}　｜　稳定抖动：{(b.get('stability') or 0) * 100:.2f}%",
                f"音色相似说明：参考音 vs 生成音的 对数 Mel 谱均值/标准差 余弦，纯 numpy 近似指标（0–100），非专业说话人向量，仅作参考。",
                "",
                "逐句实测：",
            ]
            for it in b.get("rows", []):
                lines.append(f"  · {it.get('title', '')}：时长 {it.get('dur')}s，耗时 {it.get('gen')}s，RTF {it.get('rtf')}，"
                             f"音色相似 {it.get('sim')}，缺口 {it.get('oov', 0)} 处")
            if b.get("oov_words"):
                lines.append(f"  词表缺的字/词：{'、'.join(b['oov_words'][:30])}")
            lines.append("")
        else:
            lines += ["本机还没有实测数据：下载模型后在「克隆试听」里听一次，或点「⚡ 实测所选克隆模型」补测。", ""]
        lines += [f"调研分：{r.get('research_score', '—')}（选型参考，不是本机实测）"]
        EntryDialog(self, "\n".join(lines), f"{r.get('short_name', r['name'])} · 克隆实测档案", url=r.get("url") or None)

    def _build_clone_rank_research(self, p):
        head = ttk.Frame(p)
        head.pack(fill="x", padx=8, pady=(6, 2))
        ttk.Label(head, text=f"克隆调研榜（网上公开资料 + GitHub 星标整理 · {clone_catalog.RESEARCH_UPDATED}）",
                  style="Title.TLabel").pack(side="left")
        ttk.Label(p, text="调研分（0–100）= 自然度 / 音色还原 / 中文表现 / 轻量可跑 / 社区热度 / 许可 综合参考分（不是本机实测）。"
                          "「软件内状态」列：✅已下载 = 本地已有；可下载 = 克隆目录有下载条目；❌仅档案·听不了 = PyTorch/显卡类，本软件跑不了。"
                          "蓝色 = 英文克隆，紫色 = 中英混读克隆。",
                  style="Muted.TLabel", wraplength=1250).pack(anchor="w", padx=8)
        cols = ("rank", "name", "lang", "kind", "stars", "lic", "size", "score", "local", "url")
        wrap = ttk.Frame(p)
        wrap.pack(fill="both", expand=True, padx=8, pady=(4, 2))
        self.tree_clone_research = ttk.Treeview(wrap, columns=cols, show="headings", selectmode="browse")
        for col, txt, w, anchor in (("rank", "#", 34, "center"), ("name", "克隆模型", 236, "w"),
                                    ("lang", "语言", 90, "center"), ("kind", "类型", 190, "w"),
                                    ("stars", "★", 56, "e"), ("lic", "许可", 130, "w"),
                                    ("size", "体积 / 参数", 190, "w"), ("score", "调研分", 56, "e"),
                                    ("local", "软件内状态", 150, "w"), ("url", "GitHub 网址（点这列打开）", 210, "w")):
            self.tree_clone_research.heading(col, text=txt)
            self.tree_clone_research.column(col, width=w, anchor=anchor)
        self.tree_clone_research.tag_configure("lang-en", foreground="#1d4ed8")
        self.tree_clone_research.tag_configure("lang-mix", foreground="#7c3aed")
        sb = ttk.Scrollbar(wrap, orient="vertical", command=self.tree_clone_research.yview)
        sbx = ttk.Scrollbar(wrap, orient="horizontal", command=self.tree_clone_research.xview)
        self.tree_clone_research.configure(yscrollcommand=sb.set, xscrollcommand=sbx.set)
        self.tree_clone_research.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        sbx.pack(side="bottom", fill="x")
        self._bind_link_column(self.tree_clone_research, f"#{cols.index('url') + 1}", self._clone_research_urls,
                               dbl=self._clone_research_detail)
        bar = ttk.Frame(p)
        bar.pack(fill="x", padx=8, pady=(2, 4))
        ttk.Button(bar, text="评分口径与数据来源", command=self._clone_research_method).pack(side="left")
        ttk.Label(bar, text="双击任意行看定位、短板、为什么听不了；点「GitHub 网址」列直接在浏览器打开仓库",
                  style="Muted.TLabel").pack(side="left", padx=10)

    def _refresh_clone_research(self):
        if not hasattr(self, "tree_clone_research"):
            return
        scope = self.clone_rank_scope.get()
        rows = clone_rank.research_rows(scope=scope)
        self.tree_clone_research.delete(*self.tree_clone_research.get_children())
        self._clone_research_map.clear()
        self._clone_research_urls.clear()
        for i, r in enumerate(rows, 1):
            iid = f"crr{i}"
            self._clone_research_map[iid] = r
            self._clone_research_urls[iid] = r.get("url", "")
            self.tree_clone_research.insert("", "end", iid=iid, tags=("lang-" + r.get("lang", "mix"),), values=(
                i, r["name"], r.get("lang_label", ""), r.get("kind", ""), r.get("stars", 0),
                r.get("license", ""), r.get("size", ""), r.get("score", 0), r.get("local_label", ""),
                (r.get("url") or "").replace("https://", "")))

    def _clone_research_detail(self):
        sel = self.tree_clone_research.selection()
        r = self._clone_research_map.get(sel[0]) if sel else None
        if not r:
            return
        EntryDialog(self, r.get("detail", ""), f"{r['name']} · 克隆调研档案", url=r.get("url") or None)

    def _clone_research_method(self):
        lines = [
            "克隆 / 声音复刻 · 排行榜评分口径与数据来源",
            "════════════════════════════════════════════════",
            "",
            "一、克隆实测榜（本机真实跑出来的分数，单独存 data/clone_bench.json）",
            "综合分（0–100）= 速度 RTF 20% + 缺口分(OOV) 20% + 音色相似(近似) 20% + 稳定 15% + 轻量 10% + 盲听 Elo 15%",
            "· 速度 RTF：1 / (1 + 平均 RTF)，RTF 越小越快；",
            "· 缺口分：OOV 缺口率越低越高（缺的字/词会被静默跳过，在克隆文本里红底标出）；",
            "· 音色相似(近似)：参考音 vs 生成音的 25ms/10ms 对数 Mel 谱（40 带）均值+标准差 的余弦相似度（0–100）。",
            "  纯 numpy 计算，反映音高/共振峰/频谱包络的整体接近程度，不是专业说话人向量（embedding），只作参考；",
            "· 稳定：重复 2 次时长抖动（标准差/均值）越小越高；",
            "· 轻量：按模型体积（含共享声码器）折算；",
            "· 盲听 Elo：沿用本软件盲听 A/B 的 Elo 评分（没有记录时按 1500 中性分）。",
            "· 实测榜单独排序，不与中文榜、英文/混合榜混在一起。",
            "",
            "二、克隆调研榜（网上公开资料 + GitHub 星标，2026-12-19 采集）",
            "调研分 = 自然度 / 音色还原 / 中文表现 / 轻量可跑 / 社区热度 / 许可 综合参考分，满分 100。",
            "· 可下载（克隆目录）= sherpa-onnx 2.0.2 能直接跑的 ONNX 克隆模型：ZipVoice 4 档 + Pocket TTS 2 档；",
            "· 仅档案·听不了 = PyTorch 工程、需显卡、或社区 ONNX 未被 sherpa-onnx 支持：GPT-SoVITS、CosyVoice(2/3)、",
            "  IndexTTS(1.5/2.5)、F5-TTS、Chatterbox(多语种/Turbo)、Spark-TTS、Fish-Speech、VoxCPM、OpenVoice、XTTS v2、",
            "  Bark、Tortoise、Zonos、OmniVoice、MOSS-TTS / dots.tts。",
            "调研分只用于横向选型参考，不等于本机实测。",
            "",
            "数据来源（点击网址在浏览器打开）：",
        ]
        for title, url in clone_catalog.RESEARCH_SOURCES:
            lines += [f"· {title}", f"  {url}"]
        dlg = tk.Toplevel(self)
        dlg.title("克隆榜 · 评分口径与数据来源")
        dlg.configure(bg=CARD)
        dlg.geometry("920x620")
        t = tk.Text(dlg, wrap="word", font=self.f_base, bd=0, padx=14, pady=12,
                    highlightthickness=1, highlightbackground="#e5e7eb")
        t.pack(fill="both", expand=True, padx=12, pady=12)
        t.insert("1.0", "\n".join(lines))
        self._tag_links(t, [u for _, u in clone_catalog.RESEARCH_SOURCES])
        t.configure(state="disabled")
        ttk.Button(dlg, text="关闭", command=dlg.destroy).pack(pady=(0, 10))

    def _clone_export_csv(self):
        rows = clone_rank.build_rows(scope=self.clone_rank_scope.get())
        path = os.path.join(config.outputs_dir(), f"克隆实测榜_{datetime.datetime.now().strftime('%Y%m%d_%H%M')}.csv")
        try:
            clone_rank.export_csv(path, rows)
            self.status(f"已导出：{path}", "#15803d")
            messagebox.showinfo("导出成功", f"已导出克隆实测榜：\n{path}")
        except Exception as e:
            messagebox.showerror("导出失败", str(e))

    def _clone_bench_selected(self):
        if self.busy:
            return
        # 选择来源：克隆实测榜选中行 → 克隆目录选中行 → 克隆试听当前模型
        entry, root_dir, name = None, "", ""
        try:
            sel = self.tree_clone_rank.selection()
            if sel:
                r = self._clone_rank_map.get(sel[0])
                if r:
                    e = clone_catalog.by_id(r.get("id", ""))
                    if e:
                        entry, root_dir, name = e, clone_catalog.local_dir(e), e["name"]
        except Exception:
            pass
        if entry is None:
            try:
                sel2 = self.tree_clone_cat.selection()
                e2 = self._clone_cat_map.get(sel2[0]) if sel2 else None
                if e2 and e2.get("downloadable"):
                    entry, root_dir, name = e2, clone_catalog.local_dir(e2), e2["name"]
            except Exception:
                pass
        if entry is None:
            m = self._clone_selected_model()
            if m:
                root_dir, name = m["dir"], m["name"]
        if not root_dir:
            messagebox.showinfo("提示", "先在「克隆实测榜 / 克隆目录」选中模型（或在「克隆试听」里选好模型）再点实测")
            return
        if not os.path.isdir(root_dir):
            messagebox.showinfo("还没下载", f"选中的克隆模型还没下载：\n{root_dir}\n请先在「克隆目录」点「⬇ 下载并加入试听台」。")
            return
        if entry is not None and entry.get("engine_type") == "pocket":
            texts4bench = [tuple(x) for x in texts.clone_items("克隆·英文")[:3]]
        else:
            texts4bench = [tuple(texts.clone_items("克隆·中文")[0]), tuple(texts.clone_items("克隆·英文")[0]),
                           tuple(texts.clone_items("克隆·中英混合")[0])]
        ref = self._clone_selected_ref()
        if entry is None or entry.get("engine_type") == "zipvoice":
            if not ref or not (ref.get("text") or "").strip():
                messagebox.showwarning("缺少参考音 / 参考文本",
                                       "实测 ZipVoice 需要参考音 + 逐字参考文本：\n请先在「克隆试听」或「参考音库」选一段带文本的参考音。")
                return
            engine.set_clone_ref(ref)
        self._set_busy(True)
        self.cancel_evt.clear()
        self.progress.configure(value=0)
        threads = config.threads_of(self.settings)
        key = (entry["dir_name"] if entry is not None else os.path.basename(root_dir))
        ref_path = (ref.get("path", "") if ref else "")

        def work():
            try:
                self.q.put(("clone_status", f"正在实测克隆模型：{name}（{len(texts4bench)} 句，约 10–60 秒）…"))
                spec = detect.detect(root_dir)
                res = clone_rank.bench_clone(
                    root_dir, spec, texts4bench, ref_path=ref_path, threads=max(2, threads), repeats=2,
                    progress=lambda i, n, t: self.q.put(("progress", i / max(n, 1), f"克隆实测：{t}（{i + 1}/{n}）")),
                    cancel=self.cancel_evt)
                self.q.put(("clone_bench_done", key, name, res))
            except Exception as ex:
                config.log(f"[克隆实测失败] {name}：{ex}")
                self.q.put(("clone_bench_done", key, name, {"ok": False, "error": str(ex)}))

        threading.Thread(target=work, daemon=True).start()

    # ---------- 参考音库 ----------
    def _build_clone_refs(self, p):
        ttk.Label(p, text="参考音库：内置 16 段（4 段普通中英男女声 + 12 段情绪参考音：中/英各 平静·开心·生气·悲伤·惊讶·温柔，用软件自己的模型合成，✅内置）+ 自己导入或现场录制的参考音。"
                          "要求：wav / mp3 / flac / ogg（m4a 需系统装有 ffmpeg）；单声道自动转换；建议 3–10 秒、2–15 秒可用，超过 20 秒自动截到 15 秒；"
                          "ZipVoice 必须把下面「参考文本」填成与音频逐字对应的文字；Pocket TTS 不需要文本。",
                  style="Muted.TLabel", wraplength=1250).pack(anchor="w", padx=8, pady=(6, 2))
        cols = ("name", "lang", "dur", "sr", "source", "kind", "text")
        wrap = ttk.Frame(p)
        wrap.pack(fill="both", expand=True, padx=8, pady=(4, 2))
        self.tree_refs = ttk.Treeview(wrap, columns=cols, show="headings", selectmode="browse", height=8)
        for col, txt, w, anchor in (("name", "参考音名称", 170, "w"), ("lang", "语种", 56, "center"),
                                    ("dur", "时长", 66, "center"), ("sr", "采样率", 74, "center"),
                                    ("source", "来源", 190, "w"), ("kind", "标识", 70, "center"),
                                    ("text", "参考文本（前 34 字）", 480, "w")):
            self.tree_refs.heading(col, text=txt)
            self.tree_refs.column(col, width=w, anchor=anchor)
        sb = ttk.Scrollbar(wrap, orient="vertical", command=self.tree_refs.yview)
        self.tree_refs.configure(yscrollcommand=sb.set)
        self.tree_refs.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        self.tree_refs.bind("<<TreeviewSelect>>", self._on_ref_select)

        box = ttk.LabelFrame(p, text=" 参考文本（与选中的参考音频逐字对应；ZipVoice 必填，Pocket TTS 可留空） ", padding=6)
        box.pack(fill="x", padx=8, pady=(4, 2))
        self.ref_text_box = tk.Text(box, height=4, wrap="word", font=self.f_base, bd=0,
                                    highlightthickness=1, highlightbackground="#e5e7eb", padx=8, pady=5)
        self.ref_text_box.pack(fill="x")
        self.lbl_ref_info = ttk.Label(box, text="", style="Muted.TLabel", wraplength=1200)
        self.lbl_ref_info.pack(anchor="w", pady=(3, 0))

        btn = ttk.Frame(p)
        btn.pack(fill="x", padx=8, pady=6)
        ttk.Button(btn, text="▶ 试听所选参考音", command=self._clone_preview_ref_selected).pack(side="left")
        ttk.Button(btn, text="设为克隆试听当前参考音", style="Accent.TButton",
                   command=self._ref_set_current).pack(side="left", padx=(8, 0))
        ttk.Button(btn, text="💾 保存参考文本", command=self._ref_save_text).pack(side="left", padx=(8, 0))
        self.btn_clone_import = ttk.Button(btn, text="⬆ 导入 WAV / MP3 / FLAC / OGG…", command=self._clone_import_ref)
        self.btn_clone_import.pack(side="left", padx=(8, 0))
        self.btn_clone_record = ttk.Button(btn, text="● 现场录音（最长 15 秒）", command=self._clone_record_ref)
        self.btn_clone_record.pack(side="left", padx=(8, 0))
        ttk.Button(btn, text="🗑 删除（仅自建）", command=self._ref_delete).pack(side="left", padx=(8, 0))
        ttk.Button(btn, text="刷新", command=self._refresh_clone_refs).pack(side="left", padx=(8, 0))
        self.lbl_ref_status = ttk.Label(p, text="", style="Muted.TLabel", wraplength=1250)
        self.lbl_ref_status.pack(anchor="w", padx=10)
        self._refs_rows = {}

    def _ref_selected(self) -> dict:
        try:
            sel = self.tree_refs.selection()
            return self._refs_rows.get(sel[0], {}) if sel else {}
        except Exception:
            return {}

    def _on_ref_select(self, _=None):
        r = self._ref_selected()
        if not r:
            return
        self.ref_sel_id = r["id"]
        self.ref_text_box.delete("1.0", "end")
        self.ref_text_box.insert("1.0", r.get("text") or "")
        ck = clone.validate_audio_file(r["path"], r.get("text") or "", r.get("lang") or "zh") \
            if hasattr(clone, "validate_audio_file") else None
        info = f"「{r['name']}」 {float(r.get('duration') or 0):.1f} 秒 · {r.get('sr', '?')} Hz · {r.get('source', '')}"
        if r.get("builtin"):
            info += " · ✅内置（随 exe 打包；可改文本或导入新参考音替换，不会删除内置段）"
        if ck:
            if ck.get("errors"):
                info += "　⚠ " + "；".join(ck["errors"])
            elif ck.get("warnings"):
                info += "　⚠ " + "；".join(ck["warnings"])
            else:
                info += "　✔ 体检通过"
        self.lbl_ref_info.configure(text=info)

    def _clone_preview_ref_selected(self):
        r = self._ref_selected()
        if not r:
            messagebox.showinfo("提示", "先在表格里选中一段参考音")
            return
        if player.play(r["path"]):
            self.status(f"正在播放参考音：{r['name']}（{float(r.get('duration') or 0):.1f} 秒）", ACCENT)
        else:
            messagebox.showwarning("播放失败", player.last_info().get("err", ""))

    def _ref_set_current(self):
        r = self._ref_selected()
        if not r:
            messagebox.showinfo("提示", "先在表格里选中一段参考音")
            return
        disp = next((d for d, x in self._clone_ref_map.items() if x["id"] == r["id"]), "")
        if disp:
            self.clone_ref_var.set(disp)
        self._on_clone_ref_pick(None)
        self.status(f"已设为克隆试听当前参考音：{r['name']}", "#15803d")

    def _ref_save_text(self):
        r = self._ref_selected()
        if not r:
            messagebox.showinfo("提示", "先在表格里选中一段参考音")
            return
        text = self.ref_text_box.get("1.0", "end-1c").strip()
        clone.update_text(r["id"], text)
        self._refresh_clone_refs()
        self._clone_update_oov()
        # 更新当前参考音（如果正是它）
        cur = self._clone_selected_ref()
        if cur and cur.get("id") == r["id"]:
            r2 = clone.get_ref(r["id"])
            if r2:
                engine.set_clone_ref(r2)
        self.lbl_ref_status.configure(text=f"已保存「{r['name']}」的参考文本（{len(text)} 字）。ZipVoice 会按这段文本对齐参考音。")
        self.status(f"参考文本已保存：{r['name']}", "#15803d")

    def _ref_delete(self):
        r = self._ref_selected()
        if not r:
            return
        if r.get("builtin"):
            messagebox.showinfo("内置参考音", "内置的 4 段参考音不能删除（可以覆盖它的文本，或导入 / 录音一段新的参考音来替换）。")
            return
        if not messagebox.askyesno("删除参考音", f"确定删除自定义参考音「{r['name']}」吗？\n（只删除 data/clone_refs 里这段 wav 与文本，不影响模型）"):
            return
        clone.delete_ref(r["id"])
        self.ref_sel_id = ""
        self._refresh_clone_refs()
        self.lbl_ref_status.configure(text=f"已删除：{r['name']}")

    def _clone_import_ref(self):
        paths = filedialog.askopenfilenames(
            title="导入参考音（WAV / MP3 / FLAC / OGG）",
            filetypes=[("音频文件", "*.wav *.mp3 *.flac *.ogg"), ("WAV", "*.wav"), ("MP3", "*.mp3"),
                       ("FLAC", "*.flac"), ("OGG", "*.ogg"), ("所有文件", "*.*")])
        if not paths:
            return
        last_res, errs = None, []
        for path in paths:
            self.status(f"处理参考音：{os.path.basename(path)}…", ACCENT)
            try:
                # 先解码校验时长，再问文本
                x, sr = clone.read_audio(path)
                dur = len(x) / float(sr) if sr else 0
                default_text = ""
                cur = self._clone_selected_ref()
                cat = self.clone_text_cat.get()
                items = texts.clone_items(cat) if cat != "克隆·自定义" else texts.clone_custom_items()
                if cur and cur.get("lang") in ("zh", "en", "mix"):
                    pass
                if items:
                    pass
                text = simpledialog.askstring(
                    "参考文本",
                    f"已读取：{os.path.basename(path)}（{dur:.1f} 秒，{sr} Hz）\n\n"
                    "请输入这段音频里「逐字对应」的文字（ZipVoice 必需；Pocket TTS 可留空直接确定）：",
                    initialvalue=default_text, parent=self)
                if text is None:
                    continue  # 用户取消
                res = clone.import_file(path, name=os.path.splitext(os.path.basename(path))[0],
                                        text=text, lang="", auto_lang=True)
                last_res = res
            except Exception as ex:
                errs.append(f"{os.path.basename(path)}：{ex}")
        self._refresh_clone_refs()
        if last_res:
            e = last_res["entry"]
            disp = next((d for d, x in self._clone_ref_map.items() if x["id"] == e["id"]), "")
            if disp:
                self.clone_ref_var.set(disp)
            self._on_clone_ref_pick(None)
            ck = last_res.get("check") or {}
            msgs = list(ck.get("errors", [])) + list(ck.get("warnings", []))
            self.lbl_ref_status.configure(text=f"已导入参考音：{e['name']}（{e['duration']} 秒）" +
                                               ("　⚠ " + "；".join(msgs) if msgs else "　✔ 体检通过"))
            self.status(f"参考音导入成功：{e['name']}（{e['duration']} 秒）", "#15803d")
            if msgs:
                messagebox.showwarning("参考音体检提醒",
                                       f"已导入「{e['name']}」（{e['duration']} 秒）。\n\n提醒：\n· " + "\n· ".join(msgs) +
                                       ("\n\n" if not (e.get('text') or '').strip() else "\n\nZipVoice 使用时请确认参考文本与音频逐字对应。"))
        if errs:
            messagebox.showerror("部分文件导入失败", "\n\n".join(errs[:4]))

    def _clone_record_ref(self):
        if getattr(self, "_recorder", None) and getattr(self._recorder, "active", False):
            messagebox.showinfo("提示", "已经在录音中，请先点录音窗口的「停止并保存」")
            return
        cur = self._clone_selected_ref()
        cat_lang = (cur or {}).get("lang", "zh")
        sample = texts.clone_items("克隆·中文")[0][1] if cat_lang != "en" else texts.clone_items("克隆·英文")[0][1]

        dlg = tk.Toplevel(self)
        dlg.title("现场录音 · 参考文献（建议 3–10 秒，最长 15 秒自动停）")
        dlg.configure(bg=CARD)
        dlg.geometry("640x360")
        dlg.transient(self)
        dlg.grab_set()
        ttk.Label(dlg, text="① 点「开始录音」对着麦克风朗读下面这段话（自然语速读清楚）：",
                  style="Title.TLabel", wraplength=600).pack(anchor="w", padx=14, pady=(12, 2))
        ttk.Label(dlg, text=sample, style="Muted.TLabel", wraplength=600, foreground="#111827").pack(anchor="w", padx=14)
        info_row = ttk.Frame(dlg)
        info_row.pack(fill="x", padx=14, pady=(8, 0))
        time_lbl = ttk.Label(info_row, text="已录 0.0 秒（最少 2 秒，推荐 3–10 秒，到 15 秒自动停止）", style="Title.TLabel")
        time_lbl.pack(side="left")
        form = ttk.Frame(dlg)
        form.pack(fill="x", padx=14, pady=(8, 0))
        ttk.Label(form, text="参考文本（逐字对应，ZipVoice 必填）:").grid(row=0, column=0, sticky="w")
        txt_var = tk.StringVar(value=sample)
        ttk.Entry(form, textvariable=txt_var, width=58).grid(row=1, column=0, columnspan=2, sticky="we", pady=(2, 6))
        ttk.Label(form, text="保存名称:").grid(row=2, column=0, sticky="w")
        name_var = tk.StringVar(value="我的录音")
        ttk.Entry(form, textvariable=name_var, width=30).grid(row=3, column=0, sticky="w", pady=(2, 0))
        state = {"rec": None, "stop": False, "auto": None, "dlg": dlg, "saved": False}
        self._rec_dlg_state = state

        def tick():
            if not dlg.winfo_exists():
                return
            rec = state.get("rec")
            if rec is None:
                return
            el = rec.elapsed()
            time_lbl.configure(text=f"● 正在录音… 已录 {el:.1f} 秒（最少 2 秒，推荐 3–10 秒，到 15 秒自动停止）")
            if el >= clone.REC_MAX_SEC and not state["stop"]:
                finish(auto=True)
                return
            state["auto"] = dlg.after(100, tick)

        def start():
            if state.get("rec") is not None:
                return
            try:
                rec = clone.Recorder()
                rec.start()
            except Exception as ex:
                messagebox.showerror("无法开始录音",
                                     f"{ex}\n\n可改用「导入」上传手机或录音笔录好的 WAV / MP3 文件。", parent=dlg)
                return
            state["rec"] = rec
            self._recorder = rec
            btn_start.configure(state="disabled")
            btn_stop.configure(state="normal")
            tick()

        def finish(auto=False):
            if state.get("stop"):
                return
            state["stop"] = True
            rec = state.get("rec")
            if rec is None:
                return
            if state.get("auto"):
                try:
                    dlg.after_cancel(state["auto"])
                except Exception:
                    pass
            tmp = os.path.join(config.outputs_dir(), "_clone_rec.wav")
            os.makedirs(config.outputs_dir(), exist_ok=True)
            try:
                dur = rec.stop(tmp)
            except Exception as ex:
                messagebox.showerror("保存录音失败", str(ex), parent=dlg)
                return
            state["rec"] = None
            self._recorder = None
            if dur < clone.MIN_SEC:
                btn_start.configure(state="normal")
                btn_stop.configure(state="disabled")
                state["stop"] = False
                messagebox.showwarning("录音太短",
                                       f"只录到 {dur:.1f} 秒，太短了（最少 {clone.MIN_SEC:.0f} 秒，推荐 3–10 秒）。\n请再点「开始录音」重录。",
                                       parent=dlg)
                return
            try:
                res = clone.save_recording(tmp, txt_var.get().strip(), name_var.get().strip(),
                                           lang=("en" if not any("\u4e00" <= ch <= "\u9fff" for ch in txt_var.get()) else
                                                 ("mix" if any("a" <= ch.lower() <= "z" for ch in txt_var.get()) else "zh")))
            except Exception as ex:
                messagebox.showerror("保存失败", str(ex), parent=dlg)
                state["stop"] = False
                state["rec"] = None
                btn_start.configure(state="normal")
                btn_stop.configure(state="disabled")
                return
            state["saved"] = True
            try:
                os.remove(tmp)
            except Exception:
                pass
            e = res["entry"]
            try:
                dlg.destroy()
            except Exception:
                pass
            self._refresh_clone_refs()
            disp = next((d for d, x in self._clone_ref_map.items() if x["id"] == e["id"]), "")
            if disp:
                self.clone_ref_var.set(disp)
            self._on_clone_ref_pick(None)
            ck = res.get("check") or {}
            msgs = list(ck.get("errors", [])) + list(ck.get("warnings", []))
            auto_tip = "（到 15 秒自动停止）" if auto else ""
            self.lbl_ref_status.configure(text=f"录音已保存为参考音：{e['name']}（{e['duration']} 秒）{auto_tip}" +
                                               ("　⚠ " + "；".join(msgs) if msgs else "　✔ 体检通过"))
            self.status(f"现场录音已保存：{e['name']}（{e['duration']} 秒）", "#15803d")
            if msgs:
                messagebox.showwarning("参考音体检提醒", f"录音已保存（{e['duration']} 秒）。\n\n提醒：\n· " + "\n· ".join(msgs),
                                       parent=self)

        def cancel():
            rec = state.get("rec")
            if rec is not None:
                try:
                    rec.abort()
                except Exception:
                    pass
                state["rec"] = None
                self._recorder = None
            try:
                dlg.destroy()
            except Exception:
                pass

        btns = ttk.Frame(dlg)
        btns.pack(fill="x", padx=14, pady=14)
        btn_start = ttk.Button(btns, text="● 开始录音", style="Accent.TButton", command=start)
        btn_start.pack(side="left")
        btn_stop = ttk.Button(btns, text="■ 停止并保存", command=lambda: finish(auto=False), state="disabled")
        btn_stop.pack(side="left", padx=(8, 0))
        ttk.Button(btns, text="取消", command=cancel).pack(side="left", padx=(8, 0))
        ttk.Label(btns, text="提示：第一次录音若失败，请到 Windows 设置 → 隐私和安全性 → 麦克风 允许桌面应用访问麦克风",
                  style="Muted.TLabel", wraplength=230).pack(side="left", padx=10)
        dlg.protocol("WM_DELETE_WINDOW", cancel)

    # ---------- 克隆文本库 ----------
    def _build_clone_texts(self, p):
        ttk.Label(p, text="克隆测试文本库（与中文 / 英文 / 混合朗读的文本库物理分开，单独存 data/clone_custom_texts.json）："
                          "中文 4 条 · 英文 4 条 · 中英混合 4 条。选中左侧文本可在右侧修改，或另存为「克隆·自定义」；"
                          "克隆试听时按当前克隆模型的词表把读不了的字/词标红。",
                  style="Muted.TLabel", wraplength=1250).pack(anchor="w", padx=8, pady=(6, 2))
        body = ttk.Frame(p)
        body.pack(fill="both", expand=True, padx=8, pady=(4, 2))
        lf = ttk.Frame(body)
        lf.pack(side="left", fill="y")
        self.ctext_cat = tk.StringVar(value="克隆·中文")
        for c in ("克隆·中文", "克隆·英文", "克隆·中英混合", "克隆·自定义"):
            ttk.Radiobutton(lf, text=c, value=c, variable=self.ctext_cat,
                            command=self._ctext_fill).pack(anchor="w")
        mid = ttk.Frame(body)
        mid.pack(side="left", fill="y", padx=(8, 6))
        self.lb_ctext_items = tk.Listbox(mid, height=14, width=24, font=self.f_base, exportselection=False,
                                         activestyle="none", highlightthickness=1, highlightbackground="#d1d5db")
        self.lb_ctext_items.pack(fill="y", expand=True)
        self.lb_ctext_items.bind("<<ListboxSelect>>", self._ctext_pick)
        rf = ttk.Frame(body)
        rf.pack(side="left", fill="both", expand=True)
        self.ctext_editor = tk.Text(rf, height=10, wrap="word", font=self.f_base, bd=0,
                                    highlightthickness=1, highlightbackground="#e5e7eb", padx=8, pady=6)
        self.ctext_editor.pack(fill="both", expand=True)
        self.lbl_ctext_info = ttk.Label(rf, text="", style="Muted.TLabel")
        self.lbl_ctext_info.pack(anchor="w", pady=(3, 0))
        btn = ttk.Frame(p)
        btn.pack(fill="x", padx=8, pady=(4, 8))
        ttk.Button(btn, text="💾 保存为「克隆·自定义」", style="Accent.TButton",
                   command=self._ctext_save_custom).pack(side="left")
        ttk.Button(btn, text="删除选中的自定义文本", command=self._ctext_del_custom).pack(side="left", padx=(8, 0))
        ttk.Button(btn, text="用这条文本去克隆试听", command=self._ctext_use_in_audition).pack(side="left", padx=(8, 0))
        self.lbl_ctext_status = ttk.Label(p, text="", style="Muted.TLabel")
        self.lbl_ctext_status.pack(anchor="w", padx=10)
        self._ctext_list = []
        self._ctext_fill()

    def _ctext_fill(self):
        cat = self.ctext_cat.get()
        items = texts.clone_custom_items() if cat == "克隆·自定义" else texts.clone_items(cat)
        self._ctext_list = items
        self.lb_ctext_items.delete(0, "end")
        for it in items:
            self.lb_ctext_items.insert("end", it[0])
        if items:
            self.lb_ctext_items.selection_set(0)
            self.ctext_editor.delete("1.0", "end")
            self.ctext_editor.insert("1.0", items[0][1])
            self.lbl_ctext_info.configure(text=f"共 {len(items)} 条 · {cat}")
        else:
            self.ctext_editor.delete("1.0", "end")
            self.lbl_ctext_info.configure(text="还没有自定义克隆文本：在右侧输入内容后点「保存为克隆·自定义」")

    def _ctext_pick(self, _=None):
        sel = self.lb_ctext_items.curselection()
        if not sel or not (0 <= sel[0] < len(self._ctext_list)):
            return
        self.ctext_editor.delete("1.0", "end")
        self.ctext_editor.insert("1.0", self._ctext_list[sel[0]][1])

    def _ctext_save_custom(self):
        body = self.ctext_editor.get("1.0", "end-1c").strip()
        if not body:
            messagebox.showinfo("提示", "文本是空的")
            return
        title = simpledialog.askstring("保存克隆自定义文本", "给这条文本起个名字（留空自动编号）：", parent=self) or ""
        try:
            texts.add_clone_custom(title, body)
        except Exception as e:
            messagebox.showerror("保存失败", str(e))
            return
        self.ctext_cat.set("克隆·自定义")
        self._ctext_fill()
        self.lbl_ctext_status.configure(text="已保存到「克隆·自定义」（data/clone_custom_texts.json）")
        self._clone_fill_texts()

    def _ctext_del_custom(self):
        if self.ctext_cat.get() != "克隆·自定义":
            messagebox.showinfo("提示", "只能删除「克隆·自定义」里的文本（内置的 12 条克隆文本请保留）")
            return
        sel = self.lb_ctext_items.curselection()
        if not sel:
            return
        if not messagebox.askyesno("删除文本", f"确定删除克隆自定义文本「{self._ctext_list[sel[0]][0]}」吗？"):
            return
        texts.remove_clone_custom(sel[0])
        self._ctext_fill()
        self._clone_fill_texts()

    def _ctext_use_in_audition(self):
        sel = self.lb_ctext_items.curselection()
        if not sel:
            return
        title, body = self._ctext_list[sel[0]]
        self.clone_text_cat.set(self.ctext_cat.get())
        self._clone_fill_texts()
        items = self._clone_texts_list
        for i, it in enumerate(items):
            if it[1] == body:
                self.lb_clone_items.selection_clear(0, "end")
                self.lb_clone_items.selection_set(i)
                self._clone_load_text(i)
                break
        self.clone_nb.select(0)
        self._clone_update_oov()

    def _build_mirrors(self, tab):
        head = ttk.Frame(tab)
        head.pack(fill="x", padx=12, pady=(10, 4))
        ttk.Label(head, text="国内下载加速：镜像清单 + 现测速度 + 可直接复制的模型链接",
                  style="Title.TLabel").pack(anchor="w")
        ttk.Label(head, text=mirrors.NOTE, style="Muted.TLabel", wraplength=1150).pack(anchor="w")

        cols = ("name", "kind", "addr", "note", "ping", "speed", "state")
        wrap = ttk.Frame(tab)
        wrap.pack(fill="both", expand=True, padx=12, pady=(6, 0))
        self.tree_mirror = ttk.Treeview(wrap, columns=cols, show="headings", selectmode="browse", height=8)
        for col, txt, w, anchor in (("name", "镜像", 150, "w"), ("kind", "用途", 76, "center"),
                                    ("addr", "地址", 250, "w"), ("note", "说明", 470, "w"),
                                    ("ping", "延迟ms", 66, "e"), ("speed", "速度KB/s", 76, "e"),
                                    ("state", "状态", 70, "center")):
            self.tree_mirror.heading(col, text=txt)
            self.tree_mirror.column(col, width=w, anchor=anchor)
        sb = ttk.Scrollbar(wrap, orient="vertical", command=self.tree_mirror.yview)
        self.tree_mirror.configure(yscrollcommand=sb.set)
        self.tree_mirror.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        for i, m in enumerate(mirrors.MIRRORS):
            self.tree_mirror.insert("", "end", iid=f"m{i}", values=(
                m["name"], {"hf": "HF 端点", "gh": "GitHub 代理", "web": "网页"}.get(m["kind"], m["kind"]),
                m.get("endpoint") or m.get("home") or "—", m["note"], "—", "—", "未测"))

        act = ttk.Frame(tab)
        act.pack(fill="x", padx=12, pady=8)
        ttk.Button(act, text="测速全部", style="Accent.TButton",
                   command=self._mirror_test_all).pack(side="left")
        ttk.Button(act, text="测速选中", command=self._mirror_test_one).pack(side="left", padx=8)
        ttk.Button(act, text="复制地址", command=self._mirror_copy).pack(side="left")
        ttk.Button(act, text="设为下载源", command=self._mirror_apply).pack(side="left", padx=8)
        ttk.Button(act, text="打开主页", command=self._mirror_open).pack(side="left")

        link = ttk.LabelFrame(tab, text=" 生成可复制的模型链接（自动带上各镜像） ", padding=8)
        link.pack(fill="x", padx=12, pady=(0, 10))
        r1 = ttk.Frame(link)
        r1.pack(fill="x")
        ttk.Label(r1, text="仓库名").pack(side="left")
        self.var_link_repo = tk.StringVar(value="")
        e = ttk.Entry(r1, textvariable=self.var_link_repo, width=52)
        e.pack(side="left", padx=6)
        e.bind("<Return>", lambda ev: self._make_links())
        ttk.Button(r1, text="生成链接", command=self._make_links).pack(side="left")
        ttk.Button(r1, text="复制选中", command=self._copy_link).pack(side="left", padx=8)
        self.lb_links = tk.Listbox(link, height=6, font=self.f_small, bd=0,
                                   highlightthickness=1, highlightbackground="#e5e7eb")
        self.lb_links.pack(fill="x", pady=(6, 0))

    def _mirror_selected(self):
        sel = self.tree_mirror.selection()
        if not sel:
            return None
        return mirrors.MIRRORS[int(sel[0][1:])]

    def _mirror_test_all(self):
        if getattr(self, "_testing_mirror", False):
            return
        self._testing_mirror = True
        self.status("正在测速（每个镜像拉 256 KB 样本）…", ACCENT)
        items = list(enumerate(mirrors.MIRRORS))

        def work():
            for i, m in items:
                res = mirrors.speed_test(m)
                self.q.put(("mirror_speed", i, res))
            self.q.put(("mirror_done", None))

        threading.Thread(target=work, daemon=True).start()

    def _mirror_test_one(self):
        m = self._mirror_selected()
        if not m:
            return
        idx = mirrors.MIRRORS.index(m)
        self.status(f"测速：{m['name']}…", ACCENT)

        def work():
            self.q.put(("mirror_speed", idx, mirrors.speed_test(m)))

        threading.Thread(target=work, daemon=True).start()

    def _mirror_apply_speed(self, idx, res):
        iid = f"m{idx}"
        if not self.tree_mirror.exists(iid):
            return
        if res.get("ok") is None:
            state, color = "无需测", "#6b7280"
        elif res.get("ok"):
            state, color = "可用", "#15803d"
        else:
            state, color = "失败", "#b91c1c"
        vals = list(self.tree_mirror.item(iid, "values"))
        vals[4] = res.get("ms") or "—"
        vals[5] = f"{res.get('kbps', 0):.0f}" if res.get("ok") else "—"
        vals[6] = state
        self.tree_mirror.item(iid, values=vals, tags=(state,))
        self.tree_mirror.tag_configure("可用", foreground=color)
        self.tree_mirror.tag_configure("失败", foreground=color)
        self.tree_mirror.tag_configure("无需测", foreground=color)

    def _mirror_copy(self):
        m = self._mirror_selected()
        if not m:
            return
        addr = m.get("endpoint") or m.get("home") or ""
        self.clipboard_clear()
        self.clipboard_append(addr)
        self.status(f"已复制：{addr}", "#15803d")

    def _mirror_open(self):
        m = self._mirror_selected()
        if not m:
            return
        url = m.get("home") or m.get("endpoint")
        if not url:
            return
        try:
            import webbrowser
            webbrowser.open(url)
        except Exception as e:
            messagebox.showerror("打开失败", str(e))

    def _mirror_apply(self):
        m = self._mirror_selected()
        if not m:
            return
        if m["kind"] != "hf":
            messagebox.showinfo("提示", "只有 HF 端点能直接设为下载源。GitHub 代理会在下载 GitHub 仓库时自动尝试。")
            return
        self.endpoint_var.set(m["endpoint"])
        self.settings["endpoint"] = m["endpoint"]
        config.save_settings(self.settings)
        self.status(f"下载源已切换为 {m['endpoint']}", "#15803d")

    def _make_links(self):
        repo = self.var_link_repo.get().strip()
        if not repo:
            messagebox.showinfo("提示", "填一个仓库名，例如 csukuangfj/vits-zh-hf-fanchen-C")
            return
        self.lb_links.delete(0, "end")
        for label, url in mirrors.hf_links(repo):
            self.lb_links.insert("end", f"{label}　{url}")
        self.status("已生成，选中一行点「复制选中」", "#15803d")

    def _copy_link(self):
        sel = self.lb_links.curselection()
        if not sel:
            return
        text = self.lb_links.get(sel[0])
        url = text.split("　")[-1].strip()
        self.clipboard_clear()
        self.clipboard_append(url)
        self.status(f"已复制：{url}", "#15803d")

    # ---------------- 评分 ----------------
    def _rate_selected(self):
        iid, item = self._selected_result()
        if not item:
            messagebox.showinfo("提示", "先在听感记录里选一条")
            return
        ScoreDialog(self, item, on_save=lambda s, note: self._save_rating(iid, item, s, note))

    def _save_rating(self, iid, item, score, note):
        item["score"] = score
        self.tree_res.set(iid, "score", str(score))
        csv_path = os.path.join(config.outputs_dir(), "听感评分.csv")
        new = not os.path.exists(csv_path)
        with open(csv_path, "a", newline="", encoding="utf-8-sig") as f:
            w = csv.writer(f)
            if new:
                w.writerow(["时间", "模型", "文本", "时长(s)", "合成耗时(s)", "RTF", "评分", "备注", "音频文件"])
            w.writerow([item["time"], item["model"], item["title"], f"{item['dur']:.2f}",
                        f"{item['gen']:.2f}", f"{item['rtf']:.2f}", score, note, item["path"]])
        self.status(f"已记录评分：{item['model']} → {score} 分", "#15803d")


# ================= v1.7.0 第 8 页签：情绪 / 台词（A 档，完全独立） =================
    EMO_TEXTS = [
        ("中文·惊喜", "太好了！我们终于赶上了。"),
        ("中文·生气", "你这样做真的太过分了！请你立刻停止，不要再找任何借口！"),
        ("中文·悲伤", "对不起，我来晚了。有些话还没来得及说，你就已经离开了。"),
        ("中文·温柔", "晚安，亲爱的。别怕，我就在这里陪着你，好好休息吧。"),
        ("中文·紧张", "快躲起来！是他要来了！千万不能出声！"),
        ("中文·沉思", "也许，这就是命运吧。很多年以后，我才明白那天的意义。"),
        ("English·gentle", "Good night, my dear. Don't worry, I am right here with you."),
        ("English·excited", "We finally made it! I can't believe we actually won the championship!"),
    ]

    def _build_emotion(self, tab):
        env_def = emotion.env_defaults()
        self.emo_segments = []
        self._emo_sel = -1
        self._emo_model_map = {}
        self._emo_ref_map = {}
        self.emo_results = {}
        self._emo_errs = []
        self._emo_native_dlg = None
        self._emo_native_text = {}

        head = ttk.Frame(tab)
        head.pack(fill="x", padx=12, pady=(8, 2))
        ttk.Label(head, text="情绪 / 台词（A 档）：逐句文本情绪分析 → 可编辑情绪脚本 → 当前试听模型近似合成 + 原生支持模型对照",
                  style="Title.TLabel").pack(side="left")
        ttk.Label(tab, text="本页与中文 / 英文混合 / 克隆页签完全隔离：只处理本页的脚本与模型选择，不影响原来的文本库、排行榜和克隆参考音。"
                            "⚠ 当前 sherpa-onnx 底座（VITS / Matcha / Kokoro / Kitten0.8 / Supertonic / Pocket / ZipVoice）没有原生情绪参数："
                            "本页用「近似效果」——语速、音高（重采样移调）、重读词（单独慢读 + 升高 + 加响）、句间停顿、响度；"
                            "不是原生情绪。要真正的喜怒哀乐自由切换，需 IndexTTS2 / KittenTTS 2 等独立引擎包（点「原生标记预览」看同一脚本怎么传给它们）。",
                  style="Muted.TLabel", wraplength=1250).pack(anchor="w", padx=12)

        # 两个子页签：A 档（近似，进程内 ONNX）/ B·C 档（引擎包，子进程原生情绪），互不干扰
        self.emo_nb = ttk.Notebook(tab)
        self.emo_nb.pack(fill="both", expand=True, padx=6, pady=(2, 4))
        pA = ttk.Frame(self.emo_nb)
        pB = ttk.Frame(self.emo_nb)
        self.emo_nb.add(pA, text=" ① 情绪脚本（A 档 · 近似合成，已装 ONNX 模型） ")
        self.emo_nb.add(pB, text=" ② 情绪引擎包（B/C 档 · 原生情绪，需单独下载） ")
        self._build_emo_packs(pB)

        # ① 模型 + 文本
        top = ttk.LabelFrame(pA, text=" ① 选试听模型 + 文本 → 分析成情绪脚本（可逐句修改） ", padding=6)
        top.pack(fill="x", padx=8, pady=(4, 2))
        row1 = ttk.Frame(top)
        row1.pack(fill="x")
        ttk.Label(row1, text="试听模型（已下载的都可以）:").pack(side="left")
        self.emo_model_var = tk.StringVar()
        self.cb_emo_model = ttk.Combobox(row1, textvariable=self.emo_model_var, state="readonly", width=52)
        self.cb_emo_model.pack(side="left", padx=6)
        self.cb_emo_model.bind("<<ComboboxSelected>>", self._on_emo_model_pick)
        ttk.Button(row1, text="刷新", width=6, command=self._refresh_emo_models).pack(side="left")
        ttk.Label(row1, text="  克隆参考音（仅 ZipVoice 用）:").pack(side="left", padx=(10, 0))
        self.emo_ref_var = tk.StringVar()
        self.cb_emo_ref = ttk.Combobox(row1, textvariable=self.emo_ref_var, state="readonly", width=30)
        self.cb_emo_ref.pack(side="left", padx=4)
        self.cb_emo_ref.bind("<<ComboboxSelected>>", lambda e: None)
        ttk.Button(row1, text="▶ 试听参考音", command=self._emo_preview_ref).pack(side="left")

        row2 = ttk.Frame(top)
        row2.pack(fill="x", pady=(5, 0))
        ttk.Label(row2, text="预设台词:").pack(side="left")
        self.emo_preset_var = tk.StringVar(value=self.EMO_TEXTS[0][0])
        cb_pre = ttk.Combobox(row2, textvariable=self.emo_preset_var, state="readonly", width=16,
                              values=[x[0] for x in self.EMO_TEXTS])
        cb_pre.pack(side="left", padx=6)
        cb_pre.bind("<<ComboboxSelected>>", lambda e: self._emo_preset_fill())
        ttk.Button(row2, text="填入到文本框", command=self._emo_preset_fill).pack(side="left")
        self.lbl_emo_hint = ttk.Label(row2, text="", style="Muted.TLabel", wraplength=780)
        self.lbl_emo_hint.pack(side="left", padx=12)

        edf = ttk.Frame(top)
        edf.pack(fill="x", pady=(5, 0))
        self.emo_editor = tk.Text(edf, height=2, wrap="word", font=self.f_base, bd=0,
                                  highlightthickness=1, highlightbackground="#e5e7eb", padx=8, pady=5)
        self.emo_editor.pack(fill="x")
        self.emo_editor.insert("1.0", self.EMO_TEXTS[0][1])

        row3 = ttk.Frame(top)
        row3.pack(fill="x", pady=(5, 0))
        ttk.Button(row3, text="① 分析文本 → 情绪脚本", style="Accent.TButton",
                   command=self._emo_analyze).pack(side="left")
        ttk.Button(row3, text="导入脚本 JSON", command=self._emo_import_json).pack(side="left", padx=(8, 0))
        ttk.Button(row3, text="导出脚本 JSON", command=self._emo_export_json).pack(side="left", padx=(6, 0))
        ttk.Button(row3, text="复制脚本 JSON", command=self._emo_copy_json).pack(side="left", padx=(6, 0))
        self.lbl_emo_script_info = ttk.Label(row3, text="", style="Muted.TLabel")
        self.lbl_emo_script_info.pack(side="left", padx=10)

        # ② 脚本表 + 编辑面板
        mid = ttk.Frame(pA)
        mid.pack(fill="x", padx=8, pady=(2, 0))
        tw = ttk.Frame(mid)
        tw.pack(side="left", fill="both", expand=True)
        cols = ("idx", "text", "emotion", "intensity", "emphasis", "rate", "pitch", "pause")
        self.tree_emo = ttk.Treeview(tw, columns=cols, show="headings", height=5, selectmode="browse")
        for col, txt, w, anchor in (("idx", "#", 30, "center"), ("text", "朗读小段", 280, "w"),
                                    ("emotion", "情绪", 88, "center"), ("intensity", "强度", 46, "e"),
                                    ("emphasis", "重读词", 120, "w"), ("rate", "语速", 46, "e"),
                                    ("pitch", "音高(半音)", 72, "e"), ("pause", "句后停顿", 66, "e")):
            self.tree_emo.heading(col, text=txt)
            self.tree_emo.column(col, width=w, anchor=anchor)
        for k, v in emotion.EMOTIONS.items():
            self.tree_emo.tag_configure("emo-" + k, foreground=v["color"])
        sb = ttk.Scrollbar(tw, orient="vertical", command=self.tree_emo.yview)
        self.tree_emo.configure(yscrollcommand=sb.set)
        self.tree_emo.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        self.tree_emo.bind("<<TreeviewSelect>>", self._emo_on_select)

        ep = ttk.LabelFrame(mid, text=" 选中句编辑 ", padding=5)
        ep.pack(side="left", fill="y", padx=(8, 0))
        r_ = 0
        ttk.Label(ep, text="情绪").grid(row=r_, column=0, sticky="w")
        self.emo_edit_emo_var = tk.StringVar()
        self.cb_emo_edit_emo = ttk.Combobox(ep, textvariable=self.emo_edit_emo_var, state="readonly", width=15,
                                            values=emotion.EMO_DISPLAY)
        self.cb_emo_edit_emo.grid(row=r_, column=1, sticky="w", padx=(4, 8))
        ttk.Label(ep, text="强度").grid(row=r_, column=2, sticky="w")
        self.emo_edit_int_var = tk.DoubleVar(value=0.5)
        tk.Spinbox(ep, from_=0.0, to=1.0, increment=0.05, width=5, textvariable=self.emo_edit_int_var).grid(
            row=r_, column=3, sticky="w", padx=4)
        r_ += 1
        ttk.Label(ep, text="重读词").grid(row=r_, column=0, sticky="w", pady=(4, 0))
        self.emo_edit_emph_var = tk.StringVar()
        ttk.Entry(ep, textvariable=self.emo_edit_emph_var, width=20).grid(row=r_, column=1, columnspan=3, sticky="we",
                                                                           pady=(4, 0))
        r_ += 1
        ttk.Label(ep, text="语速").grid(row=r_, column=0, sticky="w", pady=(4, 0))
        self.emo_edit_rate_var = tk.DoubleVar(value=1.0)
        tk.Spinbox(ep, from_=0.50, to=2.00, increment=0.02, width=5, textvariable=self.emo_edit_rate_var).grid(
            row=r_, column=1, sticky="w", padx=4, pady=(4, 0))
        ttk.Label(ep, text="音高").grid(row=r_, column=2, sticky="w", pady=(4, 0))
        self.emo_edit_pitch_var = tk.DoubleVar(value=0.0)
        tk.Spinbox(ep, from_=-6.0, to=6.0, increment=0.5, width=5, textvariable=self.emo_edit_pitch_var).grid(
            row=r_, column=3, sticky="w", padx=4, pady=(4, 0))
        r_ += 1
        eb = ttk.Frame(ep)
        eb.grid(row=r_, column=0, columnspan=4, sticky="we", pady=(5, 0))
        ttk.Button(eb, text="✔ 应用修改到选中句", command=self._emo_apply_edit).pack(side="left")
        ttk.Button(eb, text="重置本句为平静", command=self._emo_reset_selected_neutral).pack(side="left", padx=(6, 0))
        ttk.Button(eb, text="全部重置为平静", command=self._emo_reset_all_neutral).pack(side="left", padx=(6, 0))
        ttk.Button(eb, text="删除选中句", command=self._emo_del_selected).pack(side="left", padx=(6, 0))
        ttk.Label(ep, text="重读词用逗号分隔；强度/语速/音高可直接改，再点应用", style="Muted.TLabel").grid(
            row=r_ + 1, column=0, columnspan=4, sticky="w", pady=(3, 0))

        # ③ 全局开关 + 操作
        ctl = ttk.Frame(pA)
        ctl.pack(fill="x", padx=8, pady=(4, 0))
        self.emo_on_var = tk.BooleanVar(value=bool(env_def["enabled"]))
        ttk.Checkbutton(ctl, text="启用情绪脚本（环境变量 TTS_EMOTION）", variable=self.emo_on_var,
                        command=self._emo_update_hint).pack(side="left")
        ttk.Label(ctl, text="  总强度").pack(side="left", padx=(10, 0))
        self.emo_strength_var = tk.DoubleVar(value=float(env_def["strength"]))
        ttk.Scale(ctl, from_=0.0, to=1.0, orient="horizontal", length=100, variable=self.emo_strength_var,
                  command=lambda e: self._emo_update_hint()).pack(side="left", padx=4)
        self.lbl_emo_strength = ttk.Label(ctl, text="", style="Muted.TLabel", width=5)
        self.lbl_emo_strength.pack(side="left")
        ttk.Label(ctl, text="基础语速").pack(side="left", padx=(8, 0))
        self.emo_speed_var = tk.DoubleVar(value=1.0)
        ttk.Scale(ctl, from_=0.5, to=2.0, orient="horizontal", length=90, variable=self.emo_speed_var,
                  command=lambda e: self._emo_update_hint()).pack(side="left", padx=4)
        ttk.Label(ctl, text="说话人").pack(side="left", padx=(8, 0))
        self.emo_sid_var = tk.IntVar(value=0)
        tk.Spinbox(ctl, from_=0, to=7, width=4, textvariable=self.emo_sid_var).pack(side="left", padx=4)
        ttk.Label(ctl, text="(TTS_EMOTION=0 关闭 / TTS_EMOTION_STRENGTH=0~1 设默认强度，实际以本栏为准)",
                  style="Muted.TLabel").pack(side="left", padx=8)

        act = ttk.Frame(pA)
        act.pack(fill="x", padx=8, pady=(4, 2))
        self.btn_emo_test = ttk.Button(act, text="▶ 试听情绪脚本（全部句子）", style="Accent.TButton",
                                       command=lambda: self._emo_test("all"))
        self.btn_emo_test.pack(side="left")
        self.btn_emo_cur = ttk.Button(act, text="▶ 仅试听选中句", command=lambda: self._emo_test("current"))
        self.btn_emo_cur.pack(side="left", padx=(8, 0))
        self.btn_emo_ab = ttk.Button(act, text="A/B 对照（原声 vs 情绪脚本）", command=lambda: self._emo_test("ab"))
        self.btn_emo_ab.pack(side="left", padx=(8, 0))
        ttk.Button(act, text="原生标记预览 / 支持对照", command=self._emo_show_native).pack(side="left", padx=(8, 0))
        ttk.Button(act, text="■ 停止", width=7, command=self._stop_all).pack(side="left", padx=(8, 0))
        ttk.Button(act, text="打开输出文件夹", command=lambda: os.startfile(config.outputs_dir())).pack(side="left",
                                                                                                    padx=(8, 0))
        self.emo_status_lbl = ttk.Label(act, text="", style="Muted.TLabel")
        self.emo_status_lbl.pack(side="left", padx=10)

        # ④ 情绪听感记录
        wrap = ttk.Frame(pA)
        wrap.pack(fill="both", expand=True, padx=8, pady=(2, 6))
        ttk.Label(wrap, text="情绪听感记录（双击任意一行重播；A/B 对照会依次播放原声与情绪脚本）",
                  style="Muted.TLabel").pack(anchor="w")
        rcols = ("time", "model", "title", "emotion", "dur", "gen", "rtf")
        self.tree_emo_res = ttk.Treeview(wrap, columns=rcols, show="headings", height=3, selectmode="browse")
        for col, txt, w, anchor in (("time", "时间", 62, "center"), ("model", "试听模型", 190, "w"),
                                    ("title", "朗读内容 / 模式", 170, "w"), ("emotion", "情绪脚本", 210, "w"),
                                    ("dur", "时长", 62, "e"), ("gen", "合成耗时", 74, "e"), ("rtf", "RTF", 52, "e")):
            self.tree_emo_res.heading(col, text=txt)
            self.tree_emo_res.column(col, width=w, anchor=anchor)
        rsb = ttk.Scrollbar(wrap, orient="vertical", command=self.tree_emo_res.yview)
        self.tree_emo_res.configure(yscrollcommand=rsb.set)
        self.tree_emo_res.pack(side="left", fill="both", expand=True)
        rsb.pack(side="right", fill="y")
        self.tree_emo_res.bind("<Double-1>", self._emo_replay)

        self._refresh_emo_refs()
        self._refresh_emo_models()
        self._emo_update_hint()

    # ---------------- B/C 档：情绪引擎包（子进程 + 便携 Python，exe 不打包 torch） ----------------
    def _build_emo_packs(self, pB):
        ttk.Label(pB, text="B/C 档走「独立引擎包」：exe 里只放引擎包管理器（几十 KB 代码），PyTorch 与权重全部下载到 data\\engine_packs，"
                           "exe 体积不变（仍 < 100 MB）。先装共享底座（便携 Python 3.11 + CPU torch，约 1.5 GB），再装各引擎包。"
                           "规则：只有真实下载 + 成功出声试听，才会盖「✅已过检验」并进下面的实测榜。",
                  style="Muted.TLabel", wraplength=1250).pack(anchor="w", padx=8, pady=(6, 2))

        rt = ttk.LabelFrame(pB, text=" ⓪ 共享底座（所有引擎包共用：便携 Python + CPU torch/torchaudio） ", padding=6)
        rt.pack(fill="x", padx=8, pady=(2, 4))
        self.lbl_pack_rt = ttk.Label(rt, text="正在检测…", style="Muted.TLabel")
        self.lbl_pack_rt.pack(side="left")
        ttk.Button(rt, text="安装 / 修复共享底座", command=self._pack_install_runtime).pack(side="left", padx=(10, 0))
        ttk.Button(rt, text="刷新状态", command=self._refresh_packs).pack(side="left", padx=(6, 0))
        ttk.Button(rt, text="打开引擎包目录", command=self._pack_open_root).pack(side="left", padx=(6, 0))

        pk = ttk.LabelFrame(pB, text=" ① 情绪引擎包（点一行 → 下载 / 自检 / 试听验证） ", padding=6)
        pk.pack(fill="x", padx=8, pady=(2, 4))
        cols = ("tier", "name", "appr", "size", "status", "pass")
        self.tree_packs = ttk.Treeview(pk, columns=cols, show="headings", height=3, selectmode="browse")
        for col, txt, w, anchor in (("tier", "档位", 54, "center"), ("name", "引擎包", 300, "w"),
                                    ("appr", "预计体积", 96, "e"), ("size", "实占", 84, "e"),
                                    ("status", "状态", 190, "w"), ("pass", "检验", 150, "w")):
            self.tree_packs.heading(col, text=txt)
            self.tree_packs.column(col, width=w, anchor=anchor)
        self.tree_packs.pack(fill="x")
        pr = ttk.Frame(pk)
        pr.pack(fill="x", pady=(5, 0))
        ttk.Button(pr, text="⬇ 下载并安装选中包", style="Accent.TButton",
                   command=self._pack_install_selected).pack(side="left")
        ttk.Button(pr, text="✔ 运行自检", command=self._pack_check_selected).pack(side="left", padx=(6, 0))
        ttk.Button(pr, text="📄 看安装日志", command=self._pack_show_log).pack(side="left", padx=(6, 0))
        ttk.Button(pr, text="📂 打开包目录", command=self._pack_open_selected).pack(side="left", padx=(6, 0))
        ttk.Button(pr, text="🌐 厂商仓库", command=self._pack_open_repo).pack(side="left", padx=(6, 0))
        self.lbl_pack_msg = ttk.Label(pr, text="", style="Muted.TLabel")
        self.lbl_pack_msg.pack(side="left", padx=10)

        kb = ttk.LabelFrame(pB, text=" ② 情绪按键（选中脚本里的一句 → 点按键套用；原生引擎真的会变语气，A 档只是近似） ", padding=6)
        kb.pack(fill="x", padx=8, pady=(2, 4))
        grid = ttk.Frame(kb)
        grid.pack(side="left")
        self._pack_emo_keys = list(emotion.EMOTIONS.keys())
        for i, k in enumerate(self._pack_emo_keys):
            v = emotion.EMOTIONS[k]
            ttk.Button(grid, text=f"{v['label']}", width=9,
                       command=lambda kk=k: self._pack_apply_emotion(kk)).grid(
                row=i // 3, column=i % 3, padx=2, pady=2, sticky="we")
        right = ttk.Frame(kb)
        right.pack(side="left", fill="x", expand=True, padx=(12, 0))
        r1 = ttk.Frame(right)
        r1.pack(fill="x")
        ttk.Label(r1, text="情绪强度权重（emo_alpha）").pack(side="left")
        self.pack_alpha_var = tk.DoubleVar(value=1.0)
        ttk.Scale(r1, from_=0.0, to=1.2, orient="horizontal", length=150, variable=self.pack_alpha_var,
                  command=lambda e: self._pack_alpha_label()).pack(side="left", padx=6)
        self.lbl_pack_alpha = ttk.Label(r1, text="1.00", style="Muted.TLabel", width=5)
        self.lbl_pack_alpha.pack(side="left")
        ttk.Label(r1, text="  0 = 只保留音色（平静）· 1.0 = 标准 · >1 = 夸张（模型内部对向量按 0~1 裁剪）",
                  style="Muted.TLabel").pack(side="left")
        r2 = ttk.Frame(right)
        r2.pack(fill="x", pady=(4, 0))
        ttk.Label(r2, text="情绪文字指令").pack(side="left")
        self.pack_emo_text_var = tk.StringVar()
        ttk.Entry(r2, textvariable=self.pack_emo_text_var, width=30).pack(side="left", padx=6)
        ttk.Label(r2, text="例：温柔地说 / 愤怒地喊（IndexTTS2 需加载 Qwen 情绪模型；F5 无此入口，情绪看参考音）",
                  style="Muted.TLabel").pack(side="left")
        r3 = ttk.Frame(right)
        r3.pack(fill="x", pady=(4, 0))
        ttk.Button(r3, text="套用到选中句 + 文字指令", command=self._pack_apply_all).pack(side="left")
        ttk.Label(r3, text="提示：情绪参考音在「① 情绪脚本」页签右上「克隆参考音」里选（12 段内置情绪参考音，同一说话人）",
                  style="Muted.TLabel").pack(side="left", padx=8)

        bn = ttk.LabelFrame(pB, text=" ③ 情绪引擎实测榜（只有真实下载 + 成功出声的才进榜，按 RTF 从快到慢） ", padding=6)
        bn.pack(fill="both", expand=True, padx=8, pady=(2, 6))
        bcols = ("tier", "model", "lang", "langs", "emo", "alpha", "dur", "gen", "rtf", "pass", "time")
        self.tree_emo_bench = ttk.Treeview(bn, columns=bcols, show="headings", height=4, selectmode="browse")
        for col, txt, w, anchor in (("tier", "档位", 46, "center"), ("model", "引擎", 150, "w"),
                                    ("lang", "实测语言", 66, "center"), ("langs", "支持语言", 96, "w"),
                                    ("emo", "情绪方式", 130, "w"), ("alpha", "权重", 46, "e"),
                                    ("dur", "时长", 56, "e"), ("gen", "耗时", 60, "e"), ("rtf", "RTF", 50, "e"),
                                    ("pass", "检验", 120, "w"), ("time", "时间", 120, "w")):
            self.tree_emo_bench.heading(col, text=txt)
            self.tree_emo_bench.column(col, width=w, anchor=anchor)
        bsb = ttk.Scrollbar(bn, orient="vertical", command=self.tree_emo_bench.yview)
        self.tree_emo_bench.configure(yscrollcommand=bsb.set)
        self.tree_emo_bench.pack(side="left", fill="both", expand=True)
        bsb.pack(side="right", fill="y")

        self._refresh_packs()

    def _pack_alpha_label(self):
        try:
            self.lbl_pack_alpha.configure(text=f"{float(self.pack_alpha_var.get()):.2f}")
        except Exception:
            pass

    def _pack_sel_id(self) -> str:
        try:
            sel = self.tree_packs.selection()
            if not sel:
                return ""
            vals = self.tree_packs.item(sel[0], "values")
            return str(sel[0])
        except Exception:
            return ""

    def _refresh_packs(self):
        if not hasattr(self, "tree_packs"):
            return
        try:
            rt = engine_pack.runtime_status()
            if rt.get("ok"):
                self.lbl_pack_rt.configure(
                    text=f"✅ 共享底座已装好：{rt.get('mb', 0):.0f} MB · torch {rt.get('torch', '?')} · {rt.get('stamp', '')}")
            else:
                self.lbl_pack_rt.configure(text="⬇ 共享底座未安装（约 1.2~1.6 GB，一次装好所有包共用）")
        except Exception as e:
            try:
                self.lbl_pack_rt.configure(text=f"底座检测失败：{e}")
            except Exception:
                pass
        try:
            self.tree_packs.delete(*self.tree_packs.get_children())
            for p in engine_pack.PACKS:
                st = engine_pack.state(p["id"])
                if st.get("installed"):
                    status = "✅已下载" if not st.get("busy") else "⏳安装中"
                elif st.get("busy"):
                    status = f"⏳安装中 {st.get('pct', 0)}%"
                elif not st.get("runtime"):
                    status = "⬇未下载（需先装底座）"
                else:
                    status = "⬇未下载"
                if st.get("stage") and st.get("busy"):
                    status += f" · {st.get('stage')}"
                passed = ("✅已过检验 " + (st.get("checked_at") or "")) if st.get("checked") else "— 未验证出声"
                self.tree_packs.insert("", "end", iid=p["id"], values=(
                    p["tier"], p["name"], f"{p['appr_mb'] / 1024:.1f} GB",
                    f"{st.get('mb', 0):.0f} MB", status, passed))
            kids = self.tree_packs.get_children()
            if kids and not self.tree_packs.selection():
                self.tree_packs.selection_set(kids[0])
        except Exception as e:
            config.log(f"[引擎包] 刷新失败：{e}")
        self._refresh_emo_bench()

    def _refresh_emo_bench(self):
        if not hasattr(self, "tree_emo_bench"):
            return
        try:
            self.tree_emo_bench.delete(*self.tree_emo_bench.get_children())
            for i, r in enumerate(engine_pack.bench_rank()):
                self.tree_emo_bench.insert("", "end", iid=f"b{i}", values=(
                    r.get("tier", ""), r.get("model", ""), r.get("lang", ""), r.get("langs", ""),
                    r.get("emotion", ""), f"{float(r.get('alpha') or 0):.2f}",
                    f"{float(r.get('dur') or 0):.2f}s", f"{float(r.get('gen') or 0):.2f}s",
                    f"{float(r.get('rtf') or 0):.2f}", "✅真实出声" if r.get("verified") else "—",
                    r.get("time", "")))
        except Exception:
            pass

    def _pack_install_runtime(self):
        if self.busy:
            self.status("正在忙，等当前任务结束", "#b45309")
            return
        ok, msg = engine_pack.install_runtime()
        config.log(f"[引擎包] 底座安装启动：{ok} {msg}")
        self.lbl_pack_msg.configure(text=msg)
        self.status(msg if not ok else "共享底座开始后台安装（约 1~2 GB，看日志或点刷新）", "#15803d" if ok else "#b91c1c")
        self._refresh_packs()

    def _pack_install_selected(self):
        pid = self._pack_sel_id()
        if not pid:
            messagebox.showinfo("提示", "先在上面选一个引擎包")
            return
        p = engine_pack.PACK_BY_ID.get(pid, {})
        if not messagebox.askyesno("确认下载", f"要下载并安装 {p.get('name', pid)} 吗？\n\n"
                                   f"预计体积约 {p.get('appr_mb', 0) / 1024:.1f} GB（不含共享底座）。\n"
                                   f"下载在后台进行，可能要几十分钟到几小时（看网速）；期间可正常用其它页签。"):
            return
        ok, msg = engine_pack.install(pid)
        config.log(f"[引擎包] {pid} 安装启动：{ok} {msg}")
        self.lbl_pack_msg.configure(text=msg)
        self.status(msg, "#15803d" if ok else "#b91c1c")
        self._refresh_packs()

    def _pack_check_selected(self):
        pid = self._pack_sel_id()
        if not pid:
            return
        self.lbl_pack_msg.configure(text="自检中（import 依赖 + 查权重，约 10~60 秒）…")
        self.update_idletasks()

        def work():
            ok, txt = engine_pack.check_ready(pid)
            self.q.put(("pack_check", pid, ok, txt))

        threading.Thread(target=work, daemon=True).start()

    def _pack_show_log(self):
        pid = self._pack_sel_id()
        if not pid:
            return
        st = engine_pack.state(pid)
        dlg = tk.Toplevel(self)
        dlg.title(f"{pid} 安装日志（最后 2500 字）")
        dlg.geometry("900x560")
        txt = tk.Text(dlg, wrap="word", font=self.f_base)
        txt.pack(fill="both", expand=True)
        txt.insert("1.0", st.get("log_tail") or "（还没有日志：先点「下载并安装」）")
        txt.configure(state="disabled")

    def _pack_open_root(self):
        try:
            os.startfile(engine_pack.packs_root())
        except Exception as e:
            messagebox.showerror("打开失败", str(e))

    def _pack_open_selected(self):
        pid = self._pack_sel_id()
        if not pid:
            return
        try:
            os.startfile(engine_pack.pack_dir(pid))
        except Exception as e:
            messagebox.showerror("打开失败", str(e))

    def _pack_open_repo(self):
        pid = self._pack_sel_id()
        p = engine_pack.PACK_BY_ID.get(pid, {})
        if p.get("repo"):
            __import__("webbrowser").open(p["repo"])

    def _pack_apply_emotion(self, key: str):
        sel = self.tree_emo.selection()
        if not sel:
            messagebox.showinfo("提示", "先在「① 情绪脚本」页签里点一句，再回来点情绪按键")
            return
        i = int(sel[0])
        s = dict(self.emo_segments[i])
        s["emotion"] = key
        try:
            s["intensity"] = max(0.0, min(1.2, float(self.pack_alpha_var.get())))
        except Exception:
            s["intensity"] = 1.0
        self.emo_segments[i] = emotion.normalize_segment(s)
        self.emo_nb.select(0)
        self._emo_fill_tree(i)
        self.status(f"第 {i + 1} 句已套用「{emotion.EMOTIONS[key]['label']}」· 权重 {self.emo_segments[i]['intensity']:.2f}", "#15803d")

    def _pack_apply_all(self):
        sel = self.tree_emo.selection()
        if not sel:
            messagebox.showinfo("提示", "先在「① 情绪脚本」页签里点一句")
            return
        txt = (self.pack_emo_text_var.get() or "").strip()
        i = int(sel[0])
        s = dict(self.emo_segments[i])
        s["emo_text"] = txt
        try:
            s["intensity"] = max(0.0, min(1.2, float(self.pack_alpha_var.get())))
        except Exception:
            pass
        self.emo_segments[i] = emotion.normalize_segment(s)
        self.emo_nb.select(0)
        self._emo_fill_tree(i)
        self.status(f"第 {i + 1} 句已写入情绪文字指令：{txt or '（空）'}", "#15803d")

    def _on_pack_check(self, pid, ok, txt):
        self.lbl_pack_msg.configure(text=("✅ 自检通过：" if ok else "❌ 自检未通过：") + (txt or "")[-160:])
        self.status(f"{pid} 自检{'通过' if ok else '未通过'}", "#15803d" if ok else "#b91c1c")

    def _refresh_emo_models(self):
        if not hasattr(self, "cb_emo_model"):
            return
        old_name = self._emo_selected_model().get("name", "")
        self._emo_model_map = {}
        disps = []
        lang_lbl = {"zh": "中文", "en": "英文", "mix": "中英混合"}
        for m in self.models:
            t = m["spec"].get("type")
            if t not in ("vits", "matcha", "kokoro", "kitten", "supertonic", "pocket", "zipvoice"):
                continue
            lg = m["spec"].get("lang") or "zh"
            disp = f"【{lang_lbl.get(lg, lg)}】{m['name']}（{detect.ENGINE_LABEL.get(t, t)}）"
            self._emo_model_map[disp] = m
            disps.append(disp)
        self.cb_emo_model.configure(values=disps)
        # B/C 档：情绪引擎包（IndexTTS2 / F5-TTS）也放进同一个下拉，前面带档位与状态徽标
        try:
            for mp in engine_pack.model_list(self.settings):
                disp = mp["name"]
                self._emo_model_map[disp] = mp
                disps.append(disp)
            self.cb_emo_model.configure(values=disps)
        except Exception as e:
            config.log(f"[情绪] 引擎包列表读取失败：{e}")
        pick = next((d for d, m in self._emo_model_map.items() if m["name"] == old_name), "")
        if not pick and disps:
            # 优先挑一个中文模型（情绪演示最自然），没有就第一项
            pick = next((d for d, m in self._emo_model_map.items()
                         if (m["spec"].get("lang") or "zh") == "zh"), disps[0])
        self.emo_model_var.set(pick)
        self._on_emo_model_pick(None)

    def _emo_selected_model(self) -> dict:
        try:
            return self._emo_model_map.get(self.emo_model_var.get(), {}) or {}
        except Exception:
            return {}

    def _refresh_emo_refs(self):
        if not hasattr(self, "cb_emo_ref"):
            return
        try:
            clone.ensure_builtin()
            refs = clone.list_refs()
        except Exception:
            refs = []
        self._emo_ref_map = {}
        disps = []
        for r in refs:
            tag = "情绪" if r.get("emotion") else "普通"
            disp = f"[{tag}·{r.get('lang', '')}] {r.get('name', '')}"
            self._emo_ref_map[disp] = r
            disps.append(disp)
        self.cb_emo_ref.configure(values=disps)
        old = self.emo_ref_var.get()
        pick = old if old in disps else (disps[0] if disps else "")
        self.emo_ref_var.set(pick)

    def _emo_selected_ref(self) -> dict:
        try:
            return self._emo_ref_map.get(self.emo_ref_var.get(), {}) or {}
        except Exception:
            return {}

    def _emo_ref_for_emotion(self, key: str):
        """给引擎包用：情绪 key → 同说话人（同语言/性别优先）的那段情绪参考音 → (路径, 参考文本)。"""
        try:
            refs = clone.list_refs()
        except Exception:
            return ("", "")
        cur = self._emo_selected_ref()
        lang = cur.get("lang") or ""
        gender = cur.get("gender") or ""
        cands = [r for r in refs if (r.get("emotion") or "") == key]
        if not cands:
            return ("", "")
        for picker in (lambda r: (r.get("lang") or "") == lang and (r.get("gender") or "") == gender,
                       lambda r: (r.get("lang") or "") == lang,
                       lambda r: True):
            got = [r for r in cands if picker(r)]
            if got:
                r = got[0]
                return (r.get("path") or "", r.get("text") or "")
        return ("", "")

    def _emo_preview_ref(self):
        r = self._emo_selected_ref()
        if not r:
            messagebox.showinfo("提示", "参考音库是空的")
            return
        if player.play(r["path"]):
            self.status(f"正在播放参考音：{r['name']}（{float(r.get('duration') or 0):.1f} 秒）", ACCENT)
        else:
            messagebox.showwarning("播放失败", f"参考音播放失败：{player.last_info().get('err', '')}")

    def _on_emo_model_pick(self, _=None):
        m = self._emo_selected_model()
        if m and self.current is None:
            pass
        self._emo_update_hint()

    def _emo_update_hint(self):
        if not hasattr(self, "lbl_emo_hint"):
            return
        try:
            self.lbl_emo_strength.configure(text=f"{float(self.emo_strength_var.get()):.2f}")
        except Exception:
            pass
        m = self._emo_selected_model()
        try:
            on = bool(self.emo_on_var.get())
            st = float(self.emo_strength_var.get())
        except Exception:
            on, st = True, 0.8
        if not m:
            self.lbl_emo_hint.configure(text="还没有已下载的模型：先到「试听台」或「英文 / 混合」页签下载一个模型。")
            return
        spec = m["spec"]
        t = str(spec.get("type") or "")
        mode = "情绪脚本已启用" if on else "已关闭（TTS_EMOTION=0 → 按中性原声合成）"
        if t.startswith("pack:"):
            pack = spec.get("pack") or {}
            need = "；".join(pack.get("emotion_modes") or [])
            self.lbl_emo_hint.configure(
                text=f"当前模型：{pack.get('short') or spec.get('pack_id')}（{pack.get('tier_label', '')}）· {mode} · 权重 {st:.2f}"
                     f" → 原生情绪通道：{need}。参考音定音色（{pack.get('lang_label', '')}），情绪由情绪向量 / 情绪参考音决定。"
                     f"⚠ {pack.get('limits', '')}")
            return
        eng = detect.ENGINE_LABEL.get(t, t)
        self.lbl_emo_hint.configure(
            text=f"当前模型：{eng}（{m['name']}）· {mode} · 总强度 {st:.2f} → 近似适配：语速 / 音高移调±4 半音 / 重读慢读加重 / 句间停顿 / 响度。"
                 f"⚠ 近似效果，不是原生情绪。")

    def _emo_preset_fill(self):
        name = self.emo_preset_var.get()
        for n, t in self.EMO_TEXTS:
            if n == name:
                self.emo_editor.delete("1.0", "end")
                self.emo_editor.insert("1.0", t)
                self._emo_analyze()
                return

    def _emo_analyze(self):
        text = self.emo_editor.get("1.0", "end-1c").strip()
        if not text:
            messagebox.showinfo("提示", "文本是空的：先输入或选一条预设台词")
            return
        segs = emotion.analyze(text)
        if not segs:
            messagebox.showinfo("提示", "没有分析出可朗读的小段")
            return
        self.emo_segments = segs
        self._emo_sel = 0
        self._emo_fill_tree(0)
        self.lbl_emo_script_info.configure(
            text=f"已分析 {len(segs)} 句：" + " / ".join(
                f"{emotion.EMOTION_LABEL[s['emotion']]}{s['intensity']:.2f}" for s in segs))
        self.status(f"已生成情绪脚本：{len(segs)} 句（可直接逐句修改后试听）", "#15803d")

    def _emo_fill_tree(self, select_idx=None):
        self.tree_emo.delete(*self.tree_emo.get_children())
        for i, s in enumerate(self.emo_segments):
            s = emotion.normalize_segment(s)
            self.emo_segments[i] = s
            e = emotion.EMOTIONS[s["emotion"]]
            pause = emotion.pause_for(s, 1.0)
            self.tree_emo.insert("", "end", iid=str(i), tags=("emo-" + s["emotion"],), values=(
                i + 1, s["text"], f"{e['label']}({s['emotion']})", f"{s['intensity']:.2f}",
                "、".join(s["emphasis"]), f"{s['rate']:.2f}", f"{s['pitch']:+.1f}", f"{pause:.2f}s"))
        if select_idx is not None and 0 <= select_idx < len(self.emo_segments):
            iid = str(select_idx)
            self.tree_emo.selection_set(iid)
            self.tree_emo.see(iid)
            self._emo_on_select(None)

    def _emo_on_select(self, _=None):
        sel = self.tree_emo.selection()
        if not sel:
            return
        i = int(sel[0])
        if i < 0 or i >= len(self.emo_segments):
            return
        self._emo_sel = i
        s = emotion.normalize_segment(self.emo_segments[i])
        e = emotion.EMOTIONS[s["emotion"]]
        self.emo_edit_emo_var.set(f"{e['label']}（{s['emotion']}）")
        self.emo_edit_int_var.set(s["intensity"])
        self.emo_edit_emph_var.set("，".join(s["emphasis"]))
        self.emo_edit_rate_var.set(s["rate"])
        self.emo_edit_pitch_var.set(s["pitch"])

    def _emo_edit_emotion_key(self) -> str:
        raw = (self.emo_edit_emo_var.get() or "").strip()
        m = __import__("re").search(r"（([a-z_]+)）\s*$", raw)
        if m and m.group(1) in emotion.EMOTIONS:
            return m.group(1)
        if raw in emotion.EMOTIONS:
            return raw
        return emotion.LABEL_TO_KEY.get(raw, "neutral")

    def _emo_apply_edit(self):
        sel = self.tree_emo.selection()
        if not sel:
            messagebox.showinfo("提示", "先在脚本表里选一行")
            return
        i = int(sel[0])
        if i < 0 or i >= len(self.emo_segments):
            return
        s = dict(self.emo_segments[i])
        key = self._emo_edit_emotion_key()
        try:
            inten = float(self.emo_edit_int_var.get())
        except Exception:
            inten = s.get("intensity", 0.5)
        try:
            rate = float(self.emo_edit_rate_var.get())
        except Exception:
            rate = s.get("rate", 1.0)
        try:
            pitch = float(self.emo_edit_pitch_var.get())
        except Exception:
            pitch = s.get("pitch", 0.0)
        s.update({"emotion": key, "intensity": inten, "rate": rate, "pitch": pitch,
                  "emphasis": self.emo_edit_emph_var.get()})
        s = emotion.normalize_segment(s)
        self.emo_segments[i] = s
        self._emo_fill_tree(i)
        self.status(f"第 {i + 1} 句已更新：{emotion.EMOTION_LABEL[s['emotion']]} · 强度 {s['intensity']:.2f} · "
                    f"语速 {s['rate']:.2f} · 音高 {s['pitch']:+.1f} · 重读 {'、'.join(s['emphasis']) or '无'}", "#15803d")

    def _emo_reset_selected_neutral(self):
        sel = self.tree_emo.selection()
        if not sel:
            messagebox.showinfo("提示", "先在脚本表里选一行")
            return
        i = int(sel[0])
        s = dict(self.emo_segments[i])
        s.update({"emotion": "neutral", "intensity": 0.5, "emphasis": [], "rate": 1.0, "pitch": 0.0})
        self.emo_segments[i] = emotion.normalize_segment(s)
        self._emo_fill_tree(i)
        self.status(f"第 {i + 1} 句已重置为平静", "#15803d")

    def _emo_reset_all_neutral(self):
        if not self.emo_segments:
            messagebox.showinfo("提示", "脚本是空的：先点「① 分析文本 → 情绪脚本」")
            return
        for i, s in enumerate(self.emo_segments):
            s = dict(s)
            s.update({"emotion": "neutral", "intensity": 0.5, "emphasis": [], "rate": 1.0, "pitch": 0.0})
            self.emo_segments[i] = emotion.normalize_segment(s)
        self._emo_fill_tree(max(0, self._emo_sel))
        self.lbl_emo_script_info.configure(text=f"已全部重置为平静（{len(self.emo_segments)} 句）")
        self.status("全部句子已重置为平静", "#15803d")

    def _emo_del_selected(self):
        sel = self.tree_emo.selection()
        if not sel:
            return
        i = int(sel[0])
        if 0 <= i < len(self.emo_segments):
            self.emo_segments.pop(i)
            self._emo_fill_tree(min(i, len(self.emo_segments) - 1) if self.emo_segments else None)
            self.status(f"已删除第 {i + 1} 句（剩 {len(self.emo_segments)} 句）")

    def _emo_collect_script(self) -> list:
        return emotion.normalize_script(self.emo_segments)

    def _emo_require_script(self) -> list:
        segs = self._emo_collect_script()
        if not segs:
            txt = self.emo_editor.get("1.0", "end-1c").strip()
            if txt:
                self._emo_analyze()
                segs = self._emo_collect_script()
        if not segs:
            messagebox.showinfo("提示", "情绪脚本是空的：先点「① 分析文本 → 情绪脚本」")
        return segs

    def _emo_export_json(self):
        segs = self._emo_require_script()
        if not segs:
            return
        path = filedialog.asksaveasfilename(title="导出情绪脚本 JSON", defaultextension=".json",
                                            initialdir=config.outputs_dir(),
                                            initialfile="情绪脚本.json",
                                            filetypes=[("JSON", "*.json"), ("全部", "*.*")])
        if not path:
            return
        try:
            with open(path, "w", encoding="utf-8") as f:
                f.write(emotion.to_json(segs))
            self.status(f"情绪脚本已导出：{path}", "#15803d")
        except Exception as e:
            messagebox.showerror("导出失败", str(e))

    def _emo_copy_json(self):
        segs = self._emo_require_script()
        if not segs:
            return
        try:
            self.clipboard_clear()
            self.clipboard_append(emotion.to_json(segs))
            self.status("脚本 JSON 已复制到剪贴板（格式：text / emotion / intensity / emphasis / rate / pitch）", "#15803d")
        except Exception as e:
            messagebox.showerror("复制失败", str(e))

    def _emo_import_json(self):
        path = filedialog.askopenfilename(title="导入情绪脚本 JSON", initialdir=config.outputs_dir(),
                                          filetypes=[("JSON", "*.json"), ("全部", "*.*")])
        if not path:
            return
        try:
            with open(path, "r", encoding="utf-8") as f:
                segs = emotion.from_json(f.read())
            if not segs:
                messagebox.showinfo("提示", "这个 JSON 里没有可用的句子")
                return
        except Exception as e:
            messagebox.showerror("导入失败", f"脚本 JSON 解析失败：{e}")
            return
        self.emo_segments = segs
        self._emo_sel = 0
        self._emo_fill_tree(0)
        self.lbl_emo_script_info.configure(text=f"已导入脚本：{len(segs)} 句")
        self.status(f"已导入情绪脚本：{len(segs)} 句", "#15803d")

    def _emo_test(self, mode: str = "all"):
        if self.busy:
            self.status("正在忙（下载/合成/测评中），等它跑完再试", "#b45309")
            return
        m = self._emo_selected_model()
        if not m:
            messagebox.showinfo("还没有模型",
                                "还没有已下载的模型。\n请先到「试听台」或「英文 / 混合」页签下载一个模型，再回本页试听情绪脚本。")
            self.nb.select(0)
            return
        segs = self._emo_require_script()
        if not segs:
            return
        if mode == "current":
            sel = self.tree_emo.selection()
            i = int(sel[0]) if sel else max(0, self._emo_sel)
            if i < 0 or i >= len(segs):
                i = 0
            segs = [segs[i]]
            self.lbl_emo_script_info.configure(text=f"仅试听第 {i + 1} 句：{segs[0]['text'][:24]}")
        spec = m["spec"]
        is_pack = str(spec.get("type") or "").startswith("pack:")
        pack_id = str(spec.get("pack_id") or "")
        pack_ref = {}
        if is_pack:
            pack = spec.get("pack") or {}
            if pack.get("need_ref"):
                pack_ref = self._emo_selected_ref()
                if not pack_ref:
                    messagebox.showwarning(
                        "缺少参考音",
                        f"{pack.get('short') or pack_id} 需要一段参考音来定音色：\n\n"
                        "请在本页右上「克隆参考音」里选一段（内置 16 段，其中 12 段是同一说话人的不同情绪参考音，"
                        "换一段就等于换一种情绪）。")
                    return
                if pack.get("need_ref_text") and not str(pack_ref.get("text") or "").strip():
                    messagebox.showwarning(
                        "缺少参考文本",
                        f"{pack.get('short') or pack_id} 需要「参考文本」（参考音里念的原话）：\n\n"
                        f"到「克隆 / 声音复刻」→「参考音库」选中「{pack_ref.get('name')}」，"
                        "把那段音频里念的字原样填上并点「保存参考文本」。")
                    return
        if spec.get("type") == "zipvoice":
            r = self._emo_selected_ref()
            if not r:
                messagebox.showwarning("缺少参考音", "ZipVoice 是克隆模型，需要参考音频：请在本页右上「克隆参考音」里选一段（内置 16 段里有 12 段是不同情绪的）。")
                return
            if not (r.get("text") or "").strip():
                messagebox.showwarning("缺少参考文本",
                                       f"ZipVoice 需要「参考文本」：\n\n请到「克隆 / 声音复刻」→「参考音库」选中「{r['name']}」，"
                                       "把音频里念的字原样填上并点「保存参考文本」。")
                return
            engine.set_clone_ref(r)
            config.log(f"[情绪] ZipVoice 使用参考音：{r.get('name')}（{r.get('id')}）")
        on = bool(self.emo_on_var.get())
        strength = float(self.emo_strength_var.get())
        base_speed = float(self.emo_speed_var.get())
        sid = max(0, int(self.emo_sid_var.get()))
        threads = config.threads_of(self.settings)
        m_copy = {"name": m["name"], "dir": m["dir"], "spec": dict(spec)}
        self._emo_errs = []
        self._set_busy(True)
        self.cancel_evt.clear()
        self.progress.configure(value=0)
        self.emo_status_lbl.configure(text="准备情绪合成…")
        config.log(f"[情绪] 开始：模型={m_copy['name']} 模式={mode} 句数={len(segs)} 启用={on} 总强度={strength:.2f} "
                   f"基础语速={base_speed:.2f} sid={sid} 脚本={emotion.to_json(segs, 0)}")

        def work():
            try:
                self.q.put(("emo_status", f"加载模型 {m_copy['name']}…"))
                sp = dict(m_copy["spec"])
                if is_pack:
                    self.q.put(("emo_status", f"启动引擎包子进程（{pack_id}）…首次要加载权重，较慢，请等"))
                    tts = engine_pack.get_adapter(pack_id, str(pack_ref.get("path") or ""),
                                                  str(pack_ref.get("text") or ""), threads)
                    tts.set_emo_ref_lookup(self._emo_ref_for_emotion)
                    chosen = f"{pack_id} · 子进程"
                else:
                    err = engine.ensure_ready(m_copy["dir"], sp)
                    if err:
                        raise RuntimeError(err)
                    variants = list(sp.get("variants") or [])
                    tts, chosen, errs = None, "", []
                    for v in variants:
                        if self.cancel_evt.is_set():
                            break
                        try:
                            tts = engine.get_tts(m_copy["dir"], sp, v, threads)
                            chosen = v
                            break
                        except Exception as ve:
                            errs.append(f"{os.path.basename(v) or '默认'}：{ve}")
                    if tts is None:
                        raise RuntimeError("；".join(errs) or "模型加载失败")
                if mode == "ab":
                    passes = [("A/B·原声", True), ("A/B·情绪脚本", False)]
                elif not on:
                    passes = [("中性原声", True)]
                else:
                    passes = [("情绪脚本", False)]
                done_items = []
                for label, neutral in passes:
                    if self.cancel_evt.is_set():
                        break
                    self.q.put(("emo_status",
                                f"正在合成（{m_copy['name']} · {os.path.basename(chosen)}）· {label}…"))

                    def cb(pg, _label=label):
                        self.q.put(("progress", pg, f"情绪合成中 {int(pg * 100)}%"))
                        self.q.put(("emo_status", f"{_label}：{int(pg * 100)}%"))

                    t0 = datetime.datetime.now()
                    samples, sr, infos = emotion.synthesize_script(
                        tts, segs, sid, base_speed=base_speed, strength=strength, on_progress=cb,
                        cancel=self.cancel_evt, neutral=neutral, lang=sp.get("lang") or "")
                    dt = (datetime.datetime.now() - t0).total_seconds()
                    if self.cancel_evt.is_set() and len(samples) == 0:
                        raise RuntimeError("已取消")
                    qmsg = engine.synth_quality(samples, sr)
                    if qmsg:
                        raise RuntimeError(qmsg)
                    raw_peak = engine.peak_level(samples)
                    samples, gain, _p = engine.boost_loudness(samples)
                    dur = len(samples) / float(sr)
                    stamp = datetime.datetime.now().strftime("%H%M%S")
                    safe = downloader.sanitize(m_copy["name"])
                    tag = "neutral" if neutral else "emo"
                    path = os.path.join(config.outputs_dir(), f"emo_{safe}_{stamp}_{tag}.wav")
                    engine.save_wav(samples, sr, path)
                    if neutral:
                        emo_summary = "原声（无情绪近似）"
                    else:
                        emo_summary = "、".join(dict.fromkeys(
                            emotion.EMOTION_LABEL.get(x.get("emotion", "neutral"), "平静") for x in infos)) or "平静"
                    title = label if mode == "ab" else (segs[0]["text"][:18] if len(segs) == 1 else f"{len(segs)} 句")
                    config.log(f"[情绪合成] {m_copy['name']} · 变体 {os.path.basename(chosen)} · {label} · "
                               f"采样率 {sr} · 时长 {dur:.2f}s · 耗时 {dt:.2f}s · 情绪 {emo_summary} · "
                               f"原峰值 {raw_peak:.3f}" + (f" · 自动增益 {gain:.1f}x" if gain > 1.01 else "") +
                               f" → {path}")
                    item = {"path": path, "model": m_copy["name"], "title": title, "emotion": emo_summary,
                            "dur": dur, "gen": dt, "rtf": dt / max(dur, 0.01), "samples": samples, "sr": sr,
                            "time": datetime.datetime.now().strftime("%H:%M:%S"), "infos": infos,
                            "neutral": neutral, "gain": gain, "peak": raw_peak,
                            "adapter": "近似（sherpa-onnx 无原生情绪参数）"}
                    done_items.append(item)
                    if is_pack and not neutral and dur > 0.25:
                        # 只有真实下载 + 真实出声，才进「情绪引擎实测榜」并盖「已过检验」
                        try:
                            txt_all = " ".join(str(x.get("text") or "") for x in segs)
                            has_zh = any("\u4e00" <= c <= "\u9fff" for c in txt_all)
                            has_en = any("a" <= c.lower() <= "z" for c in txt_all)
                            lang_tag = "中英混合" if (has_zh and has_en) else ("中文" if has_zh else "英文")
                            pack = spec.get("pack") or {}
                            emo_mode = ("文字指令" if any(x.get("emo_text") for x in segs)
                                        else ("情绪参考音" if "audio" in (pack.get("emotion_modes") or []) else "情绪向量"))
                            rtf = dt / max(dur, 0.01)
                            engine_pack.bench_add({
                                "tier": pack.get("tier", ""), "pack": pack_id,
                                "model": pack.get("short") or pack_id,
                                "lang": lang_tag, "langs": pack.get("lang_label", ""),
                                "emotion": emo_mode, "alpha": round(strength, 2),
                                "dur": round(dur, 2), "gen": round(dt, 2), "rtf": round(rtf, 2),
                                "verified": True, "time": datetime.datetime.now().strftime("%Y-%m-%d %H:%M"),
                                "note": f"参考音 {str(pack_ref.get('name') or '')} · 情绪 {emo_summary}",
                            })
                            engine_pack.mark_checked(pack_id, f"真实出声 {dur:.2f}s · {lang_tag} · RTF {rtf:.2f}")
                            self.q.put(("pack_bench", None))
                        except Exception as be:
                            config.log(f"[情绪] 实测榜写入失败：{be}")
                    self.q.put(("emo_result", item))
                self.q.put(("emo_done", done_items))
            except Exception as e:
                config.log(f"[情绪合成失败] {m_copy['name']}：{e}")
                self.q.put(("emo_task_err", f"{m_copy['name']}：{e}"))
                self.q.put(("emo_done", []))

        threading.Thread(target=work, daemon=True).start()

    def _add_emo_result(self, item):
        iid = f"e{len(self.emo_results) + 1}"
        self.emo_results[iid] = item
        self.tree_emo_res.insert("", "end", iid=iid, values=(
            item["time"], item["model"], item["title"], item["emotion"],
            f"{item['dur']:.2f}s", f"{item['gen']:.2f}s", f"{item['rtf']:.2f}"))
        self.tree_emo_res.selection_set(iid)
        self.tree_emo_res.see(iid)

    def _emo_replay(self, _=None):
        sel = self.tree_emo_res.selection()
        if not sel:
            return
        item = self.emo_results.get(sel[0])
        if not item:
            return
        if player.play(item["path"]):
            self.status(f"正在重播（情绪）：{item['model']} · {item['title']} · {item['emotion']} · {item['dur']:.1f} 秒", ACCENT)
        else:
            messagebox.showwarning("播放失败", player.last_info().get("err", ""))

    def _emo_show_native(self, _=None):
        segs = self._emo_collect_script()
        m = self._emo_selected_model()
        if self._emo_native_dlg is not None:
            try:
                if self._emo_native_dlg.winfo_exists():
                    self._emo_native_dlg.lift()
                    self._emo_native_dlg.focus_force()
                    self._emo_native_refresh()
                    return
            except Exception:
                pass
        dlg = tk.Toplevel(self)
        self._emo_native_dlg = dlg
        dlg.title("原生情绪模型对照 / 标记预览（A 档只做预览，B 档再做独立引擎包）")
        dlg.geometry("1040x640")
        dlg.configure(bg=BG)
        top = ttk.Frame(dlg)
        top.pack(fill="x", padx=10, pady=(8, 4))
        ttk.Label(top, text="原生支持情绪 / 重读 / 停顿的模型：同一份脚本该传什么（可复制）", style="Title.TLabel").pack(anchor="w")
        self.lbl_emo_native_cur = ttk.Label(top, text="", style="Muted.TLabel", wraplength=990)
        self.lbl_emo_native_cur.pack(anchor="w", pady=(3, 0))
        body = ttk.Frame(dlg)
        body.pack(fill="both", expand=True, padx=10, pady=(4, 4))
        self.lb_emo_native = tk.Listbox(body, width=34, exportselection=False, font=self.f_base,
                                        activestyle="none", highlightthickness=1, highlightbackground="#d1d5db")
        self.lb_emo_native.pack(side="left", fill="y")
        self._emo_native_items = emotion.NATIVE_BACKENDS
        for b in self._emo_native_items:
            self.lb_emo_native.insert("end", b["name"])
        self.lb_emo_native.bind("<<ListboxSelect>>", lambda e: self._emo_native_show_index())
        right = ttk.Frame(body)
        right.pack(side="left", fill="both", expand=True, padx=(8, 0))
        self.txt_emo_native = tk.Text(right, wrap="word", font=self.f_base, bd=0, highlightthickness=1,
                                      highlightbackground="#e5e7eb", padx=10, pady=8)
        sb = ttk.Scrollbar(right, orient="vertical", command=self.txt_emo_native.yview)
        self.txt_emo_native.configure(yscrollcommand=sb.set)
        self.txt_emo_native.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        bot = ttk.Frame(dlg)
        bot.pack(fill="x", padx=10, pady=(0, 8))
        ttk.Button(bot, text="📋 复制当前后端的标记 / 参数", command=self._emo_native_copy).pack(side="left")
        ttk.Button(bot, text="打开对应 GitHub 仓库（需联网）", command=self._emo_native_open).pack(side="left", padx=(8, 0))
        ttk.Button(bot, text="关闭", command=dlg.destroy).pack(side="right")
        ttk.Label(bot, text="A 档仅做预览对照，实际出声仍是近似适配",
                  style="Muted.TLabel").pack(side="left", padx=12)
        self._emo_native_refresh()
        self.lb_emo_native.selection_set(0)
        self._emo_native_show_index()

    def _emo_native_refresh(self):
        segs = self._emo_collect_script()
        m = self._emo_selected_model()
        if m:
            eng = detect.ENGINE_LABEL.get(m["spec"].get("type"), m["spec"].get("type"))
            cur = (f"当前试听模型：{m['name']}（{eng}）→ sherpa-onnx 底座没有原生情绪参数，本页是近似效果。"
                   f"下面的标记 / 参数是给原生模型用的对照。")
        else:
            cur = "当前没选试听模型；下面仍可预览脚本在原生模型里的标记 / 参数。"
        if not segs:
            cur += "（脚本为空：先在主界面点「① 分析文本 → 情绪脚本」）"
        try:
            self.lbl_emo_native_cur.configure(text=cur)
        except Exception:
            pass
        self._emo_native_text = {}
        for b in self._emo_native_items:
            try:
                pv = emotion.native_preview(segs, b["id"])
                text = (f"【{b['name']}】\n仓库：{b['repo']}\n核对状态：{b['verified']}\n\n"
                        f"原生能力：{b['capability']}\n\n调用形式：{b['params']}\n\n"
                        f"───── 当前脚本转换结果 ─────\n{pv.get('text') or '（脚本为空）'}")
                if pv.get("call"):
                    text += f"\n\n───── 示例调用 ─────\n{pv['call']}"
            except Exception as e:
                text = f"【{b['name']}】\n转换失败：{e}"
            self._emo_native_text[b["id"]] = (text, b["repo"])

    def _emo_native_show_index(self):
        sel = self.lb_emo_native.curselection()
        if not sel or not hasattr(self, "txt_emo_native"):
            return
        b = self._emo_native_items[sel[-1]]
        text, _url = self._emo_native_text.get(b["id"], ("", ""))
        try:
            self.txt_emo_native.delete("1.0", "end")
            self.txt_emo_native.insert("1.0", text)
        except Exception:
            pass

    def _emo_native_copy(self):
        sel = self.lb_emo_native.curselection()
        if not sel:
            return
        b = self._emo_native_items[sel[-1]]
        text, _url = self._emo_native_text.get(b["id"], ("", ""))
        if not text:
            return
        try:
            self.clipboard_clear()
            self.clipboard_append(text)
            self.status(f"已复制「{b['name']}」的标记 / 参数到剪贴板", "#15803d")
        except Exception as e:
            messagebox.showerror("复制失败", str(e))

    def _emo_native_open(self):
        sel = self.lb_emo_native.curselection()
        if not sel:
            return
        b = self._emo_native_items[sel[-1]]
        self._open_url(b["repo"])


class ScoreDialog(tk.Toplevel):
    def __init__(self, master, item, on_save):
        super().__init__(master)
        self.title("给这条试听打分")
        self.configure(bg=CARD)
        self.resizable(False, False)
        self.on_save = on_save
        self.transient(master)
        self.grab_set()
        pad = {"padx": 14, "pady": 6}

        ttk.Label(self, text=item["model"], background=CARD).pack(anchor="w", **pad)
        ttk.Label(self, text=f"{item['title']} · {item['dur']:.1f} 秒",
                  style="Muted.TLabel", background=CARD).pack(anchor="w", padx=14)
        row = ttk.Frame(self, style="Card.TFrame")
        row.pack(fill="x", padx=14, pady=(10, 4))
        self.score = tk.IntVar(value=item.get("score") or 3)
        for i in range(1, 6):
            ttk.Radiobutton(row, text=f"{i} 分", value=i, variable=self.score).pack(side="left", padx=4)
        self.note = tk.StringVar()
        ttk.Entry(self, textvariable=self.note, width=46).pack(fill="x", padx=14, pady=4)
        ttk.Label(self, text="备注：音色、自然度、断句、数字读法等", style="Muted.TLabel",
                  background=CARD).pack(anchor="w", padx=14)
        btns = ttk.Frame(self, style="Card.TFrame")
        btns.pack(fill="x", padx=14, pady=12)
        ttk.Button(btns, text="保存", style="Accent.TButton", command=self._save).pack(side="right")
        ttk.Button(btns, text="取消", command=self.destroy).pack(side="right", padx=8)

    def _save(self):
        self.on_save(self.score.get(), self.note.get().strip())
        self.destroy()


class EntryDialog(tk.Toplevel):
    def __init__(self, master, text, title="模型档案", url=""):
        super().__init__(master)
        self.title(title)
        self.configure(bg=CARD)
        self.geometry("820x470")
        t = tk.Text(self, wrap="word", font=master.f_base, bd=0, padx=14, pady=12,
                    highlightthickness=1, highlightbackground="#e5e7eb")
        t.pack(fill="both", expand=True, padx=12, pady=12)
        t.insert("1.0", text)
        if url:
            t.tag_configure("link", foreground="#1d4ed8", underline=True)
            start = "1.0"
            while True:
                pos = t.search(url, start, stopindex="end")
                if not pos:
                    break
                end = f"{pos}+{len(url)}c"
                t.tag_add("link", pos, end)
                start = end
            t.tag_bind("link", "<Button-1>", lambda e, u=url: master._open_url(u))
            t.tag_bind("link", "<Enter>", lambda e: t.configure(cursor="hand2"))
            t.tag_bind("link", "<Leave>", lambda e: t.configure(cursor=""))
        t.configure(state="disabled")
        bar = ttk.Frame(self, style="Card.TFrame")
        bar.pack(pady=(0, 10))
        if url:
            ttk.Button(bar, text="打开仓库页面", style="Accent.TButton",
                       command=lambda: master._open_url(url)).pack(side="left", padx=6)

            def copy():
                self.clipboard_clear()
                self.clipboard_append(url)
                master.status(f"已复制：{url}", "#15803d")

            ttk.Button(bar, text="复制地址", command=copy).pack(side="left", padx=6)
        ttk.Button(bar, text="关闭", command=self.destroy).pack(side="left", padx=6)


class BlindDialog(tk.Toplevel):
    """盲听 A/B：随机顺序播放两个模型的同一句文本，投票后累加 Elo。"""

    def __init__(self, master, models, threads, on_result, text=None):
        super().__init__(master)
        self.title("盲听 A/B")
        self.configure(bg=CARD)
        self.geometry("520x300")
        self.models = models
        self.threads = threads
        self.on_result = on_result
        self.master_app = master
        self.voted = False
        self.text = text or texts.LADDER[2][1]
        self.pair = []
        self.paths = {}

        ttk.Label(self, text="同一个模型组合，随机顺序播放，先听后投票", style="Muted.TLabel",
                  background=CARD).pack(anchor="w", padx=16, pady=(14, 2))
        self.lbl_text = ttk.Label(self, text="", background=CARD, wraplength=470,
                                  font=master.f_small, foreground=MUTED)
        self.lbl_text.pack(anchor="w", padx=16)
        self.lbl_status = ttk.Label(self, text="正在生成音频…", background=CARD, foreground=ACCENT,
                                    font=master.f_bold)
        self.lbl_status.pack(anchor="w", padx=16, pady=(10, 6))

        row1 = ttk.Frame(self, style="Card.TFrame")
        row1.pack(fill="x", padx=16, pady=4)
        self.btn_a = ttk.Button(row1, text="▶ 听 A", command=lambda: self._play("a"))
        self.btn_a.pack(side="left")
        self.btn_b = ttk.Button(row1, text="▶ 听 B", command=lambda: self._play("b"))
        self.btn_b.pack(side="left", padx=10)
        self.btn_seq = ttk.Button(row1, text="A→B 连播", command=self._play_seq)
        self.btn_seq.pack(side="left")

        row2 = ttk.Frame(self, style="Card.TFrame")
        row2.pack(fill="x", padx=16, pady=(14, 4))
        self.btn_wa = ttk.Button(row2, text="A 更好", command=lambda: self._vote("a"))
        self.btn_wa.pack(side="left")
        self.btn_wb = ttk.Button(row2, text="B 更好", command=lambda: self._vote("b"))
        self.btn_wb.pack(side="left", padx=10)
        self.btn_tie = ttk.Button(row2, text="差不多", command=lambda: self._vote("tie"))
        self.btn_tie.pack(side="left")

        row3 = ttk.Frame(self, style="Card.TFrame")
        row3.pack(fill="x", padx=16, pady=(16, 0))
        ttk.Button(row3, text="换一组模型", command=self.pick_pair).pack(side="left")
        ttk.Button(row3, text="关闭", command=self._close).pack(side="right")

        self.lbl_text.configure(text=f"测试文本：{self.text}")
        self.pick_pair()

    def _buttons(self, state):
        for b in (self.btn_a, self.btn_b, self.btn_seq, self.btn_wa, self.btn_wb, self.btn_tie):
            b.configure(state=state)

    def pick_pair(self):
        self.voted = False
        self.paths = {}
        self.pair = random.sample(self.models, 2)
        self._buttons("disabled")
        self.lbl_status.configure(text="正在生成音频…", foreground=ACCENT)
        app = self.master_app

        def work():
            out = {}
            err = ""
            try:
                for tag, m in zip(("a", "b"), self.pair):
                    spec = dict(m["spec"])
                    e = engine.ensure_ready(m["dir"], spec)
                    if e:
                        raise RuntimeError(e)
                    m["spec"] = spec
                    tts, last_v = None, ""
                    for v in spec["variants"]:
                        try:
                            tts = engine.get_tts(m["dir"], spec, v, self.threads)
                            break
                        except Exception as ve:
                            last_v = str(ve)
                    if tts is None:
                        raise RuntimeError(last_v or "没有可用的 ONNX 变体")
                    samples, sr = engine.synthesize(tts, self.text, 0, 1.0, None, app.cancel_evt,
                                                    lang=spec.get("lang") or "zh")
                    path = os.path.join(config.outputs_dir(),
                                        f"blind_{tag}_{downloader.sanitize(m['name'])}.wav")
                    engine.save_wav(samples, sr, path)
                    out[tag] = (path, len(samples) / sr)
            except Exception as ex:
                err = str(ex)
            app.q.put(("blind_ready", self, out, err))

        threading.Thread(target=work, daemon=True).start()

    def on_ready(self, paths, err):
        if err:
            self.lbl_status.configure(text=f"生成失败：{err}", foreground="#b91c1c")
            return
        self.paths = paths
        dur = paths["a"][1] + paths["b"][1]
        self.lbl_status.configure(text=f"音频就绪（A {paths['a'][1]:.1f}s / B {paths['b'][1]:.1f}s），请先听再投票",
                                  foreground="#15803d")
        self._buttons("normal")

    def _play(self, tag):
        if tag in self.paths:
            player.play(self.paths[tag][0])

    def _play_seq(self):
        if not self.paths:
            return
        player.play(self.paths["a"][0])

        def play_b():
            try:
                if self.winfo_exists():
                    self._play("b")
            except Exception:
                pass

        self.after(int(self.paths["a"][1] * 1000) + 300, play_b)

    def _vote(self, winner):
        if self.voted or not self.paths:
            return
        self.voted = True
        name_a, name_b = self.pair[0]["name"], self.pair[1]["name"]
        self.lbl_status.configure(text=f"A = {name_a}　B = {name_b}　（已记录）", foreground="#111827")
        self.on_result(name_a, name_b, winner)
        self._buttons("disabled")

    def _close(self):
        player.stop()
        self.master_app.blind = None
        self.destroy()


def run():
    try:
        import ctypes
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        pass
    app = App()
    app.mainloop()
