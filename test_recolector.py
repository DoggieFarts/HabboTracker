import unittest
from datetime import date

from recolector import is_nft, keep_without_sales


class NftTest(unittest.TestCase):
    def test_detecta_nft_por_classname(self):
        self.assertTrue(is_nft("wall:nft_diamond_painting4"))
        self.assertTrue(is_nft("room:nft_birds_r18_cardinal"))
        self.assertTrue(is_nft("room:NFT_algo"))

    def test_no_confunde_furnis_normales(self):
        self.assertFalse(is_nft("room:easter16_habberge8ltd"))
        self.assertFalse(is_nft("room:xmas_cloth_r26_polarbearcub"))


class SinVentasTest(unittest.TestCase):
    hoy = date(2026, 12, 7)

    def test_se_guarda_si_alguna_vez_se_vendio(self):
        # Huevo Habberge Dragón: última venta el 18 oct a 1,022 y nada en 30 días
        dias = {"2026-10-18": [1022, 1], "2026-11-20": [0, 0]}
        self.assertTrue(keep_without_sales(dias, self.hoy))

    def test_no_se_guarda_si_nunca_se_vendio(self):
        self.assertFalse(keep_without_sales({"2026-11-20": [0, 0]}, self.hoy))
        self.assertFalse(keep_without_sales({}, self.hoy))


if __name__ == "__main__":
    unittest.main()
