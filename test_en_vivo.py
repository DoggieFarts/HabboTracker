"""Prueba de la gráfica del día y los lotes de en_vivo.py, sin Habbo ni red: python -m unittest test_en_vivo"""
import gzip
import json
import os
import tempfile
import time
import unittest
from pathlib import Path

TMP = Path(tempfile.mkdtemp())
os.environ.update(SITE_URL="http://x", SALIDA=str(TMP / "vivo.json"), HISTORIAL=str(TMP / "hist"))
import en_vivo as ev  # noqa: E402  (lee la configuración al importarse)


class EnVivo(unittest.TestCase):
    def test_lotes(self):
        rooms = [f"room:r{i}" for i in range(30)]
        walls = [f"wall:w{i}" for i in range(30)]
        self.assertEqual(ev.take_batch(rooms, 0, 50), rooms[:25])           # tope de 25 por tipo
        mixed = [k for pair in zip(rooms, walls) for k in pair]
        self.assertEqual(len(ev.take_batch(mixed, 0, 50)), 50)               # 25 de piso + 25 de pared
        self.assertEqual(len(ev.take_batch(mixed, 0, 20)), 20)               # el respaldo tras un 400
        self.assertEqual(ev.take_batch(rooms, 28, 50), rooms[28:])

    def test_rehace_y_resume(self):
        now = int(time.time())
        ev.HIST_DIR.mkdir(parents=True, exist_ok=True)
        with gzip.open(ev.HIST_DIR / time.strftime("%Y-%m-%d.csv.gz", time.gmtime(now)), "wt") as f:
            f.write("t,clave,precio,ofertas\n")
            for ago, p, o in [(6 * 3600, 120, 50), (6 * 3600, 110, 40), (3600, 150, 30), (50 * 3600, 1, 1)]:
                f.write(f"{now - ago},room:a,{p},{o}\n")
        live = ev.Live()
        live.top_set = {"room:a"}
        live.rebuild_intraday()
        data = json.loads((ev.INTRA_DIR / "room" / "a.json").read_text())
        prices = [p for p in data["p"] if p is not None]
        self.assertEqual(data["step"], ev.STEP)
        self.assertNotIn(1, prices)                       # lo de hace más de 48 h no entra
        self.assertIn(150, prices)
        self.assertEqual(live.offers_6h.get("room:a"), 40)  # ofertas al cierre del intervalo de hace 6 h
        # una lectura en un intervalo nuevo cierra el anterior: mínimo del intervalo y ofertas del cierre
        b = live.bucket
        live.track("room:a", 90, 7, b + 1)
        live.track("room:a", 80, 6, b + 2)
        live.track("room:a", 100, 5, b + ev.STEP)
        self.assertEqual(live.bars["room:a"][b], [80, 6])
        self.assertEqual(live.cur["room:a"], [100, 5])


if __name__ == "__main__":
    unittest.main()
