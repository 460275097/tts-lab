import os, sys
sys.path.insert(0, r"E:\AI\doubao\TTS-LAB")
from app import bench, ranking
rows = ranking.build_rows(bench.load_results())
o = os.path.join(r"E:\AI\doubao\TTS-LAB", "outputs")
ranking.export_html(os.path.join(o, "中文朗读模型评测报告.html"), rows)
ranking.export_csv(os.path.join(o, "中文朗读模型排行榜.csv"), rows)
ranking.export_gaps_html(os.path.join(o, "读音缺口对照报告.html"), bench.load_results())
print("ok")
for r in rows[:6]:
    print(r["name"], r["env_label"], r.get("oov_score"), r["score"])
