import sys
sys.path.insert(0, r"E:\AI\doubao\TTS-LAB")
from app import mirrors
for m in mirrors.MIRRORS:
    r = mirrors.speed_test(m)
    print(f"{m['name']:24s} ok={r['ok']} {r['ms']}ms {r['kbps']:.0f}KB/s {r['err']}")
