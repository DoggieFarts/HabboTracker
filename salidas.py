"""
Salidas de tienda: qué pasa con el precio de un furni cuando lo quitan del catálogo de la tienda.

Ni Habbo ni la furnidata dicen cuándo un furni deja de venderse en la tienda (el campo offerid vale -1 en
casi todos, estén a la venta o no), así que se deduce del precio:

  1. Lanzamiento: el primer día con ventas. Mientras está en la tienda, el precio del Mercadillo se queda
     pegado al de la tienda: nadie paga más de lo que cuesta nuevo. El precio de lanzamiento (p0) es la
     mediana de sus primeros 3 días con ventas.
  2. Salida: dentro de los 40 días siguientes, el primer día en que el precio promedio llega a 1.3 × p0 y al
     día siguiente sigue en 1.2 × p0 o más (o es el último día que hay). Un salto así no puede pasar con el
     furni a la venta en la tienda.

Con esas salidas mide, a 1, 3, 7, 14, 30, 60 y 90 días, cuánto valía cada furni contra su precio de
lanzamiento. La página toma esa distribución para cualquier furni que acaba de salir: lo más probable, el
rango y la probabilidad de que en 7 y 30 días esté arriba del precio en vivo.

Se probaron (sin mirar el futuro) separaciones por tipo de furni (raro, de catálogo, LTD), tamaño del salto,
volumen en la tienda, precio y ventas del día siguiente: ninguna le ganó a usar todas las salidas juntas, así
que no se usan. Tomar como base el precio de lanzamiento se equivocó menos que tomar el precio del salto.

Salida: sitio/salidas.json. Solo usa la biblioteca estándar de Python.

Uso: python salidas.py --sitio sitio
"""

from __future__ import annotations

import argparse
import json
import math
import statistics as st
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from recolector import KEEP_DAYS, TZ, file_name, load_json, save_json

JUMP = 1.3            # el salto que marca la salida, contra el precio de lanzamiento
CONFIRM = 1.2         # el día siguiente tiene que seguir arriba de esto
MAX_DAYS = 40         # días después del lanzamiento en que se busca la salida
MIN_SOLD = 20         # ventas por día en sus primeros días: con menos, un salto puede ser una sola venta rara
MIN_PRICE = 3         # créditos: abajo de esto, un crédito ya es +33%
LAUNCH_DAYS = 3       # días con ventas que forman el precio de lanzamiento
HORIZONS = [1, 3, 7, 14, 30, 60, 90]
FILL_DAYS = 3         # si ese día no hubo ventas, vale el siguiente con ventas hasta 3 días después
MIN_POOL = 30         # salidas terminadas necesarias para pronosticar
REPORT_HORIZONS = (7, 30)


def detect(days: dict[str, list], today: date) -> dict | None:
    """Lanzamiento y salida de un furni a partir de su historial diario [promedio, vendidos, ofertas, más_baja]."""
    rows = sorted((date.fromisoformat(d), v) for d, v in days.items())
    by_day = dict(rows)
    sales = [(d, v) for d, v in rows if v[0] and v[1]]
    if len(sales) < LAUNCH_DAYS:
        return None
    d0 = sales[0][0]
    # el historial guardado empieza hace 2 años: lo que ya se vendía en sus primeras semanas no se lanzó ahí
    if d0 <= today - timedelta(days=KEEP_DAYS - 40):
        return None
    first = sales[:LAUNCH_DAYS]
    p0 = st.median(v[0] for _, v in first)
    sold0 = st.mean(v[1] for _, v in first)
    if p0 < MIN_PRICE or sold0 < MIN_SOLD:
        return None
    out = {"launch": d0, "p0": p0, "sold0": sold0, "exit": None, "peak": None}
    for d, v in sales[LAUNCH_DAYS - 1:]:
        if (d - d0).days > MAX_DAYS:
            break
        if v[0] < JUMP * p0:
            continue
        nxt = by_day.get(d + timedelta(days=1))
        if nxt and nxt[0]:
            if nxt[0] < CONFIRM * p0:
                continue
        elif d < max(by_day):   # al día siguiente no hubo ventas y no es el último día: no se confirma
            continue
        out["exit"], out["peak"] = d, v[0]
        break
    return out


def path_after(days: dict[str, list], exit_day: date, p0: float, today: date) -> list:
    """Precio a 1, 3, 7… días de la salida, contra el de lanzamiento. None si todavía no llega ese día."""
    out = []
    for h in HORIZONS:
        if exit_day + timedelta(days=h) > today - timedelta(days=1):
            out.append(None)
            continue
        val = None
        for j in range(FILL_DAYS + 1):
            v = days.get((exit_day + timedelta(days=h + j)).isoformat())
            if v and v[0]:
                val = round(v[0] / p0, 3)
                break
        out.append(val)
    return out


def quantile(values: list[float], q: float) -> float:
    v = sorted(values)
    x = q * (len(v) - 1)
    i = int(math.floor(x))
    return v[i] if i + 1 >= len(v) else v[i] + (v[i + 1] - v[i]) * (x - i)


def walk_forward(events: list[dict]) -> dict:
    """Mide el pronóstico como lo usaría la página, sin mirar el futuro: para cada salida, usa solo las salidas
    cuyo resultado ya se conocía ese día. Rango 10–90 y dirección (arriba o abajo del precio del salto)."""
    report = {}
    for h in REPORT_HORIZONS:
        i = HORIZONS.index(h)
        done = sorted((e for e in events if e["r"][i] is not None), key=lambda e: e["exit"])
        n = inside = hit = 0
        brier = brier_base = 0.0
        for e in done:
            pool = [b["r"][i] for b in done if b["exit"] + timedelta(days=h + FILL_DAYS) < e["exit"]]
            if len(pool) < MIN_POOL:
                continue
            y, peak = e["r"][i], e["peak"] / e["p0"]
            lo, hi = quantile(pool, 0.1), quantile(pool, 0.9)
            p_up = sum(v >= peak for v in pool) / len(pool)
            up = 1.0 if y >= peak else 0.0
            n += 1
            inside += lo <= y <= hi
            hit += (p_up >= 0.5) == (y >= peak)
            brier += (p_up - up) ** 2
            brier_base += (0.5 - up) ** 2
        if n:
            report[str(h)] = {"n": n, "coverage80": round(inside / n, 3), "direction": round(hit / n, 3),
                              "brier": round(brier / n, 3), "brier_coin": round(brier_base / n, 3)}
    return report


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--sitio", default="sitio")
    args = parser.parse_args()
    site = Path(args.sitio)
    index = load_json(site / "indice.json", {})
    items = index.get("items", {})
    if not items:
        print("No hay índice: nada que calcular.")
        return 0
    today = datetime.now(TZ).date()

    events, candidates = [], {}
    for key in items:
        kind, cls = key.split(":", 1)
        days = load_json(site / "h" / kind / f"{file_name(cls)}.json", {}).get("d", {})
        if len(days) < LAUNCH_DAYS:
            continue
        info = detect(days, today)
        if not info:
            continue
        if info["exit"]:
            events.append({"k": key, **info, "r": path_after(days, info["exit"], info["p0"], today)})
        elif (today - info["launch"]).days <= MAX_DAYS:
            # todavía en la tienda (o salió hoy): la página lo marca con el precio en vivo
            candidates[key] = [info["launch"].isoformat(), info["p0"], round(info["sold0"])]

    events.sort(key=lambda e: e["exit"])
    report = walk_forward(events)
    save_json(site / "salidas.json", {
        "generated": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "params": {"jump": JUMP, "confirm": CONFIRM, "max_days": MAX_DAYS, "min_sold": MIN_SOLD,
                   "min_price": MIN_PRICE, "fill_days": FILL_DAYS, "min_pool": MIN_POOL},
        "horizons": HORIZONS,
        # [furni, lanzamiento, salida, precio de lanzamiento, precio del día de la salida, ventas/día en la
        #  tienda, precio a 1, 3, 7… días contra el de lanzamiento]
        "events": [[e["k"], e["launch"].isoformat(), e["exit"].isoformat(), e["p0"], e["peak"],
                    round(e["sold0"]), e["r"]] for e in events],
        "candidates": candidates,
        "report": report,
    })
    print(f"Salidas de tienda: {len(events)} detectadas, {len(candidates)} lanzamientos recientes en observación.")
    for h, r in report.items():
        print(f"  a {h} días ({r['n']} salidas no vistas): el rango 10–90 contuvo el precio real {r['coverage80']:.0%} "
              f"de las veces; dirección contra el precio del salto acertada {r['direction']:.0%}; "
              f"Brier {r['brier']:.3f} (moneda al aire: {r['brier_coin']:.3f}).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
