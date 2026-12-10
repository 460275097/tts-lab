import sys
sys.path.insert(0, r"E:\AI\doubao\TTS-LAB")
from app.ui import App
a = App(); a.update()
for iid in a.tree_bench.get_children():
    if "huayan" in iid:
        a.tree_bench.selection_set(iid); a.update()
        print(iid)
        print("weak ranges", len(a.gap_text.tag_ranges("weak"))//2, "drop", len(a.gap_text.tag_ranges("drop"))//2)
        for r in a.gap_text.tag_ranges("weak")[:2]:
            print(repr(a.gap_text.get(r, "sel.end" if False else "end-1c")[:0]))
        break
a.destroy()
