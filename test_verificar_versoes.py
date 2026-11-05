"""Testes offline da lógica de comparação. Rodar: python3 -m unittest -v"""
import datetime as dt
import unittest
from unittest.mock import patch

from verificar_versoes import (AVISO, CATALOGO, CRITICO, OK, VERSAO, Ciclo, Fragilidade, Item,
                               Resultado, avaliar, comparar, consultar_fragilidades,
                               descobrir_pacotes_instalados, normalizar,
                               modo_interativo,
                               pacotes_npm_instalados, pacotes_python_instalados,
                               pesquisar, severidade_osv, tela_inicio, versao)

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
    def test_versao_do_programa(self):
        self.assertEqual(VERSAO, "1.1.0")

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

    def test_atualizacao_grande_e_critico(self):
        res = avaliar("Node.js", "endoflife", "24", NODE, HOJE)
        self.assertEqual(res.nivel, CRITICO)
        self.assertIn("ATUALIZAÇÃO GRANDE", mensagens(res))

    def test_definida_nao_lts_e_aviso(self):
        res = avaliar("Node.js", "endoflife", "27", NODE + [Ciclo((27,), (27, 0, 1))], HOJE)
        self.assertEqual(res.nivel, AVISO)
        self.assertIn("não é LTS", mensagens(res))

    def test_definida_eol(self):
        res = avaliar("Node.js", "endoflife", "18", NODE, HOJE)
        self.assertEqual(res.nivel, CRITICO)

    def test_correcao_disponivel_e_critico(self):
        res = avaliar("Node.js", "endoflife", "26.10", NODE, HOJE)
        self.assertEqual(res.nivel, CRITICO)
        self.assertIn("CORREÇÃO", mensagens(res))

    def test_pypi_correcao_e_critico(self):
        ciclos = [Ciclo((2,), (2, 32, 5))]
        res = avaliar("requests", "pypi", "2.32.3", ciclos, HOJE)
        self.assertEqual(res.nivel, CRITICO)
        self.assertIn("CORREÇÃO", mensagens(res))

    def test_pypi_atualizacao_intermediaria_e_aviso(self):
        ciclos = [Ciclo((2,), (2, 32, 5))]
        res = avaliar("requests", "pypi", "2.31", ciclos, HOJE)
        self.assertEqual(res.nivel, AVISO)
        self.assertIn("intermediária", mensagens(res))

    def test_versao_em_dia_e_ok(self):
        res = avaliar("Node.js", "endoflife", "26.13.0", NODE, HOJE)
        self.assertEqual(res.nivel, OK)

    def test_sem_lts_mostra_estavel_mais_recente(self):
        res = avaliar("PostgreSQL", "endoflife", "18", PG, HOJE)
        self.assertEqual(res.mais_recente, (18, 6))
        self.assertFalse(res.lts)
        self.assertEqual(res.nivel, OK)

    def test_sem_lts_definida_atrasada(self):
        res = avaliar("PostgreSQL", "endoflife", "16", PG, HOJE)
        self.assertEqual(res.nivel, CRITICO)
        self.assertIn("16 → 18.6", mensagens(res))

    def test_fim_de_suporte_proximo(self):
        ciclos = [Ciclo((5,), (5, 2), lts=True, eol_data="2027-01-01")]
        res = avaliar("X", "endoflife", "5", ciclos, HOJE)
        self.assertIn("termina em", mensagens(res))

    def test_definida_invalida(self):
        res = avaliar("X", "endoflife", "abc", NODE, HOJE)
        self.assertEqual(res.nivel, CRITICO)


class TestPesquisa(unittest.TestCase):
    ITENS = [
        Item("MariaDB", "endoflife", "mariadb", "Bancos de dados", popular=True),
        Item("Eclipse Temurin", "endoflife", "eclipse-temurin", "Linguagens", popular=True,
             apelidos="temurin java openjdk jdk"),
        Item("Amazon RDS for MariaDB", "endoflife", "amazon-rds-mariadb", "Serviços"),
    ]

    def test_normaliza_acentos(self):
        self.assertEqual(normalizar("Versão ÉÇ"), "versao ec")

    def test_popular_vem_primeiro(self):
        achados = pesquisar("maria", self.ITENS)
        self.assertEqual([i.nome for i in achados], ["MariaDB", "Amazon RDS for MariaDB"])

    def test_pesquisa_por_id_e_varios_termos(self):
        self.assertEqual(pesquisar("java", self.ITENS)[0].nome, "Eclipse Temurin")
        self.assertEqual(pesquisar("rds maria", self.ITENS)[0].ident, "amazon-rds-mariadb")

    def test_catalogo_sem_repeticao(self):
        chaves = [(f, i) for _g, f, i, _p in CATALOGO]
        self.assertEqual(len(chaves), len(set(chaves)))


class TestFragilidades(unittest.TestCase):
    def test_fragilidade_torna_resultado_critico(self):
        res = Resultado("Pacote", "PyPI", (1, 2, 3),
                        fragilidades=[Fragilidade("CVE-2026-1234", "Falha conhecida")])
        self.assertEqual(res.nivel, CRITICO)

    def test_extrai_severidade_do_ecossistema(self):
        vuln = {"affected": [{"ecosystem_specific": {"severity": "high"}}]}
        self.assertEqual(severidade_osv(vuln), "HIGH")

    @patch("verificar_versoes._post_json")
    def test_consulta_osv_preenche_fragilidades(self, post_json):
        post_json.return_value = {"vulns": [{
            "id": "CVE-2026-1234", "summary": "Falha conhecida",
            "database_specific": {"severity": "HIGH"},
        }]}
        res = Resultado("exemplo", "npm", (1, 2, 3))
        consultar_fragilidades(
            {"nome": "exemplo", "fonte": "npm", "id": "exemplo", "definida": "1.2.3"},
            res,
        )
        self.assertEqual(res.fragilidades[0].ident, "CVE-2026-1234")
        self.assertEqual(res.fragilidades[0].severidade, "HIGH")
        self.assertEqual(res.nivel, CRITICO)

    def test_nao_consulta_versao_incompleta(self):
        res = Resultado("exemplo", "npm", (1,))
        consultar_fragilidades(
            {"nome": "exemplo", "fonte": "npm", "id": "exemplo", "definida": "1"},
            res,
        )
        self.assertIn("versão completa", res.log_fragilidades)


class TestPacotesInstalados(unittest.TestCase):
    @patch("verificar_versoes.importlib.metadata.distributions")
    def test_lista_pacotes_python_e_normaliza_nome(self, distributions):
        dist = unittest.mock.Mock()
        dist.metadata = {"Name": "Meu_Pacote.Teste"}
        dist.version = "1.2.3"
        distributions.return_value = [dist]
        self.assertEqual(pacotes_python_instalados(), [{
            "nome": "Meu_Pacote.Teste", "fonte": "pypi",
            "id": "meu-pacote-teste", "definida": "1.2.3",
        }])

    @patch("verificar_versoes.subprocess.run")
    @patch("verificar_versoes.shutil.which", return_value="/usr/bin/npm")
    def test_lista_pacotes_npm_globais(self, _which, run):
        run.return_value = unittest.mock.Mock(
            stdout='{"dependencies":{"typescript":{"version":"5.9.3"}}}',
            stderr="", returncode=0,
        )
        pacotes, aviso = pacotes_npm_instalados()
        self.assertIsNone(aviso)
        self.assertEqual(pacotes[0]["id"], "typescript")
        self.assertEqual(pacotes[0]["definida"], "5.9.3")

    @patch("verificar_versoes.pacotes_npm_instalados", return_value=([], "npm ausente"))
    @patch("verificar_versoes.pacotes_python_instalados", return_value=[{"id": "x"}])
    def test_descoberta_preserva_aviso(self, _python, _npm):
        pacotes, avisos = descobrir_pacotes_instalados()
        self.assertEqual(pacotes, [{"id": "x"}])
        self.assertEqual(avisos, ["npm ausente"])

    @patch("verificar_versoes.perguntar", return_value="3")
    def test_pacotes_instalados_sao_terceira_opcao(self, _perguntar):
        self.assertEqual(tela_inicio([]), "3")

    @patch("verificar_versoes.confirmar", return_value=False)
    @patch("verificar_versoes.executar_verificacao", return_value=AVISO)
    @patch("verificar_versoes.descobrir_pacotes_instalados")
    @patch("verificar_versoes.tela_inicio", return_value="3")
    def test_modo_interativo_verifica_instalados(self, _tela, descobrir, executar, _confirmar):
        instalados = [{
            "nome": "exemplo", "fonte": "pypi", "id": "exemplo", "definida": "1.0.0",
        }]
        descobrir.return_value = (instalados, ["aviso"])
        self.assertEqual(modo_interativo(), AVISO)
        executar.assert_called_once_with(instalados, instalados=True, avisos=["aviso"])


if __name__ == "__main__":
    unittest.main()
