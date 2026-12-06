"""
Mercadillo en vivo: corre sin parar en una máquina virtual y mantiene los precios del
Mercadillo lo más frescos que Habbo permite.

  * Toma la lista de furnis activos de la página publicada (indice.json), sin acceso al repo.
  * Consulta primero los más vendidos (se refrescan cada par de minutos) y va rotando el resto.
  * Busca solo el ritmo más rápido que Habbo tolera: acelera mientras no haya quejas y frena
    en cuanto pide ir más despacio (error 429), sin volver a bajar de ese ritmo durante una hora.
  * Cada 10 segundos escribe vivo.json, que un servidor web (Caddy) entrega por HTTPS.
  * Guarda cada lectura en disco (un archivo .csv.gz por día) para entrenar más adelante un modelo de
    reventa el mismo día. Ocupa de ~4 a ~21 MB por día según el ritmo; borra los archivos más viejos que GUARDAR_DIAS.
  * Resume cada 10 minutos los más vendidos (precio más bajo del intervalo y ofertas abiertas al cierre) y
    escribe las últimas 48 horas de cada uno en intradia/<room|wall>/<clase>.json, para la gráfica del día.
    Al reiniciar, rehace ese resumen con las lecturas guardadas.


Solo usa la biblioteca estándar de Python. La configuración viene de /etc/mercadillo.env:
  SITE_URL   dirección de la página, por ejemplo https://usuario.github.io/mercadillo-habbo
  HOTEL      hotel a seguir; si se omite, toma el que publique la página
  SALIDA     archivo a escribir (por defecto /var/lib/mercadillo/vivo[-hotel].json)
  TOP        cuántos de los más vendidos se refrescan seguido (por defecto 500)
  PAUSA_MIN  segundos mínimos entre consultas a Habbo (por defecto 1)
  HISTORIAL  carpeta donde guardar cada lectura (por defecto /var/lib/mercadillo/historial[-hotel])
  GUARDAR_DIAS  cuántos días de lecturas conservar (por defecto 120)
  INTRADIA   carpeta del resumen cada 10 min (por defecto intradia[-hotel] junto a SALIDA)
"""

from __future__ import annotations

import gzip
import http.client
import json
import os
import re
import signal
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

HOTELS = {
    "habbo.es": "https://www.habbo.es", "habbo.com": "https://www.habbo.com",
    "habbo.com.br": "https://www.habbo.com.br", "habbo.de": "https://www.habbo.de",
    "habbo.fr": "https://www.habbo.fr", "habbo.it": "https://www.habbo.it",
    "habbo.nl": "https://www.habbo.nl", "habbo.fi": "https://www.habbo.fi",
    "habbo.com.tr": "https://www.habbo.com.tr",
}
SITE_URL = os.environ.get("SITE_URL", "").rstrip("/")
HOTEL_ENV = os.environ.get("HOTEL", "").strip()
OUT = Path(os.environ.get("SALIDA", f"/var/lib/mercadillo/vivo-{HOTEL_ENV}.json" if HOTEL_ENV else "/var/lib/mercadillo/vivo.json"))
TOP = int(os.environ.get("TOP", "500"))
PER_KIND = 25              # Habbo acepta hasta 25 de piso y 25 de pared por consulta
BATCH_FALLBACK = 20        # si Habbo rechaza el lote (400), se vuelve a 20 en total, como antes
BASE_PAUSE = 3.0           # ritmo inicial
MIN_PAUSE = max(0.5, float(os.environ.get("PAUSA_MIN", "1.0")))   # nunca más rápido que esto
MAX_PAUSE = 20.0
CALM_TO_SPEED_UP = 30      # consultas seguidas sin 429 antes de acelerar un poco
FLOOR_HOURS = 1.0          # cuánto se respeta el ritmo que provocó el último 429
INDEX_EVERY = 30 * 60      # recargar la lista de furnis cada media hora
WRITE_EVERY = 10           # escribir vivo.json cada 10 segundos
KEEP_SECONDS = 3 * 3600    # en vivo.json solo van precios de las últimas 3 horas
HIST_DIR = Path(os.environ.get("HISTORIAL", f"/var/lib/mercadillo/historial-{HOTEL_ENV}" if HOTEL_ENV else "/var/lib/mercadillo/historial"))
KEEP_DAYS = int(os.environ.get("GUARDAR_DIAS", "120"))
INTRA_DIR = Path(os.environ.get("INTRADIA", OUT.parent / (f"intradia-{HOTEL_ENV}" if HOTEL_ENV else "intradia")))
STEP = 600                 # un punto de la gráfica del día cada 10 minutos
INTRA_SECONDS = 48 * 3600  # cuánto cubre la gráfica del día
SIGNAL_SECONDS = 6 * 3600  # contra cuándo se comparan las ofertas abiertas para la señal de venta
USER_AGENT = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
              "Chrome/130.0 Safari/537.36 Mercadillo-en-vivo/1.0")

running = True


def stop(*_):
    global running
    running = False


signal.signal(signal.SIGTERM, stop)
signal.signal(signal.SIGINT, stop)


def log(msg: str) -> None:
    print(f"{datetime.now(timezone.utc):%Y-%m-%d %H:%M:%S}  {msg}", flush=True)


def http_json(url: str, payload: dict | None = None, timeout: int = 30):
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(url, data=data, method="POST" if data else "GET")
    req.add_header("User-Agent", USER_AGENT)
    req.add_header("Accept", "application/json")
    if data:
        req.add_header("Content-Type", "application/json")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def file_name(classname: str) -> str:
    """El mismo nombre de archivo que usan recolector.py e index.html."""
    return re.sub(r"[^A-Za-z0-9_.\-~]", "-", classname.replace("*", "~"))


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


def atomic_write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(text, encoding="utf-8")
    tmp.replace(path)  # reemplazo atómico: nunca se sirve un archivo a medias


def retry_after(e: urllib.error.HTTPError) -> int | None:
    try:
        return max(1, min(600, int(e.headers.get("Retry-After"))))
    except (TypeError, ValueError, AttributeError):
        return None


class Live:
    def __init__(self):
        self.hotel = HOTEL_ENV or "habbo.es"
        self.top: list[str] = []
        self.rest: list[str] = []
        self.i_top = self.i_rest = 0
        self.slot = 0
        self.prices: dict[str, list] = {}   # clave -> [oferta más baja, ofertas abiertas, hora unix]
        self.pause = BASE_PAUSE
        self.calm = 0
        self.floor = MIN_PAUSE        # ritmo más rápido permitido ahora (sube tras un 429)
        self.floor_until = 0.0
        self.index_at = 0.0
        self.written_at = 0.0
        self.top_started = time.time()
        self.top_cycle = None
        self.limited = 0
        self.max_total = 2 * PER_KIND
        # gráfica del día: solo para los más vendidos
        self.top_set: set[str] = set()
        self.bars: dict[str, dict[int, list]] = {}   # clave -> {inicio del intervalo: [precio mínimo, ofertas al cierre]}
        self.cur: dict[str, list] = {}               # el intervalo que está corriendo
        self.bucket: int | None = None
        self.offers_6h: dict[str, int] = {}          # ofertas abiertas de hace ~6 h, para la señal de venta
        self.rebuilt = False
        self.cleaned_at = 0.0
        self.load_previous()

    def load_previous(self) -> None:
        """Al reiniciar, conserva lo que ya estaba en vivo.json."""
        try:
            old = json.loads(OUT.read_text(encoding="utf-8"))
            base = old.get("t", 0)
            for k, (p, o, age) in old.get("items", {}).items():
                self.prices[k] = [p, o, base - age]
            log(f"Recuperé {len(self.prices):,} precios del archivo anterior.")
        except (FileNotFoundError, json.JSONDecodeError, ValueError, TypeError):
            pass

    def load_index(self) -> None:
        try:
            index = http_json(f"{SITE_URL}/indice.json?t={int(time.time())}", timeout=60)
        # OSError y HTTPException: cortes de conexión a media respuesta, que urllib no envuelve en URLError
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, OSError, http.client.HTTPException) as e:
            log(f"No se pudo leer la lista de furnis ({e}); sigo con la anterior.")
            self.index_at = time.time() - INDEX_EVERY + 300  # reintentar en 5 minutos
            return
        self.hotel = index.get("hotel", self.hotel)
        items = index.get("items", {})
        ranked = sorted((k for k, v in items.items() if v.get("s")), key=lambda k: -(items[k].get("s") or 0))
        self.top, self.rest = ranked[:TOP], ranked[TOP:]
        self.top_set = set(self.top)
        self.i_top %= max(1, len(self.top))
        self.i_rest %= max(1, len(self.rest))
        self.index_at = time.time()
        log(f"Lista cargada: {len(self.top):,} más vendidos y {len(self.rest):,} más en rotación ({self.hotel}).")
        if not self.rebuilt and self.top:
            self.rebuilt = True
            self.rebuild_intraday()

    def next_batch(self) -> list[str]:
        """Dos consultas de los más vendidos por cada una del resto."""
        self.slot += 1
        use_rest = self.rest and (self.slot % 3 == 0 or not self.top)
        if use_rest:
            chunk = take_batch(self.rest, self.i_rest, self.max_total)
            self.i_rest = (self.i_rest + len(chunk)) % len(self.rest)
            return chunk
        chunk = take_batch(self.top, self.i_top, self.max_total)
        self.i_top += len(chunk)
        if self.i_top >= len(self.top):
            self.i_top = 0
            now = time.time()
            self.top_cycle = round(now - self.top_started)
            self.top_started = now
        return chunk

    def query(self, keys: list[str]) -> None:
        payload = {"roomItems": [{"item": k[5:]} for k in keys if k.startswith("room:")],
                   "wallItems": [{"item": k[5:]} for k in keys if k.startswith("wall:")]}
        try:
            data = http_json(f"{HOTELS[self.hotel]}/api/public/marketplace/stats/batch", payload)
        except urllib.error.HTTPError as e:
            if e.code == 429:
                wait = retry_after(e) or 30
                # este ritmo fue demasiado: no volver a él durante un rato
                self.floor = min(MAX_PAUSE, max(self.floor, self.pause * 1.25))
                self.floor_until = time.time() + FLOOR_HOURS * 3600
                self.pause, self.calm = min(MAX_PAUSE, self.pause * 1.6 + 0.5), 0
                self.limited += 1
                log(f"Habbo pidió ir más lento; espero {wait} s y dejo {self.pause:.1f} s entre consultas.")
                self.sleep(wait)
            elif e.code == 400 and self.max_total > BATCH_FALLBACK:
                self.max_total = BATCH_FALLBACK
                log(f"Habbo rechazó un lote de {len(keys)} (400); vuelvo a lotes de {BATCH_FALLBACK}.")
            else:
                log(f"Habbo respondió {e.code}; espero 60 s.")
                self.sleep(60)
            return
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, OSError, http.client.HTTPException) as e:
            log(f"Sin respuesta de Habbo ({type(e).__name__}); espero 30 s.")
            self.sleep(30)
            return
        now = int(time.time())
        rows = []
        for kind, field in (("room", "roomItemData"), ("wall", "wallItemData")):
            for d in data.get(field) or []:
                try:
                    price = int(d.get("currentPrice") or 0) or None
                    offers = int(d["currentOpenOffers"]) if d.get("currentOpenOffers") is not None else None
                except (TypeError, ValueError):
                    continue
                key = f"{kind}:{d.get('item')}"
                self.prices[key] = [price, offers, now]
                if key in self.top_set:
                    self.track(key, price, offers, now)
                rows.append(f"{now},{key},{price or ''},{'' if offers is None else offers}\n")
        self.save_rows(rows)
        self.calm += 1
        if self.floor > MIN_PAUSE and time.time() > self.floor_until:
            self.floor = MIN_PAUSE                       # pasó la hora: se vuelve a probar más rápido
        if self.calm >= CALM_TO_SPEED_UP and self.pause > self.floor:  # sin quejas: se acelera un poco
            self.pause, self.calm = max(self.floor, self.pause * 0.9), 0

    # ---- gráfica del día: un punto cada 10 minutos de los más vendidos ----
    def track(self, key: str, price: int | None, offers: int | None, t: int) -> None:
        bucket = t - t % STEP
        if self.bucket is None:
            self.bucket = bucket
        elif bucket != self.bucket:
            self.close_bucket()
            self.bucket = bucket
        self.merge(self.cur, key, price, offers)

    @staticmethod
    def merge(into: dict, key: str, price: int | None, offers: int | None) -> None:
        """Precio más bajo del intervalo y las ofertas de la última lectura (las del cierre)."""
        old = into.get(key)
        if old is None:
            into[key] = [price, offers]
            return
        if price is not None and (old[0] is None or price < old[0]):
            old[0] = price
        if offers is not None:
            old[1] = offers

    def close_bucket(self) -> None:
        for k, v in self.cur.items():
            if k in self.top_set:
                self.bars.setdefault(k, {})[self.bucket] = v
        touched = [k for k in self.cur if k in self.bars]
        self.cur = {}
        self.trim_intraday()
        self.write_intraday(touched)

    def trim_intraday(self) -> None:
        """Solo las últimas 48 h y solo los que siguen entre los más vendidos; recalcula las ofertas de hace 6 h."""
        cutoff = (self.bucket or 0) - INTRA_SECONDS
        for k in list(self.bars):
            bars = self.bars[k]
            for b in [b for b in bars if b <= cutoff]:
                del bars[b]
            if not bars or k not in self.top_set:
                del self.bars[k]
        target = (self.bucket or 0) - SIGNAL_SECONDS
        self.offers_6h = {}
        for k, bars in self.bars.items():
            # el intervalo más cercano a hace 6 h, con hasta media hora de margen
            for d in (0, -STEP, STEP, -2 * STEP, 2 * STEP, -3 * STEP, 3 * STEP):
                v = bars.get(target + d)
                if v and v[1] is not None:
                    self.offers_6h[k] = v[1]
                    break

    def write_intraday(self, keys: list[str]) -> None:
        now = int(time.time())
        failed = 0
        for k in keys:
            bars = self.bars.get(k)
            if not bars:
                continue
            start, end = min(bars), max(bars)
            series = [bars.get(b) or [None, None] for b in range(start, end + STEP, STEP)]
            body = {"t": now, "step": STEP, "start": start,
                    "p": [v[0] for v in series], "o": [v[1] for v in series]}
            kind, cls = k.split(":", 1)
            try:
                atomic_write(INTRA_DIR / kind / f"{file_name(cls)}.json", json.dumps(body, separators=(",", ":")))
            except OSError as e:
                failed += 1
                if failed == 1:
                    log(f"No se pudo escribir la gráfica del día en {INTRA_DIR} ({e}).")
        if time.time() - self.cleaned_at > 3600:   # una vez por hora: fuera los que ya no se actualizan
            self.cleaned_at = time.time()
            cutoff = time.time() - INTRA_SECONDS
            for f in INTRA_DIR.glob("*/*.json"):
                try:
                    if f.stat().st_mtime < cutoff:
                        f.unlink(missing_ok=True)
                except OSError:
                    pass

    def rebuild_intraday(self) -> None:
        """Al arrancar, rehace las últimas 48 h de la gráfica del día con las lecturas guardadas."""
        now = int(time.time())
        cutoff = now - INTRA_SECONDS
        current = now - now % STEP
        acc: dict[int, dict[str, list]] = {}
        rows = 0
        for days_back in (2, 1, 0):  # 48 h tocan hasta tres días UTC
            day = datetime.fromtimestamp(now - days_back * 86400, timezone.utc).strftime("%Y-%m-%d")
            path = HIST_DIR / f"{day}.csv.gz"
            if not path.exists():
                continue
            try:
                with gzip.open(path, "rt", encoding="utf-8") as f:
                    for line in f:
                        parts = line.rstrip("\n").split(",")
                        if len(parts) != 4 or parts[1] not in self.top_set:
                            continue
                        try:
                            t = int(parts[0])
                        except ValueError:
                            continue  # encabezado
                        if t <= cutoff:
                            continue
                        price = int(parts[2]) if parts[2] else None
                        offers = int(parts[3]) if parts[3] else None
                        self.merge(acc.setdefault(t - t % STEP, {}), parts[1], price, offers)
                        rows += 1
            except (OSError, EOFError, ValueError) as e:  # el último bloque puede quedar a medias si se cortó la luz
                log(f"Lectura incompleta de {path.name} ({type(e).__name__}); uso lo que se pudo leer.")
        for bucket in sorted(acc):
            if bucket == current:
                self.cur = acc[bucket]
            else:
                for k, v in acc[bucket].items():
                    self.bars.setdefault(k, {})[bucket] = v
        self.bucket = current
        self.trim_intraday()
        self.write_intraday(list(self.bars))
        log(f"Gráfica del día rehecha con {rows:,} lecturas guardadas ({len(self.bars):,} furnis).")

    # ---- lecturas guardadas (para el modelo de reventa del mismo día) ----
    def save_rows(self, rows: list[str]) -> None:
        if not rows:
            return
        try:
            HIST_DIR.mkdir(parents=True, exist_ok=True)
            day = datetime.now(timezone.utc).strftime("%Y-%m-%d")
            path = HIST_DIR / f"{day}.csv.gz"
            new = not path.exists()
            # gzip en modo "a" agrega un bloque nuevo; cualquier lector de gzip lee todos los bloques seguidos
            with gzip.open(path, "at", encoding="utf-8") as f:
                if new:
                    f.write("t,clave,precio,ofertas\n")
                    self.prune_history()
                f.writelines(rows)
        except OSError as e:
            log(f"No se pudo guardar el historial ({e}).")

    def prune_history(self) -> None:
        cutoff = time.time() - KEEP_DAYS * 86400
        for f in HIST_DIR.glob("*.csv.gz"):
            if f.stat().st_mtime < cutoff:
                f.unlink(missing_ok=True)

    def write(self) -> None:
        now = int(time.time())
        fresh = {k: [p, o, now - t] for k, (p, o, t) in self.prices.items() if now - t <= KEEP_SECONDS}
        self.prices = {k: v for k, v in self.prices.items() if now - v[2] <= KEEP_SECONDS}
        body = {"updated": datetime.now(timezone.utc).isoformat(timespec="seconds"), "t": now,
                "hotel": self.hotel, "pause": round(self.pause, 1), "top": len(self.top), "top_cycle_s": self.top_cycle,
                "items": fresh, "offers_6h": self.offers_6h}
        if INTRA_DIR.parent == OUT.parent:   # la página arma la dirección de cada gráfica a partir de vivo.json
            body["intradia"] = f"{INTRA_DIR.name}/"
        self.written_at = time.time()
        try:
            atomic_write(OUT, json.dumps(body, separators=(",", ":")))
        except OSError as e:  # disco lleno o sin permisos: avisar y seguir, en vez de detener todo
            log(f"No se pudo escribir {OUT} ({e}).")

    def sleep(self, seconds: float) -> None:
        end = time.time() + seconds
        while running and time.time() < end:
            time.sleep(min(1.0, end - time.time()))

    def run(self) -> None:
        if not SITE_URL:
            log("Falta SITE_URL en /etc/mercadillo.env.")
            sys.exit(1)
        log(f"Iniciando con la página {SITE_URL}. Lecturas en {HIST_DIR}.")
        last_report = time.time()
        while running:
            started = time.time()
            try:
                if time.time() - self.index_at > INDEX_EVERY:
                    self.load_index()
                if not (self.top or self.rest):
                    self.sleep(60)
                    continue
                self.query(self.next_batch())
                if time.time() - self.written_at > WRITE_EVERY:
                    self.write()
                if time.time() - last_report > 600:
                    last_report = time.time()
                    log(f"En vivo: {len(self.prices):,} precios frescos, pausa {self.pause:.1f} s, "
                        f"vuelta de los más vendidos: {self.top_cycle or '?'} s, avisos de Habbo: {self.limited}.")
            except Exception as e:  # cualquier error inesperado: se registra y se sigue, nunca se detiene
                log(f"Error inesperado ({type(e).__name__}: {e}); sigo en 30 s.")
                self.sleep(30)
                continue
            self.sleep(max(0.0, self.pause - (time.time() - started)))
        self.write()
        log("Detenido.")


if __name__ == "__main__":
    Live().run()
