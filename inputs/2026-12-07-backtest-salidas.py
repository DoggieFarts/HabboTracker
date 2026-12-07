"""Backtest walk-forward del pronóstico de salidas tal como lo usa la página (sin modelo nuevo):
para cada salida, solo con salidas cuyo resultado ya se conocía ese día.
Uso: python inputs/2026-12-07-backtest-salidas.py sitio/salidas.json salida.json"""
import json, statistics as st, sys
from datetime import date, timedelta
d = json.load(open(sys.argv[1] if len(sys.argv) > 1 else "salidas.json")); H = d["horizons"]; FILL = d["params"]["fill_days"]
def q(v, p):
    v = sorted(v); x = p * (len(v) - 1); i = int(x)
    return v[i] if i + 1 >= len(v) else v[i] + (v[i + 1] - v[i]) * (x - i)
E = [dict(k=e[0], exit=date.fromisoformat(e[2]), p0=e[3], peak=e[4], r=e[6]) for e in d["events"]]
out = {}
for h in (7, 30):
    i = H.index(h); done = sorted((e for e in E if e["r"][i] is not None), key=lambda e: e["exit"])
    rows = []
    for e in done:
        pool = [b["r"][i] for b in done if b["exit"] + timedelta(days=h + FILL) < e["exit"]]
        if len(pool) < 30: continue
        rows.append(dict(exit=e["exit"].isoformat(), actual=e["r"][i] * e["p0"], pred=q(pool, .5) * e["p0"],
                         lo=q(pool, .1) * e["p0"], hi=q(pool, .9) * e["p0"], naive_peak=e["peak"], naive_launch=e["p0"]))
    out[h] = rows
json.dump(out, open(sys.argv[2] if len(sys.argv) > 2 else "backtest.json", "w"), indent=0)
print({h: len(r) for h, r in out.items()})
