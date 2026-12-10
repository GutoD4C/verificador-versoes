"""Testes offline da lógica de comparação e dos helpers da GUI. Rodar: python3 -m unittest -v"""
import datetime as dt
from pathlib import Path
import unittest
from unittest.mock import patch

from verificador_gui import (
    CATEGORIA_TODAS,
    catalogo_offline_padrao,
    extrair_categorias,
    filtrar_itens_dropdown,
    formatar_relatorio_texto,
    formatar_rotulo_item,
    montar_plano_atualizacoes,
    resumir_resultados,
    validar_versao_texto,
)
from verificar_versoes import (AVISO, CATALOGO, CRITICO, OK, VERSAO, Ciclo, Fragilidade, Item,
                               Resultado, _post_json, avaliar, buscar_json,
                               codificar_identificador, comparar, consultar_fragilidades,
                               comando_atualizacao, descobrir_pacotes_instalados,
                               detectar_ferramenta, fragilidades_nvd, main, normalizar,
                               modo_interativo, pesquisar, serializar_resultados,
                               severidade_osv, tela_inicio, validar_url_https, versao)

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
        self.assertEqual(VERSAO, "1.3.3")
        arquivo_version = Path(__file__).resolve().with_name("VERSION").read_text(encoding="utf-8").strip()
        self.assertEqual(VERSAO, arquivo_version)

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

    @patch("verificar_versoes.buscar_json")
    def test_consulta_nvd_por_cpe_extrai_cvss_e_cwe(self, buscar):
        buscar.return_value = {"vulnerabilities": [{"cve": {
            "id": "CVE-2026-9999",
            "descriptions": [{"lang": "en", "value": "Falha no produto"}],
            "metrics": {"cvssMetricV31": [{"cvssData": {
                "baseScore": 9.8, "baseSeverity": "CRITICAL",
            }}]},
            "weaknesses": [{"description": [{"value": "CWE-787"}]}],
            "configurations": [{"nodes": [{"cpeMatch": [{
                "vulnerable": True,
                "criteria": "cpe:2.3:a:postgresql:postgresql:*:*:*:*:*:*:*:*",
            }]}]}],
        }}]}
        frag = fragilidades_nvd("postgresql", "16.4")[0]
        self.assertEqual(frag.ident, "CVE-2026-9999")
        self.assertEqual(frag.cvss, 9.8)
        self.assertEqual(frag.cwes, ["CWE-787"])
        self.assertIn("cpeName=", buscar.call_args.args[0])

    @patch("verificar_versoes.buscar_json")
    def test_nvd_ignora_produto_usado_apenas_como_plataforma(self, buscar):
        buscar.return_value = {"vulnerabilities": [{"cve": {
            "id": "CVE-2009-2943", "descriptions": [], "metrics": {},
            "configurations": [{"nodes": [{"cpeMatch": [{
                "vulnerable": False,
                "criteria": "cpe:2.3:a:postgresql:postgresql:*:*:*:*:*:*:*:*",
            }, {
                "vulnerable": True,
                "criteria": "cpe:2.3:a:ocaml:postgresql-ocaml:1.5.4:*:*:*:*:*:*:*",
            }]}]}],
        }}]}
        self.assertEqual(fragilidades_nvd("postgresql", "16.15"), [])


class TestPacotesInstalados(unittest.TestCase):
    @patch("verificar_versoes.subprocess.run")
    @patch("verificar_versoes.shutil.which", return_value="/usr/bin/psql")
    def test_detecta_ferramenta_de_desenvolvimento(self, _which, run):
        run.return_value = unittest.mock.Mock(
            stdout="psql (PostgreSQL) 16.4",
            stderr="", returncode=0,
        )
        pacote, aviso = detectar_ferramenta(
            "PostgreSQL", "endoflife", "postgresql", ("psql", "--version"),
        )
        self.assertIsNone(aviso)
        self.assertEqual(pacote["id"], "postgresql")
        self.assertEqual(pacote["definida"], "16.4")

    @patch("verificar_versoes.detectar_ferramenta", return_value=(None, None))
    def test_descoberta_inclui_python_e_ignora_bibliotecas(self, _detectar):
        pacotes, avisos = descobrir_pacotes_instalados()
        self.assertEqual([p["id"] for p in pacotes], ["python"])
        self.assertEqual(avisos, [])

    @patch("verificar_versoes.subprocess.run")
    @patch("verificar_versoes.shutil.which")
    def test_monta_atualizacao_apt_do_pacote_proprietario(self, which, run):
        which.side_effect = lambda nome: f"/usr/bin/{nome}" if nome in {
            "apt-get", "dpkg-query", "sudo",
        } else None
        run.return_value = unittest.mock.Mock(
            returncode=1, stdout="postgresql-16\npostgresql-client-16\n",
        )
        comando = comando_atualizacao({
            "id": "postgresql", "executavel": "/usr/bin/psql",
        })
        self.assertEqual(comando, [
            "sudo", "apt-get", "install", "--only-upgrade",
            "postgresql-16", "postgresql-client-16",
        ])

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


class TestInterfaceDesktopHelpers(unittest.TestCase):
    def test_catalogo_offline_padrao_cobre_catalogo(self):
        itens = catalogo_offline_padrao()
        self.assertEqual(len(itens), len(CATALOGO))
        categorias = extrair_categorias(itens)
        self.assertEqual(categorias[0], CATEGORIA_TODAS)
        self.assertIn("Bancos de dados", categorias)

    def test_filtrar_itens_dropdown_por_categoria_e_termo(self):
        itens = catalogo_offline_padrao()
        bancos = filtrar_itens_dropdown(itens, categoria="Bancos de dados")
        self.assertTrue(bancos)
        self.assertTrue(all(i.categoria == "Bancos de dados" for i in bancos))
        pg = filtrar_itens_dropdown(itens, categoria="Bancos de dados", termo="postgres")
        self.assertEqual(pg[0].ident, "postgresql")
        self.assertIn("PostgreSQL", formatar_rotulo_item(pg[0]))

    def test_validar_versao_texto(self):
        self.assertEqual(validar_versao_texto(" v26.13.0 "), "26.13.0")
        self.assertEqual(validar_versao_texto("18"), "18")
        self.assertIsNone(validar_versao_texto("18.x"))
        self.assertIsNone(validar_versao_texto(""))

    def test_resumo_relatorio_e_serializacao(self):
        r_ok = Resultado("Node.js", "endoflife.date", (26, 13, 0), (26, 13, 0), lts=True)
        r_crit = Resultado(
            "requests", "PyPI", (2, 32, 3), (2, 32, 5),
            alertas=[(CRITICO, "CORREÇÃO disponível: 2.32.3 → 2.32.5")],
            fragilidades=[Fragilidade("CVE-2026-1234", "Falha teste", severidade="HIGH")],
        )
        resumo = resumir_resultados([r_ok, r_crit])
        self.assertEqual(resumo, {"total": 2, "ok": 1, "aviso": 0, "critico": 1, "cves": 1})

        txt = formatar_relatorio_texto([r_ok, r_crit], "08/12/2026 15:00", "Definida")
        self.assertIn(f"Verificador de Versões v{VERSAO}", txt)
        self.assertIn("CVE-2026-1234", txt)

        dados = serializar_resultados([r_ok, r_crit], "08/12/2026 15:00", "manual")
        self.assertEqual(dados["versao_ferramenta"], VERSAO)
        self.assertEqual(len(dados["pacotes"]), 2)

    @patch("verificador_gui.comando_atualizacao", return_value=["winget", "upgrade", "--id", "OpenJS.NodeJS.LTS", "--exact"])
    def test_montar_plano_atualizacoes_filtra_atrasados(self, _cmd):
        pacotes = [
            {"nome": "Node.js", "fonte": "endoflife", "id": "nodejs", "definida": "24.0.0"},
            {"nome": "Python", "fonte": "endoflife", "id": "python", "definida": "3.15.0"},
        ]
        resultados = [
            Resultado("Node.js", "endoflife.date", (24, 0, 0), (26, 13, 0), lts=True),
            Resultado("Python", "endoflife.date", (3, 15, 0), (3, 15, 0)),
        ]
        plano = montar_plano_atualizacoes(pacotes, resultados)
        self.assertEqual(len(plano), 1)
        self.assertEqual(plano[0][0]["id"], "nodejs")

    @patch("verificador_gui.iniciar_gui", return_value=0)
    def test_cli_flag_gui_inicia_interface_desktop(self, iniciar):
        self.assertEqual(main(["--gui"]), 0)
        iniciar.assert_called_once_with()


class TestSegurancaRede(unittest.TestCase):
    def test_validar_url_https_aceita_fontes_oficiais(self):
        self.assertEqual(
            validar_url_https("https://endoflife.date/api/v1/products/python/"),
            "https://endoflife.date/api/v1/products/python/",
        )
        self.assertEqual(
            validar_url_https("https://api.osv.dev/v1/query"),
            "https://api.osv.dev/v1/query",
        )

    def test_validar_url_https_rejeita_esquemas_e_hosts_nao_oficiais(self):
        for url_invalida in (
            "http://endoflife.date/api/v1/products/",
            "file:///etc/passwd",
            "https://evil.example.com/api",
            "https://user:pass@pypi.org/pypi/requests/json",
        ):
            with self.assertRaises(ValueError):
                validar_url_https(url_invalida)
            with self.assertRaises(ValueError):
                buscar_json(url_invalida)
            with self.assertRaises(ValueError):
                _post_json(url_invalida, {})

    def test_codificar_identificador_bloqueia_path_traversal(self):
        self.assertEqual(codificar_identificador("requests"), "requests")
        self.assertEqual(codificar_identificador("@types/node", permitir_escopo=True), "@types/node")
        for invalido in ("", "../etc/passwd", "pkg?x=1", "pkg#frag", "pkg name", "a/b"):
            with self.assertRaises(ValueError):
                codificar_identificador(invalido)


if __name__ == "__main__":
    unittest.main()
