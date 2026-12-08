"""
Recolector de Mercadillo para GitHub Actions (versión con todos los furnis).

No necesitas elegir furnis: el recolector descarga el catálogo completo del hotel,
revisa cada semana todos los furnis (una séptima parte por día) y sigue a diario
los que tienen ventas en los últimos 30 días. avisos.json solo sirve para que
GitHub te avise cuando un furni llega al precio que quieres.

Uso:
    python recolector.py --sitio sitio             corrida diaria normal
    python recolector.py --sitio sitio --completo  revisa el catálogo entero de una vez

Solo usa la biblioteca estándar de Python.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import re
import sys
import time
import urllib.error
import urllib.request
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).parent
AVISOS = ROOT / "avisos.json"

HOTELS = {
    "habbo.es": "https://www.habbo.es",
    "habbo.com": "https://www.habbo.com",
    "habbo.com.br": "https://www.habbo.com.br",
    "habbo.de": "https://www.habbo.de",
    "habbo.fr": "https://www.habbo.fr",
    "habbo.it": "https://www.habbo.it",
    "habbo.nl": "https://www.habbo.nl",
    "habbo.fi": "https://www.habbo.fi",
    "habbo.com.tr": "https://www.habbo.com.tr",
}
KINDS = {"piso": "room", "pared": "wall", "room": "room", "wall": "wall"}
TZ = ZoneInfo("America/Mexico_City")
PER_KIND = 25                # Habbo acepta hasta 25 de piso y 25 de pared por consulta
BATCH_FALLBACK = 20          # si Habbo rechaza el lote (400), se vuelve a 20 en total, como antes
PAUSE = 1.0                  # segundos entre peticiones, para no saturar la API
SCAN_DAYS = 7                # el catálogo completo se revisa en esta cantidad de días
CATALOG_MAX_AGE_DAYS = 1     # a diario, para detectar lanzamientos pronto
LAUNCH_DAYS = 30             # días que un furni nuevo aparece en el radar de lanzamientos
KEEP_DAYS = 730              # historial que se conserva por furni (2 años, lo que da habboapi.site)
MAX_PAUSE = 12.0             # pausa máxima entre consultas cuando Habbo pide ir lento
MAX_RETRIES = 6
FRESH_HOURS = 10             # un furni actualizado hace menos de esto se salta (hay dos corridas al día)
TIME_BUDGET_MIN = 75         # tope de seguridad: al pasarlo se guarda lo avanzado y la próxima corrida sigue
USER_AGENT = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
              "Chrome/130.0 Safari/537.36 Mercadillo/2.0")


# ---------------------------------------------------------------------------
# utilidades
# ---------------------------------------------------------------------------

def request(url: str, payload: dict | None = None, headers: dict | None = None, timeout: int = 30):
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(url, data=data, method="POST" if data else "GET")
    req.add_header("User-Agent", USER_AGENT)
    req.add_header("Accept", "application/json")
    if data:
        req.add_header("Content-Type", "application/json")
    for k, v in (headers or {}).items():
        req.add_header(k, v)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        body = resp.read().decode("utf-8")
        return json.loads(body) if body else None


def load_json(path: Path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return default


def save_json(path: Path, value) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")


def normalize_hotel(value) -> str:
    return str(value).strip()


# noinspection PyTypeChecker
def configured_hotels(config: dict, requested: str = "") -> list[str]:
    hotels: list[str] = []
    if requested and requested in HOTELS:
        return [requested]
    raw = config.get("hoteles")
    if isinstance(raw, dict):
        for k in raw.keys():
            # noinspection PyTypeChecker
            hotels.append(normalize_hotel(k))
    elif isinstance(raw, list):
        for h in raw:
            # noinspection PyTypeChecker
            hotels.append(normalize_hotel(h))
    hotels = [h for h in dict.fromkeys(hotels) if h]
    return hotels or ["habbo.es"]


def live_url(config: dict, hotel: str) -> str | None:
    raw = config.get("en_vivo_url")
    if isinstance(raw, dict):
        value = raw.get(hotel)
    else:
        value = raw
    value = str(value or "").strip()
    return value or None


def to_int(value) -> int | None:
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def retry_after(e: urllib.error.HTTPError) -> int | None:
    """Segundos que Habbo pide esperar, si los indica."""
    value = e.headers.get("Retry-After") if e.headers is not None else None
    try:
        return max(1, min(600, int(value)))
    except (TypeError, ValueError):
        return None


def take_batch(keys: list[str], start: int, max_total: int) -> list[str]:
    """Toma claves en orden desde start: hasta PER_KIND de cada tipo y max_total en total."""
    count = {"room": 0, "wall": 0}
    end = start
    while end < len(keys) and end - start < max_total:
        kind = keys[end].split(":", 1)[0]
        if count.get(kind, 0) >= PER_KIND:
            break
        count[kind] = count.get(kind, 0) + 1
        end += 1
    return keys[start:end]


def file_name(classname: str) -> str:
    """rare_fan*4 -> rare_fan~4 (el asterisco no es buena idea en rutas ni URLs)."""
    return re.sub(r"[^A-Za-z0-9_.\-~]", "-", classname.replace("*", "~"))


# ---------------------------------------------------------------------------
# catálogo
# ---------------------------------------------------------------------------

def refresh_catalog(site: Path, hotel: str) -> list[list[str]]:
    """Devuelve [nombre, classname, room|wall] de todo el hotel. Se descarga una vez por semana."""
    path = site / "catalogo.json"
    current = load_json(path, {})
    if (current.get("hotel") == hotel and current.get("updated") and current.get("furnis") and
            current.get("revisions") and
            date.today() - date.fromisoformat(current["updated"]) < timedelta(days=CATALOG_MAX_AGE_DAYS)):
        return current["furnis"]
    try:
        raw = request(f"{HOTELS[hotel]}/gamedata/furnidata_json/1", timeout=90)
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as e:
        print(f"No se pudo descargar el catálogo de furnis: {e}")
        return current.get("furnis", []) if current.get("hotel") == hotel else []
    furnis, seen, revisions = [], set(), {}
    for key, kind in (("roomitemtypes", "room"), ("wallitemtypes", "wall")):
        for f in (raw.get(key) or {}).get("furnitype", []):
            cls = f.get("classname")
            if cls and (kind, cls) not in seen:
                seen.add((kind, cls))
                furnis.append([(f.get("name") or "").strip() or cls, cls, kind])
                rev = to_int(f.get("revision"))
                if rev:
                    revisions[f"{kind}:{cls}"] = rev
    furnis.sort(key=lambda x: (x[2], x[1]))
    previous = {f"{k}:{c}" for _, c, k in current.get("furnis", [])} if current.get("hotel") == hotel else set()
    new_keys = [f"{k}:{c}" for _, c, k in furnis if f"{k}:{c}" not in previous] if previous else []
    if len(new_keys) > 500:  # demasiados de golpe: casi seguro es un cambio del catálogo, no lanzamientos
        new_keys = []
    launches = load_json(site / "lanzamientos.json", {})
    today = date.today().isoformat()
    for key in new_keys:
        launches.setdefault(key, today)
    cutoff = (date.today() - timedelta(days=LAUNCH_DAYS * 2)).isoformat()
    save_json(site / "lanzamientos.json", {k: d for k, d in launches.items() if d >= cutoff and not is_nft(k)})
    save_json(path, {"hotel": hotel, "updated": today, "furnis": furnis, "revisions": revisions})
    print(f"Catálogo actualizado: {len(furnis):,} furnis" + (f", {len(new_keys)} nuevos." if new_keys else "."))
    return furnis


# ---------------------------------------------------------------------------
# historial por furni
# ---------------------------------------------------------------------------

def merge_history(site: Path, kind: str, cls: str, stats: dict, today: date) -> dict:
    """Mezcla lo que devolvió la API con lo guardado. Formato por día: [promedio, vendidos, ofertas, más_baja]."""
    path = site / "h" / kind / f"{file_name(cls)}.json"
    days: dict[str, list] = load_json(path, {}).get("d", {})
    stats_day = date.fromisoformat(stats["statsDate"])
    for h in stats.get("history") or []:
        day = (stats_day + timedelta(days=int(h["dayOffset"]))).isoformat()
        old = days.get(day, [None, 0, None, None])
        days[day] = [to_int(h.get("averagePrice")), to_int(h.get("totalSoldItems")) or 0,
                     to_int(h.get("totalOpenOffers")), old[3]]
    current = to_int(stats.get("currentPrice"))
    if current:
        old = days.get(today.isoformat(), [None, 0, None, None])
        old[3] = min(old[3] or current, current)
        days[today.isoformat()] = old
    cutoff = (today - timedelta(days=KEEP_DAYS)).isoformat()
    days = {d: v for d, v in sorted(days.items()) if d >= cutoff}
    save_json(path, {"d": days})
    return days


def weighted_percentile(pairs: list[tuple[int, int]], q: float) -> int | None:
    """Percentil de precios diarios, pesado por cuántas piezas se vendieron ese día."""
    pairs = sorted(p for p in pairs if p[0] and p[1])
    total = sum(w for _, w in pairs)
    if not total:
        return None
    acc = 0
    for price, weight in pairs:
        acc += weight
        if acc >= q * total:
            return price
    return pairs[-1][0]


MIN_SALE_DAYS_YEAR = 3   # días con ventas en el año para calcular un precio justo de 1 año


def is_nft(key: str) -> bool:
    """Furnis NFT (classname con "nft", p. ej. nft_diamond_painting4): no se compran con créditos y no se rastrean."""
    return "nft" in key.split(":", 1)[-1].lower()


def keep_without_sales(days: dict[str, list], today: date) -> bool:
    """Un furni sin ventas en 30 días y sin ofertas se guarda si alguna vez se vendió (raros como el Huevo
    Habberge Dragón): la página lo muestra atenuado con su última venta en vez de esconderlo."""
    return bool(long_summary(days, today)["last_sale"])


def long_summary(days: dict[str, list], today: date) -> dict:
    """Para furnis que casi no se venden (raros): última venta y precio justo con el último año.
    Con solo 30 días, un raro que se vendió hace 6 semanas quedaba sin ningún dato en la página."""
    sales = sorted((d, v) for d, v in days.items() if v[0])
    if not sales:
        return {"last_sale": None, "fair_year": None}
    since = (today - timedelta(days=364)).isoformat()
    pairs = [(v[0], v[1] or 1) for d, v in sales if d >= since]
    # con ventas en menos de 3 días del año no hay "precio normal": una sola venta rara no lo es
    fair = weighted_percentile(pairs, 0.5) if len(pairs) >= MIN_SALE_DAYS_YEAR else None
    return {"last_sale": [sales[-1][0], sales[-1][1][0]], "fair_year": fair}


def apply_summary(entry: dict, days: dict[str, list], today: date) -> None:
    """Escribe en la entrada del índice lo que sale del historial: ventas del mes, minigráfica, precio justo
    y su rango, días de inventario, última venta y, si no hubo ventas en 30 días, el justo del último año."""
    sm = summarize(days, today)
    ls = long_summary(days, today)
    # días que cubre el "último mes": un furni que salió hace 3 días no se vendió 30 días (el Cachorro Oso Polar
    # vendió 706 en 3 días y la página decía ~24 al día)
    span = min(30, (today - date.fromisoformat(min(days))).days + 1) if days else 30
    per_day = sm["sold"] / max(1, span)
    offers = entry.get("o")
    entry.update({"s": sm["sold"], "sp": sm["spark"], "m": sm["fair"], "l": sm["low"], "h": sm["high"],
                  "dr": round(offers / per_day, 1) if offers and per_day else None})   # sin ofertas no hay dato
    entry.pop("sd", None)
    if span < 30:
        entry["sd"] = span
    entry.pop("mw", None)
    entry.pop("us", None)
    if ls["last_sale"]:
        entry["us"] = ls["last_sale"]                     # última venta: [fecha, precio promedio de ese día]
    if entry["m"] is None and ls["fair_year"]:
        entry["m"], entry["mw"] = ls["fair_year"], 365    # sin ventas en 30 días: precio justo del último año
    # Justo dudoso: si la oferta más barata de la última semana estuvo una y otra vez muy abajo de él, las
    # ventas caras no fueron el precio de mercado (nadie paga 255 por algo a la venta en 2; suelen ser
    # traspasos entre cuentas o errores). Se marca en vez de cambiar el número, y la página no lo usa para
    # gangas ni para "Más baratos".
    entry.pop("mq", None)
    week = (today - timedelta(days=6)).isoformat()
    lows = sorted(v[3] for d, v in days.items() if d >= week and len(v) > 3 and v[3])
    if entry["m"] and len(lows) >= 3 and lows[len(lows) // 2] * 2 < entry["m"]:
        entry["mq"] = 1


def refresh_summaries(site: Path, items: dict, skip: set, today: date) -> int:
    """Los furnis que no se consultaron en esta corrida también se recalculan con su historial: si no, su
    "último mes" se quedaba congelado en el día de su última consulta."""
    n = 0
    for key, entry in items.items():
        if key in skip:
            continue
        kind, cls = key.split(":", 1)
        days = load_json(site / "h" / kind / f"{file_name(cls)}.json", {}).get("d")
        if days:
            apply_summary(entry, days, today)
            n += 1
    return n


def gangas_defaults(config: dict) -> dict:
    v = config.get("vigia") or {}
    return {"descuento_pct": v.get("descuento_minimo_pct", 15), "ganancia": v.get("ganancia_minima", 20),
            "dias": v.get("dias_max_venta", 1), "ventas_dia": v.get("ventas_min_dia", 2)}


def summarize(days: dict[str, list], today: date) -> dict:
    """Resumen de los últimos 30 días hasta hoy: volumen, minigráfica, precio justo y rango normal.
    Antes contaba los 30 días anteriores a la ÚLTIMA VENTA: un furni que no se vendía desde hacía meses
    tomaba como "precio justo del mes" una venta vieja y rara (una Esquina Anna Verde de 3 créditos salía
    con un justo de 780 por una sola venta)."""
    since = (today - timedelta(days=29)).isoformat()
    recent = [v for d, v in sorted(days.items()) if since <= d <= today.isoformat()]
    if not any(v[0] for v in recent):
        return {"sold": 0, "spark": [], "avg": None, "fair": None, "low": None, "high": None}
    sold = sum(v[1] or 0 for v in recent)
    spark = [v[0] for v in recent if v[0]]
    pairs = [(v[0], v[1]) for v in recent]
    fair, low, high = (weighted_percentile(pairs, q) for q in (0.5, 0.25, 0.75))
    plain, latest = sorted(spark), sorted(spark[-10:])
    pick = lambda arr: (arr[len(arr) // 2], arr[len(arr) // 4], arr[(3 * len(arr)) // 4])  # noqa: E731
    if fair and len(latest) >= 5 and (fair > latest[len(latest) // 2] * 2 or fair < latest[len(latest) // 2] / 2):
        # el precio cambió de nivel hace poco (por ejemplo, se desplomó al volver al catálogo):
        # el precio justo y su rango siguen a la última semana y media en lugar de a todo el mes
        fair, low, high = pick(latest)
    elif fair and len(plain) >= 5 and (fair > plain[len(plain) // 2] * 3 or fair < plain[len(plain) // 2] / 3):
        # un solo día con muchas ventas a un precio raro dominaba el cálculo: se usan los días sin pesar
        fair, low, high = pick(plain)
    return {"sold": sold, "spark": spark, "avg": round(sum(spark) / len(spark)) if spark else None,
            "fair": fair, "low": low, "high": high}


# ---------------------------------------------------------------------------
# corrida
# ---------------------------------------------------------------------------

def run(site: Path, hotel: str, full_scan: bool, config: dict, hotels: list[str], hotel_idx: int) -> int:
    if hotel not in HOTELS:
        print(f"Hotel desconocido en avisos.json: {hotel}. Opciones: {', '.join(HOTELS)}")
        return 1
    site.mkdir(parents=True, exist_ok=True)
    (site / ".nojekyll").touch()

    state = load_json(site / "estado.json", {})
    index = load_json(site / "indice.json", {})
    if state.get("hotel") and state["hotel"] != hotel:
        print(f"Cambiaste de hotel a {hotel}: empieza un historial nuevo.")
        state, index = {}, {}
    items: dict[str, dict] = index.get("items", {})
    for key in [k for k in items if is_nft(k)]:
        items.pop(key)

    catalog = refresh_catalog(site, hotel)
    names = {f"{k}:{c}": n for n, c, k in catalog}
    revisions = load_json(site / "catalogo.json", {}).get("revisions", {})
    launch_cut = (date.today() - timedelta(days=LAUNCH_DAYS)).isoformat()
    launches = {k: d for k, d in load_json(site / "lanzamientos.json", {}).items() if d >= launch_cut and not is_nft(k)}

    targets: dict[str, int] = {}
    for a in config.get("avisos", []):
        kind = KINDS.get(str(a.get("tipo", "piso")).lower())
        cls, price = str(a.get("classname", "")).strip(), to_int(a.get("precio"))
        if kind and cls and price and not is_nft(f"{kind}:{cls}"):
            targets[f"{kind}:{cls}"] = price

    # qué consultar hoy: avisos + furnis activos + una rebanada del catálogo
    all_keys = [key for key in (f"{k}:{c}" for _, c, k in catalog) if not is_nft(key)]
    cursor = int(state.get("cursor", 0))
    full_mode = bool(full_scan or not items or state.get("partial"))
    if full_mode:
        cursor = cursor if state.get("partial") else 0  # si la anterior quedó a medias, sigue donde iba
        scan = all_keys[cursor:] + all_keys[:cursor]
        next_cursor = 0
    else:
        size = math.ceil(len(all_keys) / SCAN_DAYS) if all_keys else 0
        cursor = cursor % max(1, len(all_keys))
        scan = (all_keys[cursor:] + all_keys[:cursor])[:size]
        next_cursor = (cursor + size) % max(1, len(all_keys))
    today = datetime.now(TZ).date()
    # con dos corridas al día, un furni actualizado hace poco no se vuelve a pedir; los más viejos van primero
    now = datetime.now(timezone.utc)
    def updated_at(v: dict) -> datetime:
        # un furni sin hora de actualización viene de una versión anterior: se trata como el más atrasado
        u = v.get("u")
        if not u:
            return datetime.min.replace(tzinfo=timezone.utc)
        if len(u) == 10:  # solo fecha (versión anterior): cuenta como actualizado a media mañana de ese día
            return datetime.fromisoformat(u).replace(hour=10, tzinfo=TZ).astimezone(timezone.utc)
        return datetime.fromisoformat(u)

    fresh_today = {k for k, v in items.items() if now - updated_at(v) < timedelta(hours=FRESH_HOURS)}
    stale = sorted((k for k in items if k not in fresh_today),
                   key=lambda k: (updated_at(items[k]), -(items[k].get("s") or 0)))
    priority = list(dict.fromkeys(list(targets) + list(launches) + stale))
    seen = set(priority) | fresh_today
    scan_items = [(i, k) for i, k in enumerate(scan) if k not in seen]  # i = posición desde el cursor
    queue = priority + [k for _, k in scan_items]
    started = time.monotonic()
    last_note = started
    print(f"Consultando {len(queue):,} furnis ({len(priority):,} activos por actualizar, "
          f"{len(fresh_today):,} actualizados hace menos de {FRESH_HOURS} h, {len(queue) - len(priority):,} nuevos del catálogo, "
          f"{len(targets)} con aviso). Tiempo estimado: {math.ceil(len(queue) / PER_KIND * (float(state.get('pause', PAUSE)) + 0.6) / 60)} min"
          f" (máximo {TIME_BUDGET_MIN} por corrida).")

    base = HOTELS[hotel]
    done, found_total, stopped = 0, 0, False
    touched: set[str] = set()   # furnis consultados en esta corrida (los demás se recalculan al final)
    pause, calm, rate_limited = float(state.get("pause", PAUSE)), 0, 0

    def checkpoint(scanned_pos: int):
        for key in list(targets) + list(launches):  # avisos y lanzamientos sin ventas también aparecen
            if key in launches and key in items:
                items[key]["f"] = launches[key]
            items.setdefault(key, {"n": names.get(key, key.split(":", 1)[1]), "c": key.split(":", 1)[1],
                                   "t": key.split(":", 1)[0], "p": None, "a": None, "s": 0, "o": None, "sp": [],
                                   **({"f": launches[key]} if key in launches else {})})

        processed = max(0, done - len(priority))
        items_updated = datetime.now(timezone.utc).isoformat(timespec="seconds")
        # posiciones del catálogo ya cubiertas
        curr_scanned = scan_items[processed - 1][0] + 1 if processed else 0
        if stopped and all_keys:
            res = (cursor + curr_scanned) % len(all_keys)
        else:
            res = next_cursor
        
        swp = (int(state.get("swept", 0)) if state.get("partial") else 0) + curr_scanned
        part = bool(stopped and full_mode and swp < len(all_keys))
        
        for key, it in items.items():  # revisión del catálogo: sirve para armar la URL del icono
            if revisions.get(key):
                it["r"] = revisions[key]
        print(f"Guardando índice: {len(items):,} furnis, hotel {hotel}, actualizado: {items_updated}")
        save_json(site / "indice.json", {
            "hotel": hotel, 
            "hotels": {h: {"name": h.upper(), "url": "/" if j == 0 else f"/{h}/"} for j, h in enumerate(hotels)},
            "fee_pct": config.get("comision_pct", 1),
            "updated": items_updated,
            "targets": targets, "catalog_size": len(catalog), "items": items,
            # valores de inicio de la pestaña Gangas; cada visitante los puede cambiar en su navegador
            "gangas": gangas_defaults(config),
            "live": live_url(config, hotel),
        })
        
        st_copy = state.copy()
        st_copy["pause"] = round(pause, 2)
        st_copy.update({"hotel": hotel, "cursor": res, "partial": part, "swept": swp if part else 0,
                        "last_run": datetime.now(timezone.utc).isoformat(timespec="seconds")})
        save_json(site / "estado.json", st_copy)

    max_total, start = 2 * PER_KIND, 0
    while start < len(queue):
        if time.monotonic() - started > TIME_BUDGET_MIN * 60:
            print(f"Se alcanzó el límite de {TIME_BUDGET_MIN:g} min; se guarda lo avanzado y la próxima corrida sigue.")
            stopped = True
            break
        if time.monotonic() - last_note > 120:  # señal de vida cada 2 minutos
            last_note = time.monotonic()
            print(f"  sigo trabajando: {done:,} de {len(queue):,} ({(last_note - started) / 60:.0f} min, "
                  f"pausa {pause:.1f} s)")
        chunk = take_batch(queue, start, max_total)
        t0 = time.monotonic()
        payload = {"roomItems": [{"item": k[5:]} for k in chunk if k.startswith("room:")],
                   "wallItems": [{"item": k[5:]} for k in chunk if k.startswith("wall:")]}
        result, smaller = None, False
        for attempt in range(MAX_RETRIES):
            try:
                result = request(f"{base}/api/public/marketplace/stats/batch", payload)
                break
            except urllib.error.HTTPError as e:
                if e.code == 403 and done == 0:
                    print(f"{hotel} respondió 403: su protección contra bots está bloqueando a GitHub.")
                    return 1
                if e.code == 400 and max_total > BATCH_FALLBACK:
                    max_total, smaller = BATCH_FALLBACK, True
                    print(f"{hotel} rechazó un lote de {len(chunk)} (400); vuelvo a lotes de {BATCH_FALLBACK}.")
                    break
                if e.code in (429, 500, 502, 503, 504) and attempt < MAX_RETRIES - 1:
                    wait = retry_after(e) or min(300, 30 * 2 ** attempt)
                    if e.code == 429:
                        # Habbo pide ir más despacio: se aumenta la pausa y se queda así un rato
                        pause, calm = min(MAX_PAUSE, pause * 1.6 + 0.5), 0
                        rate_limited += 1
                    print(f"{hotel} pidió ir más lento (error {e.code}); espero {wait} s y dejo "
                          f"{pause:.1f} s entre consultas.")
                    time.sleep(wait)
                    continue
                print(f"Error {e.code} de {hotel}; se guarda lo avanzado y la próxima corrida sigue.")
            except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as e:
                if attempt < MAX_RETRIES - 1:
                    wait = 15 * (attempt + 1)
                    print(f"{hotel} no respondió a tiempo ({type(e).__name__}); reintento {attempt + 1} "
                          f"en {wait} s.")
                    time.sleep(wait)
                    continue
                print(f"Fallo de conexión ({e}); se guarda lo avanzado y la próxima corrida sigue.")
            break
        if smaller:
            continue  # el mismo tramo otra vez, en un lote más chico
        if result is None:
            stopped = True
            break

        took = time.monotonic() - t0
        if took > 20:
            print(f"  {hotel} tardó {took:.0f} s en responder una consulta.")
        found = {f"room:{d.get('item')}": d for d in result.get("roomItemData") or []}
        found.update({f"wall:{d.get('item')}": d for d in result.get("wallItemData") or []})
        for key in chunk:
            if is_nft(key):   # un aviso de avisos.json también podría ser NFT
                items.pop(key, None)
                continue
            stats = found.get(key)
            if not stats or not stats.get("statsDate"):
                continue
            has_trades = any(to_int(h.get("totalSoldItems")) for h in stats.get("history") or [])
            current = to_int(stats.get("currentPrice"))
            kind, cls = key.split(":", 1)
            # un raro puede no tener ventas en los 30 días que da Habbo pero sí en el historial guardado
            known = key in items or (site / "h" / kind / f"{file_name(cls)}.json").exists()
            if not (has_trades or current or key in targets or known or key in launches):
                continue  # nunca se ha vendido: no vale la pena guardarlo
            days = merge_history(site, kind, cls, stats, today)
            sm = summarize(days, today)
            if (sm["sold"] == 0 and not current and key not in targets and key not in launches
                    and not keep_without_sales(days, today)):
                items.pop(key, None)
                continue
            found_total += 1
            offers = to_int(stats.get("currentOpenOffers"))
            entry = {"n": names.get(key, cls), "c": cls, "t": kind, "p": current,
                     "a": to_int(stats.get("averagePrice")) or sm["avg"], "o": offers,
                     "u": datetime.now(timezone.utc).isoformat(timespec="seconds")}
            apply_summary(entry, days, today)
            if key in launches:
                entry["f"] = launches[key]
            items[key] = entry
            touched.add(key)
        done += len(chunk)
        calm += 1
        if calm >= 60 and pause > PAUSE:  # un buen rato sin quejas: se acelera un poco
            pause, calm = max(PAUSE, pause * 0.85), 0
        start += len(chunk)
        if start < len(queue):
            time.sleep(pause)
        if done // 1000 > (done - len(chunk)) // 1000:
            mins = (time.monotonic() - started) / 60
            print(f"  {done:,} de {len(queue):,}  ({mins:.0f} min, {found_total:,} con ventas)")
            checkpoint(done)

    refreshed = refresh_summaries(site, items, touched, today)
    print(f"Resumen recalculado con su historial para {refreshed:,} furnis que no se consultaron hoy.")
    checkpoint(done)
    print(f"Listo: {done:,} consultados, {found_total:,} con datos, {len(items):,} furnis en la página. "
          f"Habbo pidió ir lento {rate_limited} veces; pausa final {pause:.1f} s.")

    hits = [dict(v, key=k, target=targets[k]) for k, v in items.items()
            if k in targets and v.get("p") and v["p"] <= targets[k]]
    open_alert_issues(hits)
    return 0


def open_alert_issues(hits: list[dict]) -> None:
    token, repo = os.environ.get("GITHUB_TOKEN"), os.environ.get("GITHUB_REPOSITORY")
    if not hits or not token or not repo:
        return
    headers = {"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json"}
    api = f"https://api.github.com/repos/{repo}/issues"
    try:
        open_titles = {i["title"] for i in request(f"{api}?state=open&per_page=100", headers=headers)}
    except urllib.error.URLError as e:
        print(f"No se pudieron revisar los avisos abiertos: {e}")
        return
    for h in hits:
        title = f"[Aviso] {h['n']} llegó a tu precio"
        if title in open_titles:
            continue
        body = (f"La oferta más baja de **{h['n']}** (`{h['c']}`) es de **{h['p']:,}** créditos y tu aviso "
                f"está en {h['target']:,}.\n\nCierra este issue cuando lo revises; se abrirá otro si vuelve a "
                "bajar de tu precio.")
        try:
            request(api, {"title": title, "body": body}, headers=headers)
            print(f"Aviso creado: {title}")
        except urllib.error.URLError as err:
            print(f"No se pudo crear el aviso de {h['n']}: {err}")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--sitio", default="sitio", help="carpeta donde se guardan los datos y la página")
    parser.add_argument("--hotel", help="procesar solo este hotel")
    parser.add_argument("--completo", action="store_true", help="revisar todo el catálogo en esta corrida")
    args = parser.parse_args()
    config = load_json(AVISOS, {})
    hotels = configured_hotels(config, args.hotel or "")
    if args.hotel and args.hotel not in HOTELS:
        print(f"Hotel desconocido: {args.hotel}. Opciones: {', '.join(HOTELS)}")
        return 1
    exit_code = 0
    for i, hotel in enumerate(hotels):
        site = Path(args.sitio) if i == 0 else Path(args.sitio) / hotel
        exit_code = max(exit_code, run(site, hotel, args.completo, config, hotels, i))
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
