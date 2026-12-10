"""主界面：模型获取 → 自动识别 → 选文本 → 试听 → 评分对比。"""
import csv
import datetime
import os
import queue
import random
import sys
import threading
import tkinter as tk
import tkinter.font as tkfont
from tkinter import filedialog, messagebox, simpledialog, ttk

import numpy as np

from . import (bench, catalog, config, detect, downloader, engine, envs, license, mirrors,
               player, presets, ranking, texts)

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
        self.geometry("1320x860")
        self.minsize(1180, 760)
        self.configure(bg=BG)
        self._setup_fonts()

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
        for b in (self.btn_test, self.btn_batch, self.btn_download, self.btn_dl_preset, self.btn_bench):
            try:
                b.configure(state=state)
            except Exception:
                pass
        if not busy:
            self.cancel_evt.clear()

    # ---------------- 布局 ----------------
    def _build_ui(self):
        main = ttk.Frame(self)
        main.pack(fill="both", expand=True)

        self.nb = ttk.Notebook(main)
        self.nb.pack(fill="both", expand=True)
        style = ttk.Style(self)
        style.configure("TNotebook.Tab", font=self.f_bold, padding=(16, 7))

        tab1 = ttk.Frame(self.nb)
        self.nb.add(tab1, text="  试听台  ")
        left = ttk.Frame(tab1, width=430)
        left.pack(side="left", fill="y", padx=(10, 5), pady=10)
        left.pack_propagate(False)

        right = ttk.Frame(tab1)
        right.pack(side="left", fill="both", expand=True, padx=(5, 10), pady=10)

        self._build_left(left)
        self._build_right(right)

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
        ttk.Label(g1, text="支持：作者/仓库名、huggingface 链接、GitHub 链接、.tar.bz2 / .zip 直链",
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

        # ② 预置
        g2 = ttk.LabelFrame(left, text=" ② 推荐：中文蒸馏 / 量化模型 ", padding=8)
        g2.pack(fill="x", pady=(10, 0))
        cols = ("name", "size")
        self.tree_preset = ttk.Treeview(g2, columns=cols, show="headings", height=8,
                                        selectmode="browse")
        self.tree_preset.heading("name", text="模型")
        self.tree_preset.heading("size", text="体积")
        self.tree_preset.column("name", width=300)
        self.tree_preset.column("size", width=90, anchor="e")
        for p in presets.PRESETS:
            self.tree_preset.insert("", "end", iid=p[1], values=(p[0], p[3]))
        self.tree_preset.pack(fill="x")
        self.preset_note = ttk.Label(g2, text="", style="Muted.TLabel", wraplength=390)
        self.preset_note.pack(fill="x", pady=(4, 0))
        self.tree_preset.bind("<<TreeviewSelect>>", self._on_preset_select)
        self.tree_preset.bind("<Double-1>", lambda e: self._download_preset())
        self.btn_dl_preset = ttk.Button(g2, text="下载选中的推荐模型", command=self._download_preset)
        self.btn_dl_preset.pack(fill="x", pady=(6, 0))

        # ③ 已下载
        g3 = ttk.LabelFrame(left, text=" ③ 已下载模型（点击选用） ", padding=8)
        g3.pack(fill="both", expand=True, pady=(10, 0))
        cols3 = ("name", "engine", "size")
        wrap = ttk.Frame(g3)
        wrap.pack(fill="both", expand=True)
        self.tree_model = ttk.Treeview(wrap, columns=cols3, show="headings", selectmode="browse")
        for col, txt, w, anchor in (("name", "模型", 190, "w"), ("engine", "引擎", 110, "w"),
                                    ("size", "体积", 70, "e")):
            self.tree_model.heading(col, text=txt)
            self.tree_model.column(col, width=w, anchor=anchor)
        sb = ttk.Scrollbar(wrap, orient="vertical", command=self.tree_model.yview)
        self.tree_model.configure(yscrollcommand=sb.set)
        self.tree_model.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        self.tree_model.bind("<<TreeviewSelect>>", self._on_model_select)
        self.tree_model.bind("<Double-1>", lambda e: self._on_model_select(None))

        row = ttk.Frame(g3)
        row.pack(fill="x", pady=(6, 0))
        ttk.Button(row, text="刷新", width=6, command=self._refresh_models).pack(side="left")
        ttk.Button(row, text="打开目录", width=9,
                   command=lambda: os.startfile(config.models_dir())).pack(side="left", padx=6)
        ttk.Button(row, text="移除文件", width=8, command=self._remove_model).pack(side="right")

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
        gtext = ttk.LabelFrame(right, text=" 测试文本库（新闻 / 小说 / 朗读 / 演讲 / 难点 ）", padding=8)
        gtext.pack(fill="x", pady=(10, 0))
        body = ttk.Frame(gtext)
        body.pack(fill="x")
        body.columnconfigure(0, minsize=110)
        body.columnconfigure(1, minsize=230)
        body.columnconfigure(2, weight=1)

        self.lb_cat = tk.Listbox(body, height=9, exportselection=False, activestyle="none",
                                 font=self.f_base, bd=0, highlightthickness=1,
                                 highlightbackground="#e5e7eb")
        for c in texts.CATEGORIES:
            self.lb_cat.insert("end", c)
        self.lb_cat.grid(row=0, column=0, sticky="nsew", padx=(0, 6))
        self.lb_cat.bind("<<ListboxSelect>>", self._on_cat)

        self.lb_item = tk.Listbox(body, height=9, exportselection=False, activestyle="none",
                                  font=self.f_base, bd=0, highlightthickness=1,
                                  highlightbackground="#e5e7eb")
        self.lb_item.grid(row=0, column=1, sticky="nsew", padx=(0, 6))
        self.lb_item.bind("<<ListboxSelect>>", self._on_item)

        ed = ttk.Frame(body)
        ed.grid(row=0, column=2, sticky="nsew")
        self.editor = tk.Text(ed, height=9, wrap="word", font=self.f_base, bd=0,
                              highlightthickness=1, highlightbackground="#e5e7eb", padx=8, pady=6)
        sc = ttk.Scrollbar(ed, orient="vertical", command=self.editor.yview)
        self.editor.configure(yscrollcommand=sc.set)
        self.editor.pack(side="left", fill="both", expand=True)
        sc.pack(side="right", fill="y")
        self.lbl_count = ttk.Label(gtext, text="", style="Muted.TLabel")
        self.lbl_count.pack(anchor="e", pady=(3, 0))
        self.editor.bind("<KeyRelease>", lambda e: self._update_count())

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
        self.btn_batch = ttk.Button(act, text="全部模型同文对比", command=self._test_all)
        self.btn_batch.pack(side="left", padx=8)
        ttk.Button(act, text="🔊 播放选中录音", command=self._play_selected).pack(side="left")
        self.btn_stop = ttk.Button(act, text="■ 停止", width=8, command=self._stop_all)
        self.btn_stop.pack(side="left", padx=8)
        ttk.Button(act, text="评分", width=6, command=self._rate_selected).pack(side="left")
        ttk.Button(act, text="打开输出", width=9,
                   command=lambda: os.startfile(config.outputs_dir())).pack(side="right")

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

    def _update_count(self):
        txt = self.editor.get("1.0", "end").strip()
        self.lbl_count.configure(text=f"{len(txt)} 字")

    def _current_text(self) -> tuple:
        txt = self.editor.get("1.0", "end").strip()
        return getattr(self, "text_title", "自定义文本"), txt

    # ---------------- 模型 ----------------
    def _refresh_models(self, select_name=None):
        self.models = []
        self.model_map = {}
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
                self.models.append({"name": name, "dir": d, "spec": spec,
                                    "size": spec["total_bytes"]})
        self.tree_model.delete(*self.tree_model.get_children())
        for m in self.models:
            self.model_map[m["name"]] = m
            self.tree_model.insert("", "end", iid=m["name"], values=(
                m["name"], detect.ENGINE_LABEL.get(m["spec"]["type"], "?"),
                detect.human_size(m["size"])))
        if select_name and select_name in self.model_map:
            self.tree_model.selection_set(select_name)
            self._on_model_select(None)
            self.tree_model.see(select_name)
        try:
            self._refresh_bench_models()
        except Exception:
            pass

    def _on_preset_select(self, _):
        sel = self.tree_preset.selection()
        if not sel:
            return
        for p in presets.PRESETS:
            if p[1] == sel[0]:
                self.preset_note.configure(text=f"{p[4]}　｜　下载量 {p[3]}")
                self.src_var.set(p[1])
                break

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
        name = downloader.sanitize(data.split("/")[-1] if kind != "archive"
                                   else os.path.basename(data.split("?")[0]))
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
        self.settings["last_model"] = m["name"]
        config.save_settings(self.settings)
        spec = m["spec"]
        self.lbl_model.configure(text=m["name"])
        parts = [detect.ENGINE_LABEL.get(spec["type"], "?"),
                 f"体积 {detect.human_size(m['size'])}",
                 f"ONNX {len(spec['variants'])} 个变体"]
        env = envs.of(self._env_id_of(m["name"]))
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
            if e["repo"].split("/")[-1] == name or e["repo"] == name or e["name"] == name:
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

        def work():
            try:
                spec = dict(m["spec"])
                if spec["type"] == "matcha" and not spec.get("vocoder"):
                    self.q.put(("status", "正在准备 Matcha 声码器（约 54 MB，仅第一次）…"))
                err = engine.ensure_ready(m["dir"], spec)
                if err:
                    self.q.put(("load_err", err))
                    return
                m["spec"] = spec
                tts = engine.get_tts(m["dir"], spec, v, int(self.settings.get("threads", 2)))
                self.q.put(("loaded", tts.sample_rate, tts.num_speakers))
            except Exception as e:
                self.q.put(("load_err", str(e)))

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
        if not self.current:
            messagebox.showinfo("提示", "先在左栏选一个模型，或下载一个推荐模型")
            return
        title, txt = self._current_text()
        if not txt:
            messagebox.showinfo("提示", "文本是空的")
            return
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
        self._run_synth([(m, title, txt) for m in self.models])

    def _run_synth(self, tasks):
        if self.busy:
            return
        self._set_busy(True)
        self.cancel_evt.clear()
        self.progress.configure(value=0)
        self.playlist = []
        sid = int(self.sid_var.get())
        speed = float(self.speed_var.get())
        threads = int(self.settings.get("threads", 2))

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
                    variant = self.current_variant if m is self.current and self.current_variant \
                        else (spec["variants"][0] if spec["variants"] else "")
                    tts = engine.get_tts(m["dir"], spec, variant, threads)
                    self.q.put(("loaded", tts.sample_rate, tts.num_speakers))
                    self.q.put(("status", f"({idx}/{len(tasks)}) 正在合成 {m['name']}…"))
                    t0 = datetime.datetime.now()

                    def cb(p):
                        self.q.put(("progress", p, f"合成中 {int(p * 100)}%"))

                    samples, sr = engine.synthesize(tts, txt, sid, speed, cb, self.cancel_evt)
                    dt = (datetime.datetime.now() - t0).total_seconds()
                    if self.cancel_evt.is_set() and len(samples) == 0:
                        break
                    dur = len(samples) / sr
                    stamp = datetime.datetime.now().strftime("%H%M%S")
                    safe = downloader.sanitize(m["name"])
                    path = os.path.join(config.outputs_dir(), f"{safe}_{stamp}.wav")
                    engine.save_wav(samples, sr, path)
                    item = {"path": path, "model": m["name"], "title": title,
                            "dur": dur, "gen": dt, "rtf": dt / max(dur, 0.01),
                            "samples": samples, "sr": sr, "score": "",
                            "time": datetime.datetime.now().strftime("%H:%M:%S")}
                    done_items.append(item)
                    self.q.put(("result", item))
                except Exception as e:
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
        self.status("已停止")

    # ---------------- 队列 ----------------
    def _poll_queue(self):
        try:
            while True:
                msg = self.q.get_nowait()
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
                    self.sid_max = max(0, n - 1)
                    self.sp_sid.configure(to=max(0, n - 1))
                    base = self.lbl_meta.cget("text").split("　｜　")[0]
                    self.lbl_meta.configure(text=f"{base}　｜　采样率 {sr} Hz　｜　说话人 {n if n else 1} 个")
                elif kind == "load_err":
                    self._set_busy(False)
                    self.lbl_meta.configure(text=f"模型加载失败：{msg[1]}")
                    self.status(f"加载失败：{msg[1]}", "#b91c1c")
                elif kind == "result":
                    self._add_result(msg[1])
                elif kind == "task_err":
                    self.status(msg[1], "#b91c1c")
                elif kind == "synth_done":
                    self._set_busy(False)
                    self.progress.configure(value=100)
                    items = msg[1]
                    if items:
                        self.status(f"完成 {len(items)} 条，开始播放", "#15803d")
                        self._start_playlist(items)
                    elif not self.cancel_evt.is_set():
                        self.status("没有生成音频", "#b45309")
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
                elif kind == "bench_err":
                    self.status(msg[1], "#b91c1c")
                elif kind == "bench_done":
                    self._set_busy(False)
                    self.progress.configure(value=100)
                    self._load_bench_table()
                    self._refresh_rank()
                    if not self.cancel_evt.is_set():
                        self.status("测评完成，结果已入库；可在「排行榜」查看综合分", "#15803d")
        except queue.Empty:
            pass
        self.after(80, self._poll_queue)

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
        self.lbl_wave.configure(
            text=f"{item['model']} · {item['title']} · {item['dur']:.1f} 秒 · 文件 {item['path']}")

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
            self._play_next()
            return
        player.play(item["path"])
        self.status(f"正在播放：{item['model']} · {item['title']}", ACCENT)
        self._play_after = self.after(max(300, int(item["dur"] * 1000) + 250), self._play_next)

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
        player.play(item["path"])
        self.status(f"重播：{item['model']} · {item['title']}", ACCENT)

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
        ttk.Label(head, text="模型档案：体积 · 底座 · 采样率 · 三端部署 · 商用许可 · 星标 · 定位",
                  style="Title.TLabel").pack(anchor="w")
        ttk.Label(head, text="中文朗读模型全部信息一览。下载过的模型会显示实测参数量与 RTF；"
                             "HF 模型可直接下载到试听台。", style="Muted.TLabel").pack(anchor="w")

        cols = ("name", "engine", "env", "backbone", "size", "sr", "spk", "deploy", "lic", "stars")
        wrap = ttk.Frame(tab)
        wrap.pack(fill="both", expand=True, padx=12)
        self.tree_cat = ttk.Treeview(wrap, columns=cols, show="headings", selectmode="browse")
        for col, txt, w, anchor in (("name", "模型", 180, "w"), ("engine", "引擎", 110, "w"),
                                    ("env", "环境要求", 96, "center"),
                                    ("backbone", "底座", 200, "w"), ("size", "体积", 130, "w"),
                                    ("sr", "采样率", 76, "center"), ("spk", "音色", 84, "w"),
                                    ("deploy", "三端 EXE/APK/WEB", 160, "center"),
                                    ("lic", "商用", 88, "center"), ("stars", "★", 56, "e")):
            self.tree_cat.heading(col, text=txt)
            self.tree_cat.column(col, width=w, anchor=anchor)
        sb = ttk.Scrollbar(wrap, orient="vertical", command=self.tree_cat.yview)
        self.tree_cat.configure(yscrollcommand=sb.set)
        self.tree_cat.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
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
        for level, meta in envs.LEVELS.items():
            self.tree_cat.tag_configure("env-" + level, foreground=meta["color"])
        for e in catalog.ALL:
            lic = license.classify(e.get("license", ""))
            d = e.get("deploy") or {"exe": "✅", "apk": "✅", "web": "✅"}
            env = envs.of(e["id"])
            self.tree_cat.insert("", "end", iid=e["id"], tags=("env-" + env["level"],), values=(
                e["name"], e["engine"], env["label"], e.get("backbone", ""), e.get("size_text", ""),
                e.get("sr", "—"), e.get("speakers", "—"),
                "  ".join([d.get("exe", "—"), d.get("apk", "—"), d.get("web", "—")]),
                lic["level"], e.get("stars", "-") or "-"))

    def _entry_card(self, e):
        lic = license.classify(e.get("license", ""))
        d = e.get("deploy") or {"exe": "✅", "apk": "✅", "web": "✅"}
        env = envs.of(e["id"])
        params = ""
        ddir = os.path.join(config.models_dir(), downloader.sanitize(e["repo"].split("/")[-1]))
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
            f"{e['name']}　｜　{e['engine']}　｜　环境要求：{env['label']}",
            f"仓库：{e['repo']}",
            f"地址：{catalog.repo_url(e)}",
            f"环境：{env['runtime']}",
            f"依赖：{env['deps']}　｜　显存：{env['vram']}　｜　磁盘：{env['disk']}",
            f"说明：{env['level_desc']}" + (f"　{e['note']}" if env.get("note") and e.get("note") else ""),
            f"底座：{e.get('backbone', '—')}　｜　参数量：{params or '—'}"
            + (f"　｜　体积：{e.get('size_text', '')}" if e.get("size_text") else ""),
            f"采样率：{e.get('sr', '—')}　｜　音色：{e.get('speakers', '—')}"
            + (f"　｜　RTF(4线程)：{e['rtf4']}" if e.get("rtf4") else ""),
            f"三端部署：EXE {d.get('exe', '—')}　APK {d.get('apk', '—')}　WEB {d.get('web', '—')}"
            + (f"　（{e['deploy_note']}）" if e.get("deploy_note") else ""),
            f"商用：{lic['level']}　｜　费用：{lic['fee']}　｜　许可：{lic['spdx']}",
            f"说明：{lic['note']}",
            f"中文定位 / 短板：{e.get('positioning') or ''}　{e.get('shortcoming', '')}".strip(),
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
        self.cat_entry = e

    def _copy_entry_url(self):
        e = getattr(self, "cat_entry", None)
        if not e:
            return
        self.clipboard_clear()
        self.clipboard_append(catalog.repo_url(e))
        self.status("仓库地址已复制到剪贴板", "#15803d")

    def _open_entry_url(self):
        e = getattr(self, "cat_entry", None)
        if not e:
            return
        try:
            import webbrowser
            webbrowser.open(catalog.repo_url(e))
        except Exception as err:
            messagebox.showerror("打开失败", str(err))

    def _download_entry(self):
        e = getattr(self, "cat_entry", None)
        if not e:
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
        self.var_threads = tk.IntVar(value=int(self.settings.get("threads", 4)))
        ttk.Spinbox(row, from_=1, to=16, width=4, textvariable=self.var_threads).pack(side="left")
        ttk.Label(row, text="重复").pack(side="left", padx=(10, 2))
        self.var_repeat = tk.IntVar(value=2)
        ttk.Spinbox(row, from_=1, to=5, width=4, textvariable=self.var_repeat).pack(side="left")

        g2 = ttk.LabelFrame(body, text=" 测试文本组合 ", padding=8)
        g2.grid(row=0, column=1, sticky="nsew")
        self.bench_sets = [
            ("阶梯 5 级（短句→数字→多音字→混读→长文）", list(texts.LADDER)),
            ("新闻标题 3 条", texts.TEXTS["新闻标题"][:3]),
            ("小说叙事 1 段", texts.TEXTS["小说叙事"][:1]),
            ("散文朗读 1 段", texts.TEXTS["朗读·散文诗歌"][:1]),
            ("演讲致辞 1 段", texts.TEXTS["演讲致辞"][:1]),
        ]
        self.bench_set_vars = []
        for i, (label, _) in enumerate(self.bench_sets):
            v = tk.BooleanVar(value=i in (0, 1))
            self.bench_set_vars.append(v)
            ttk.Checkbutton(g2, text=label, variable=v).pack(anchor="w", pady=2)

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
        ttk.Label(act, text="红底=词表没这个字会被丢掉；橙底=音素不被识别会读残",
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

        self._load_bench_table()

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
        self.tree_bench.delete(*self.tree_bench.get_children())
        results = bench.load_results()
        rows = ranking.build_rows(results)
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
        # 目录里没有的自定义模型也显示出来
        for key, b in results.items():
            if not b.get("ok") or key in shown:
                continue
            score = ranking.score_row(b, 1500.0, 1.0)
            self.tree_bench.insert("", "end", iid=key, values=(
                key, b.get("engine", ""), f"{b.get('sample_rate', 0)}",
                f"{b.get('size_mb', 0):.0f}", f"{b.get('params_m', 0):.1f}",
                f"{b.get('rtf_avg', 0):.2f}", f"{b.get('ttfa_ms', 0)}",
                f"{b.get('oov_rate', 0) * 100:.1f}", f"{b.get('oov_score', 100):.1f}",
                b.get("trunc", 0),
                f"{b.get('stability', 0) * 100:.1f}", f"{b.get('mem_mb', 0):.0f}",
                f"{score:.1f}"))

    def _refresh_bench_models(self):
        self.lb_bench.delete(0, "end")
        for m in self.models:
            self.lb_bench.insert("end", m["name"])
        if self.models:
            self.lb_bench.selection_set(0, "end")

    def _selected_bench_models(self):
        idx = self.lb_bench.curselection()
        return [self.models[i] for i in idx if i < len(self.models)]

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
        threads = max(1, int(self.var_threads.get()))
        repeats = max(1, int(self.var_repeat.get()))
        self.settings["threads"] = threads
        config.save_settings(self.settings)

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
                else:
                    self.q.put(("bench_err", f"{m['name']}：{res.get('error')}"))
            self.q.put(("bench_done", len(models)))

        threading.Thread(target=work, daemon=True).start()

    def _bench_res(self, iid):
        """把表格行（仓库地址或模型名）换算成测评结果。"""
        if not iid:
            return None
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
                 f"缺口得分 {res.get('oov_score', 100)}　｜　问题字："
                 f"{'、'.join(res.get('oov_words') or []) or '无'}　"
                 f"（红底=词表缺失会被丢掉，橙底=音素不被识别会读残）")
        for r in rows:
            marks = {m["i"]: m["kind"] for m in r.get("oov_marks", [])}
            self.gap_text.insert("end", f"【{r.get('title', '')}】缺口得分 {r.get('gap_score', 100)}"
                                       f"（{r.get('grade', 'A')}）　{r.get('oov', 0)} 字受影响\n", "ok")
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
        self.status("测评结果已清空")

    def _export_report(self):
        rows = ranking.build_rows(bench.load_results())
        out_dir = config.outputs_dir()
        html_path = os.path.join(out_dir, "中文朗读模型评测报告.html")
        csv_path = os.path.join(out_dir, "中文朗读模型排行榜.csv")
        ranking.export_html(html_path, rows)
        ranking.export_csv(csv_path, rows)
        self.status(f"报告已导出：{html_path}", "#15803d")
        try:
            os.startfile(html_path)
        except Exception:
            pass

    # ---------------- 排行榜 --------------
    def _build_rank(self, tab):
        head = ttk.Frame(tab)
        head.pack(fill="x", padx=12, pady=(10, 4))
        ttk.Label(head, text="中文朗读模型综合排行榜", style="Title.TLabel").pack(anchor="w")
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
                "lic", "stars", "gap", "score", "elo")
        wrap = ttk.Frame(tab)
        wrap.pack(fill="both", expand=True, padx=12)
        self.tree_rank = ttk.Treeview(wrap, columns=cols, show="headings", selectmode="browse")
        for col, txt, w, anchor in (("rank", "#", 40, "center"), ("name", "模型", 190, "w"),
                                    ("env", "环境", 84, "center"),
                                    ("engine", "引擎", 96, "w"), ("sr", "采样率", 72, "center"),
                                    ("size", "体积", 116, "w"), ("params", "参数M", 60, "e"),
                                    ("rtf", "RTF", 52, "e"), ("spk", "音色", 76, "w"),
                                    ("deploy", "三端", 112, "center"), ("lic", "商用", 86, "center"),
                                    ("stars", "★", 52, "e"), ("gap", "缺口分", 60, "e"),
                                    ("score", "综合分", 62, "e"), ("elo", "Elo", 56, "e")):
            self.tree_rank.heading(col, text=txt)
            self.tree_rank.column(col, width=w, anchor=anchor)
        sb = ttk.Scrollbar(wrap, orient="vertical", command=self.tree_rank.yview)
        self.tree_rank.configure(yscrollcommand=sb.set)
        self.tree_rank.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        self.tree_rank.bind("<Double-1>", lambda e: self._rank_detail())

        self.rank_note = ttk.Label(tab, text="", style="Muted.TLabel", wraplength=1100)
        self.rank_note.pack(anchor="w", padx=12, pady=(6, 10))

        self._refresh_rank()

    def _refresh_rank(self):
        self.tree_rank.delete(*self.tree_rank.get_children())
        rows = ranking.build_rows(bench.load_results())
        self.rank_rows = {r["repo"]: r for r in rows}
        for i, r in enumerate(rows, 1):
            self.tree_rank.insert("", "end", iid=r["repo"], values=(
                i, r["name"], r["env_label"], r["engine"], r["sr"], r["size"],
                "—" if r["params"] is None else f"{r['params']:.1f}",
                "—" if r["rtf"] is None else f"{r['rtf']:.2f}",
                r["speakers"], "  ".join([r["deploy"].get("exe", "—"), r["deploy"].get("apk", "—"),
                                          r["deploy"].get("web", "—")]),
                r["license"]["level"], r["stars"] or "-",
                "—" if r.get("oov_score") is None else f"{r['oov_score']:.1f}",
                "—" if r["score"] is None else f"{r['score']:.1f}",
                "—" if r["elo"] is None else f"{r['elo']:.0f}"))
        n_bench = sum(1 for r in rows if r["bench"])
        self.rank_note.configure(
            text=f"共 {len(rows)} 个模型，其中 {n_bench} 个已有实测数据；"
                 f"★ 为 GitHub 星标（HF 模型无星标）；RTF 为 4 线程实测，非实测显示「—」。"
                 f"参数量由 ONNX 字节数估算。")

    def _rank_detail(self):
        sel = self.tree_rank.selection()
        if not sel:
            return
        e = next((x for x in catalog.ALL if x["repo"] == sel[0]), None)
        if not e:
            return
        EntryDialog(self, self._entry_card(e), e["name"])

    def _blind_test(self):
        if len(self.models) < 2:
            messagebox.showinfo("提示", "盲听需要至少 2 个已下载模型")
            return
        self.blind = BlindDialog(self, self.models, int(self.settings.get("threads", 4)),
                                 on_result=self._blind_result)

    def _blind_result(self, name_a, name_b, winner):
        ranking.elo_update(name_a, name_b, winner)
        self._refresh_rank()
        self._load_bench_table()
        self.status(f"已记录盲听：{name_a} vs {name_b} → {winner}", "#15803d")

    # ---------------- 镜像与加速 --------------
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
    def __init__(self, master, text, title="模型档案"):
        super().__init__(master)
        self.title(title)
        self.configure(bg=CARD)
        self.geometry("760x420")
        t = tk.Text(self, wrap="word", font=master.f_base, bd=0, padx=14, pady=12,
                    highlightthickness=1, highlightbackground="#e5e7eb")
        t.pack(fill="both", expand=True, padx=12, pady=12)
        t.insert("1.0", text)
        t.configure(state="disabled")
        ttk.Button(self, text="关闭", command=self.destroy).pack(pady=(0, 10))


class BlindDialog(tk.Toplevel):
    """盲听 A/B：随机顺序播放两个模型的同一句文本，投票后累加 Elo。"""

    def __init__(self, master, models, threads, on_result):
        super().__init__(master)
        self.title("盲听 A/B")
        self.configure(bg=CARD)
        self.geometry("520x300")
        self.models = models
        self.threads = threads
        self.on_result = on_result
        self.master_app = master
        self.voted = False
        self.text = texts.LADDER[2][1]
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
                    tts = engine.get_tts(m["dir"], spec, spec["variants"][0], self.threads)
                    samples, sr = engine.synthesize(tts, self.text, 0, 1.0, None, app.cancel_evt)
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
        self.after(int(self.paths["a"][1] * 1000) + 300, lambda: self._play("b"))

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
