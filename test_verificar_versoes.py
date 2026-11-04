"""Testes offline da lógica de comparação. Rodar: python3 -m unittest -v"""
import datetime as dt
import unittest

from verificar_versoes import (AVISO, CATALOGO, CRITICO, INFO, OK, Ciclo, Item, avaliar, biblioteca,
                               comparar, normalizar, pesquisar, versao)

HOJE = dt.date(2026, 11, 4)
NODE = [
    Ciclo((26,), (26, 13, 0), lts=True),
    Ciclo((25,), (25, 9, 0), eol=True),
    Ciclo((24,), (24, 22, 2), lts=True),
    Ciclo((18,), (18, 20, 8), lts=True, eol=True, eol_data="2025-04-30"),
]
PG = [  # PostgreSQL não tem LTS
    Ciclo((18,), (18, 6), eol_data="2030-11-14"),
    Ciclo((16,), (16, 15), eol_data="2028-11-09"),
]


def mensagens(res):
    return " | ".join(m for _, m in res.alertas)


class TestVersao(unittest.TestCase):
    def test_extrai_versao(self):
        self.assertEqual(versao("18.6"), (18, 6))
        self.assertEqual(versao("v24.22.1"), (24, 22, 1))
        self.assertIsNone(versao("sem versão"))

    def test_compara_numericamente(self):
        self.assertEqual(comparar((3, 9), (3, 15)), -1)  # como texto, "3.9" > "3.15"
        self.assertEqual(comparar((18, 6), (18, 6, 0)), 0)


class TestAvaliar(unittest.TestCase):
    def test_definida_na_lts_mais_recente(self):
        res = avaliar("Node.js", "endoflife", "26", NODE, HOJE)
        self.assertEqual(res.nivel, OK)
        self.assertEqual(res.mais_recente, (26, 13, 0))

    def test_definida_atras_da_lts_mais_recente(self):
        res = avaliar("Node.js", "endoflife", "24", NODE, HOJE)
        self.assertEqual(res.nivel, AVISO)
        self.assertIn("atrás da LTS", mensagens(res))

    def test_definida_nao_lts(self):
        res = avaliar("Node.js", "endoflife", "27", NODE + [Ciclo((27,), (27, 0, 1))], HOJE)
        self.assertIn("não é LTS", mensagens(res))

    def test_definida_eol(self):
        res = avaliar("Node.js", "endoflife", "18", NODE, HOJE)
        self.assertEqual(res.nivel, CRITICO)

    def test_patch_disponivel_e_info(self):
        res = avaliar("Node.js", "endoflife", "26.10", NODE, HOJE)
        self.assertEqual(res.nivel, INFO)

    def test_sem_lts_mostra_estavel_mais_recente(self):
        res = avaliar("PostgreSQL", "endoflife", "18", PG, HOJE)
        self.assertEqual(res.mais_recente, (18, 6))
        self.assertFalse(res.lts)
        self.assertEqual(res.nivel, OK)

    def test_sem_lts_definida_atrasada(self):
        res = avaliar("PostgreSQL", "endoflife", "16", PG, HOJE)
        self.assertEqual(res.nivel, AVISO)
        self.assertIn("atrás da versão mais recente (18.6)", mensagens(res))

    def test_fim_de_suporte_proximo(self):
        ciclos = [Ciclo((5,), (5, 2), lts=True, eol_data="2027-01-01")]
        res = avaliar("X", "endoflife", "5", ciclos, HOJE)
        self.assertIn("termina em", mensagens(res))

    def test_definida_invalida(self):
        res = avaliar("X", "endoflife", "abc", NODE, HOJE)
        self.assertEqual(res.nivel, CRITICO)


class TestPesquisa(unittest.TestCase):
    ITENS = biblioteca() + [Item("Amazon RDS for MariaDB", "endoflife", "amazon-rds-mariadb", "Serviços")]

    def test_normaliza_acentos(self):
        self.assertEqual(normalizar("Versão ÉÇ"), "versao ec")

    def test_popular_vem_primeiro(self):
        achados = pesquisar("maria", self.ITENS)
        self.assertEqual([i.nome for i in achados], ["MariaDB", "Amazon RDS for MariaDB"])

    def test_pesquisa_por_id_e_varios_termos(self):
        self.assertEqual(pesquisar("temurin", self.ITENS)[0].nome, "Java (Eclipse Temurin)")
        self.assertEqual(pesquisar("rds maria", self.ITENS)[0].ident, "amazon-rds-mariadb")

    def test_catalogo_sem_repeticao(self):
        chaves = [(f, i) for _c, _n, f, i, _e in CATALOGO]
        self.assertEqual(len(chaves), len(set(chaves)))


if __name__ == "__main__":
    unittest.main()
