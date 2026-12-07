"""Prueba sin red de la detección de salidas de tienda: python -m unittest test_salidas"""

import unittest
from datetime import date, timedelta

import salidas


def history(start: date, rows: list) -> dict:
    """rows: [promedio, vendidos] por día desde start."""
    return {(start + timedelta(days=i)).isoformat(): [p, n, 100, p] for i, (p, n) in enumerate(rows)}


class DetectTest(unittest.TestCase):
    today = date(2026, 12, 7)

    def test_salida_confirmada(self):
        # 5 días en tienda a 57, salta a 88 y al día siguiente sigue en 80
        days = history(date(2026, 11, 1), [[56, 250], [57, 240], [57, 230], [57, 220], [57, 200], [88, 60], [80, 40]])
        info = salidas.detect(days, self.today)
        self.assertEqual(info["p0"], 57)
        self.assertEqual(info["exit"], date(2026, 11, 6))
        self.assertEqual(info["peak"], 88)

    def test_salto_de_un_dia_no_cuenta(self):
        # una venta rara a 90 y al día siguiente regresa a 57: sigue en la tienda
        days = history(date(2026, 11, 1), [[56, 250], [57, 240], [57, 230], [90, 220], [57, 200], [57, 210]])
        self.assertIsNone(salidas.detect(days, self.today)["exit"])

    def test_poco_volumen_no_cuenta(self):
        days = history(date(2026, 11, 1), [[56, 5], [57, 4], [57, 3], [90, 2], [95, 1]])
        self.assertIsNone(salidas.detect(days, self.today))

    def test_furni_viejo_no_es_lanzamiento(self):
        days = history(self.today - timedelta(days=729), [[56, 250], [57, 240], [57, 230], [90, 220], [95, 200]])
        self.assertIsNone(salidas.detect(days, self.today))

    def test_salto_el_ultimo_dia(self):
        days = history(date(2026, 12, 3), [[56, 250], [57, 240], [57, 230], [88, 100]])
        self.assertEqual(salidas.detect(days, self.today)["exit"], date(2026, 12, 6))

    def test_trayectoria_contra_el_lanzamiento(self):
        start = date(2026, 10, 1)
        rows = [[50, 100]] * 3 + [[80, 50]] * 2 + [[60, 10]] * 60
        days = history(start, rows)
        r = salidas.path_after(days, start + timedelta(days=3), 50, self.today)
        self.assertEqual(r[0], 1.6)                     # día 1: todavía 80
        self.assertEqual(r[salidas.HORIZONS.index(7)], 1.2)
        self.assertIsNone(r[-1])                         # 90 días todavía no llegan


if __name__ == "__main__":
    unittest.main()
