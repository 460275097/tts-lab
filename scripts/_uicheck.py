import sys
sys.path.insert(0, r"E:\AI\doubao\TTS-LAB")
from app.ui import App
a = App(); a.update()
cols = a.tree_rank["columns"]
kids = a.tree_rank.get_children()
print("cols", len(cols), "rows", len(kids))
if kids:
    v = a.tree_rank.item(kids[0], "values")
    print("vals", len(v), v)
bc = a.tree_bench["columns"]; bk = a.tree_bench.get_children()
print("bench cols", len(bc), "rows", len(bk))
if bk:
    print("bench vals", len(a.tree_bench.item(bk[0], "values")))
    a.tree_bench.selection_set(bk[1] if len(bk) > 1 else bk[0]); a.update()
    print("gap text chars", len(a.gap_text.get("1.0", "end")))
print("mirror rows", len(a.tree_mirror.get_children()))
print("tabs", a.nb.index("end"))
a.destroy()
