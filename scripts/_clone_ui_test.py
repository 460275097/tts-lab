# -*- coding: utf-8 -*-
"""v1.6.0 克隆页签自动化巡检：界面构建 + 目录/榜单/参考音 + Pocket 克隆试听 + 导入(FLAC) + 原有基线计数。"""
import os
import sys
import time
import tempfile
import traceback

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)

import numpy as np  # noqa: E402

from app import clone, clone_catalog, clone_rank, config, presets, catalog, envs, player, texts  # noqa: E402
from app import ui  # noqa: E402

POPUPS = []


def patch():
    def mk(name, ret):
        def f(*a, **k):
            POPUPS.append((name, str(a[0])[:60] if a else "", str(a[1])[:160] if len(a) > 1 else ""))
            return ret
        return f

    ui.messagebox.showinfo = mk("info", "ok")
    ui.messagebox.showwarning = mk("warn", "ok")
    ui.messagebox.showerror = mk("error", "ok")
    ui.messagebox.askyesno = mk("askyesno", False)
    ui.simpledialog.askstring = mk("askstring", "测试参考文本")
    player.play = lambda path: True


def main():
    patch()
    errs = []
    app = ui.App()
    app.update()

    def chk(name, cond, detail=""):
        print(("PASS " if cond else "FAIL ") + name + ((" · " + str(detail)) if detail != "" else ""))
        if not cond:
            errs.append(name)

    try:
        # 1) 页签数量与第 7 / 8 页签
        chk("页签数=8", len(app.nb.tabs()) == 8, len(app.nb.tabs()))
        chk("第7页签标题含克隆", "克隆" in app.nb.tab(app.nb.tabs()[6], "text"), app.nb.tab(app.nb.tabs()[6], "text"))
        chk("第8页签标题含情绪", "情绪" in app.nb.tab(app.nb.tabs()[7], "text"), app.nb.tab(app.nb.tabs()[7], "text"))
        chk("克隆子页签=5", len(app.clone_nb.tabs()) == 5, [app.clone_nb.tab(t, "text").strip() for t in app.clone_nb.tabs()])

        # 2) 参考音库：内置 16 段（4 普通 + 12 情绪参考音，v1.7.0）
        refs = clone.list_refs()
        bi = [r for r in refs if r.get("builtin")]
        chk("内置参考音=16", len(bi) == 16, len(bi))
        chk("内置含中英男女", {r["id"] for r in bi} >= {"builtin-zh-female", "builtin-zh-male", "builtin-en-female", "builtin-en-male"},
            [r["id"] for r in bi])
        chk("内置含 12 段情绪参考音", len([r for r in bi if r.get("emotion")]) == 12,
            [r["id"] for r in bi if r.get("emotion")])
        chk("内置时长 2-15s", all(clone.MIN_SEC <= float(r["duration"]) <= clone.MAX_SEC for r in bi),
            [(r["id"], round(float(r["duration"]), 2)) for r in bi])
        chk("参考音库表格=内置数", len(app.tree_refs.get_children()) == len(refs), len(app.tree_refs.get_children()))
        chk("参考音下拉框=", len(app.cb_clone_ref.cget("values")) == len(refs), len(app.cb_clone_ref.cget("values")))

        # 3) 克隆目录
        chk("克隆目录可下载=6", len(clone_catalog.DOWNLOADABLE) == 6, len(clone_catalog.DOWNLOADABLE))
        chk("仅档案听不了>=15", len(clone_catalog.ARCHIVE_ONLY) >= 15, len(clone_catalog.ARCHIVE_ONLY))
        chk("克隆目录表格=23", len(app.tree_clone_cat.get_children()) == 6 + len(clone_catalog.ARCHIVE_ONLY),
            len(app.tree_clone_cat.get_children()))
        dl_ids = [e["id"] for e in clone_catalog.DOWNLOADABLE if clone_catalog.is_downloaded(e)]
        chk("已下载克隆模型>=2", len(dl_ids) >= 2, dl_ids)
        # 标签颜色与标识
        st = [app.tree_clone_cat.set(i, "status") for i in app.tree_clone_cat.get_children()]
        chk("目录有✅已下载标识", "✅已下载" in st, sorted(set(st)))
        chk("目录有仅档案·听不了标识", "仅档案·听不了" in st)
        tags = set()
        for i in app.tree_clone_cat.get_children():
            tags.update(app.tree_clone_cat.item(i, "tags"))
        chk("目录含克隆语言标签", {"lang-mix", "lang-en"} <= tags, tags)
        names = [clone_catalog.tagged_name(e) for e in clone_catalog.DOWNLOADABLE]
        chk("克隆标识前缀", all(n.startswith("[克隆·") for n in names), names)
        chk("克隆模型含中/英/混合", {e["lang"] for e in clone_catalog.DOWNLOADABLE} == {"en", "mix"},
            {e["lang"] for e in clone_catalog.DOWNLOADABLE})

        # 4) 克隆文本库
        chk("克隆文本库 4/4/4", all(len(texts.clone_items(c)) == 4 for c in texts.CLONE_CATEGORIES),
            [len(texts.clone_items(c)) for c in texts.CLONE_CATEGORIES])
        chk("原文本库 CATEGORIES 未变", texts.CATEGORIES[:len(texts.ZH_CATEGORIES)] == texts.ZH_CATEGORIES)
        chk("克隆文本库界面条数=4", app.lb_clone_items.size() == 4, app.lb_clone_items.size())

        # 5) 克隆模型下拉 + 标签
        vals = app.cb_clone_model.cget("values")
        chk("克隆模型下拉含✅已下载", len(vals) >= 2 and all(v.startswith("✅已下载") for v in vals), vals)

        # 6) 克隆排行榜（实测榜 + 调研榜）
        rows_live = app.tree_clone_rank.get_children()
        rows_res = app.tree_clone_research.get_children()
        chk("克隆实测榜行数=6+", len(rows_live) >= 6, len(rows_live))
        chk("克隆调研榜行数=23", len(rows_res) == 6 + len(clone_catalog.ARCHIVE_ONLY), len(rows_res))
        scores = []
        for i in rows_live:
            v = app.tree_clone_rank.item(i, "values")
            scores.append((v[1], v[9]))
        measured = [s for s in scores if s[1] != "未实测"]
        chk("克隆实测榜有实测分", len(measured) >= 2, measured[:4])
        chk("实测榜有音色相似列", all("音色相似" in app.tree_clone_rank.heading(c, "text") or
                                  app.tree_clone_rank.column(c, "width") > 0 for c in ("sim",)))
        # 克隆榜与中文/英文榜互不混排：克隆榜名字都带 [克隆·
        chk("克隆榜名称均带标签", all(v[1].startswith("[克隆·") for v in
                                   [app.tree_clone_rank.item(i, "values") for i in rows_live]))
        chk("调研榜含仅档案标识", any("仅档案" in app.tree_clone_research.item(i, "values")[8] for i in rows_res))

        # 7) 已下载 / 已内置 标识（原有列表）
        st_preset = [app.tree_preset.set(i, "status") for i in app.tree_preset.get_children()]
        chk("推荐列表状态列存在且有✅已下载", "✅已下载" in st_preset and "—" in st_preset,
            f"{st_preset.count('✅已下载')}/{len(st_preset)}")
        st_cat = [app.tree_cat.set(i, "status") for i in app.tree_cat.get_children()]
        chk("中文档案状态列存在", len(st_cat) > 10 and ("✅已下载" in st_cat), f"dl={st_cat.count('✅已下载')}/{len(st_cat)}")
        st_cat_en = [app.tree_cat_en.set(i, "status") for i in app.tree_cat_en.get_children()]
        chk("英文档案状态列存在", len(st_cat_en) > 10 and ("✅已下载" in st_cat_en),
            f"dl={st_cat_en.count('✅已下载')}/{len(st_cat_en)}")
        chk("档案不含克隆模型(隔离)", all(not n.startswith("[克隆") for n in
                                    [app.tree_cat.item(i, "values")[0] for i in app.tree_cat.get_children()]))

        # 8) 克隆试听（Pocket TTS int8，英文，内置英文参考音）
        target_disp = next((d for d, m in app._clone_model_map.items() if m["spec"].get("type") == "pocket"), "")
        chk("下拉含 Pocket 克隆模型", bool(target_disp), target_disp)
        if target_disp:
            app.clone_model_var.set(target_disp)
            app._on_clone_model_pick(None)
            app.update()
            chk("选 Pocket 后自动切到克隆·英文", app.clone_text_cat.get() == "克隆·英文", app.clone_text_cat.get())
            app._clone_test_current()
            dl = time.time() + 120
            while time.time() < dl and (app.busy or not app.clone_results):
                app.update()
                time.sleep(0.05)
            app.update()
            chk("Pocket 克隆试听出结果", len(app.clone_results) >= 1, list(app.clone_results.keys()))
            if app.clone_results:
                it = list(app.clone_results.values())[-1]
                chk("克隆结果有音色相似(近似)>0", float(it["sim"]) > 0, it["sim"])
                chk("克隆结果 wav 存在", os.path.exists(it["path"]), it["path"])
                chk("克隆结果时长>0.5s", it["dur"] > 0.5, round(it["dur"], 2))
                chk("克隆结果表有行", len(app.tree_clone_res.get_children()) >= 1)

        # 9) OOV 染色（ZipVoice 词表 + 中文克隆文本）
        zv_disp = next((d for d, m in app._clone_model_map.items() if m["spec"].get("type") == "zipvoice"), "")
        chk("下拉含 ZipVoice 克隆模型", bool(zv_disp), zv_disp)
        if zv_disp:
            app.clone_model_var.set(zv_disp)
            app._on_clone_model_pick(None)
            app.clone_text_cat.set("克隆·中英混合")
            app._clone_fill_texts()
            app.update()
            lbl = app.lbl_clone_oov.cget("text")
            chk("ZipVoice OOV 提示已显示", ("词表" in lbl) or ("读不全" in lbl), lbl[:60])
            # 造一个词表里确实没有的汉字看是否标红
            vc = app._clone_vocab(app._clone_selected_model()) or {}
            miss_ch = next((chr(c) for c in range(0x4e00, 0xa000) if chr(c) not in (vc.get("chars") or set())), "")
            chk("找到词表缺口字", bool(miss_ch), miss_ch)
            app.clone_editor.delete("1.0", "end")
            app.clone_editor.insert("1.0", f"今天天气真好，{miss_ch}。")
            app._clone_update_oov()
            app.update()
            rng = app.clone_editor.tag_ranges("oov_drop")
            rng_text = app.clone_editor.get(str(rng[0]), str(rng[1])) if rng else ""
            chk("OOV 缺字被标红(oov_drop)", len(rng) > 0, f"{len(rng)//2} 字: {rng_text}")
            chk("OOV 提示含缺口字", miss_ch in app.lbl_clone_oov.cget("text"), app.lbl_clone_oov.cget("text")[:80])
            app.clone_text_cat.set("克隆·中文")
            app._clone_fill_texts()
            app.update()

        # 10) 参考音导入（FLAC，经 soundfile）→ 校验 → 删除
        try:
            import soundfile as sf
            tmp = os.path.join(tempfile.gettempdir(), "_clone_test_ref.flac")
            sr = 22050
            t = np.linspace(0, 4.0, int(sr * 4.0), endpoint=False)
            x = (0.25 * np.sin(2 * np.pi * 220 * t) * (0.5 + 0.5 * np.sin(2 * np.pi * 2 * t))).astype(np.float32)
            sf.write(tmp, x, sr, format="FLAC")
            res = clone.import_file(tmp, name="测试导入FLAC", text="这是一个四秒钟的测试参考音频。", lang="", auto_lang=True)
            e = res["entry"]
            chk("FLAC 导入成功", os.path.exists(clone.ref_path(e["id"])) and e["sr"] == sr, (e["id"], e["duration"], e["sr"]))
            chk("FLAC 转成标准 WAV", os.path.exists(clone.ref_path(e["id"])) and open(clone.ref_path(e["id"]), "rb").read(4) == b"RIFF")
            chk("FLAC 导入体检字段", "check" in res and res["check"]["ok"], res["check"])
            app._refresh_clone_refs()
            chk("导入后参考音库+1", any(r["id"] == e["id"] for r in clone.list_refs()))
            chk("可删自建参考音", clone.delete_ref(e["id"]) and not os.path.exists(clone.ref_path(e["id"])))
            os.remove(tmp)
        except Exception as ex:
            chk("FLAC 导入流程", False, f"{type(ex).__name__}: {ex}")
            traceback.print_exc()

        # 11) 录音器接口存在性（不真的开麦）
        chk("Recorder 接口存在", hasattr(clone.Recorder, "start") and hasattr(clone.Recorder, "stop"))
        chk("录音上限 15s 常量", clone.REC_MAX_SEC == 15 and clone.MIN_SEC == 2)

        # 12) 原有基线计数
        zh_rank = [app.tree_rank.item(i, "values") for i in app.tree_rank.get_children()]
        en_rank = [app.tree_rank_en.item(i, "values") for i in app.tree_rank_en.get_children()]
        en_res = app.tree_erank.get_children()
        chk("中文榜 21 行", len(zh_rank) == 21, len(zh_rank))
        zh_scored = [r for r in zh_rank if str(r[13]).strip() not in ("", "—", "-", "未测评")]
        chk("中文榜有实测分 4 行", len(zh_scored) == 4, [(r[1], r[13]) for r in zh_scored])
        chk("英文实测榜 50 行", len(en_rank) == 50, len(en_rank))
        chk("调研榜 24 行", len(en_res) == 24, len(en_res))
        chk("中文档案 21 行", len(app.tree_cat.get_children()) == 21, len(app.tree_cat.get_children()))
        chk("英文档案 49 行", len(app.tree_cat_en.get_children()) == 49, len(app.tree_cat_en.get_children()))
        chk("推荐模型 44 条", len(presets.PRESETS) == 44, len(presets.PRESETS))
        chk("档案总条目 70 条", len(catalog.ALL) == 70, len(catalog.ALL))
        chk("环境 70 条", len(envs.ENV) == 70, len(envs.ENV))
        chk("克隆文本未混入原 CATEGORIES", all("克隆" not in c for c in texts.CATEGORIES), texts.CATEGORIES)

        # 13) 克隆导出 CSV
        try:
            p = os.path.join(config.outputs_dir(), "_clone_test_export.csv")
            clone_rank.export_csv(p, clone_rank.build_rows("all"))
            chk("克隆榜 CSV 导出", os.path.exists(p) and os.path.getsize(p) > 100)
            os.remove(p)
        except Exception as ex:
            chk("克隆榜 CSV 导出", False, ex)

        # 14) 支持范围说明（七类）可打开
        try:
            app._show_support_scope()
            app.update()
            chk("支持范围弹窗可打开", True)
        except Exception as ex:
            chk("支持范围弹窗可打开", False, ex)

    finally:
        print("POPUPS:", POPUPS)
        try:
            player.stop()
        except Exception:
            pass
        app.destroy()
    print("RESULT:", "ALL PASS" if not errs else f"FAILED {len(errs)}: {errs}")
    return 0 if not errs else 1


if __name__ == "__main__":
    sys.exit(main())