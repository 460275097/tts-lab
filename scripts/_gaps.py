import sys, os
sys.path.insert(0, r"E:\AI\doubao\TTS-LAB")
from app import bench, ranking
r = bench.load_results()
p = os.path.join(r"E:\AI\doubao\TTS-LAB", "outputs", "读音缺口对照报告.html")
ranking.export_gaps_html(p, r)
print("ok", os.path.getsize(p))
for k, v in r.items():
    print(k, v.get("oov_rate"), v.get("oov_score"), (v.get("oov_words") or [])[:8])
