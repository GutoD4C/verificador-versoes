"""Testes offline da lógica de comparação. Rodar: python3 -m unittest -v"""
import datetime as dt
import unittest

from verificar_versoes import AVISO, CRITICO, INFO, OK, Ciclo, avaliar, comparar, versao

HOJE = dt.date(2026, 11, 4)
PG = [
    Ciclo((18,), (18, 6), eol_data="2030-11-14"),
    Ciclo((16,), (16, 15), eol_data="2028-11-09"),
    Ciclo((13,), (13, 22), eol=True, eol_data="2025-11-13"),
]
NODE = [Ciclo((26,), (26, 13, 0), lts=True), Ciclo((25,), (25, 9, 0), eol=True), Ciclo((24,), (24, 22, 2), lts=True)]


class TestVersao(unittest.TestCase):
    def test_extrai_versao(self):
        self.assertEqual(versao("18.6"), (18, 6))
        self.assertEqual(versao("v24.22.1"), (24, 22, 1))
        self.assertIsNone(versao("sem versão"))

    def test_compara_numericamente(self):
        self.assertEqual(comparar((3, 9), (3, 15)), -1)  # como texto, "3.9" > "3.15"
        self.assertEqual(comparar((18, 6), (18, 6, 0)), 0)


class TestAvaliar(unittest.TestCase):
    def test_definida_igual_a_mais_recente(self):
        res = avaliar("PostgreSQL", "endoflife", "18", PG, HOJE)
        self.assertEqual(res.nivel, OK)
        self.assertEqual(res.mais_recente, (18, 6))

    def test_definida_eol(self):
        res = avaliar("PostgreSQL", "endoflife", "13", PG, HOJE)
        self.assertEqual(res.nivel, CRITICO)

    def test_definida_atras_da_mais_recente(self):
        res = avaliar("PostgreSQL", "endoflife", "16", PG, HOJE)
        self.assertEqual(res.nivel, AVISO)

    def test_patch_disponivel_e_info(self):
        res = avaliar("PostgreSQL", "endoflife", "18.4", PG, HOJE)
        self.assertEqual(res.nivel, INFO)

    def test_recomenda_lts_mais_recente(self):
        res = avaliar("Node.js", "endoflife", "24", NODE, HOJE)
        self.assertEqual(res.mais_recente, (26, 13, 0))
        self.assertEqual(res.rotulo, "LTS")
        self.assertEqual(res.nivel, AVISO)

    def test_fim_de_suporte_proximo(self):
        ciclos = [Ciclo((5,), (5, 2), eol_data="2027-01-01")]
        res = avaliar("X", "endoflife", "5", ciclos, HOJE)
        self.assertEqual(res.nivel, AVISO)

    def test_definida_invalida(self):
        res = avaliar("X", "endoflife", "abc", PG, HOJE)
        self.assertEqual(res.nivel, CRITICO)


if __name__ == "__main__":
    unittest.main()
