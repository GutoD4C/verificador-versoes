#!/usr/bin/env python3
"""Verificador de versões de pacotes.

Uso:
  verificar-versoes            abre o menu: consultar a biblioteca ou pesquisar;
                               você confirma o pacote, informa a versão, adiciona
                               outros ou segue para a verificação
  verificar-versoes --arquivo  verifica a lista do arquivo versoes.toml
  verificar-versoes --instalados
                               verifica pacotes Python e npm globais instalados

Para cada pacote, compara:
  - a versão DEFINIDA (informada por você ou no versoes.toml);
  - a versão MAIS RECENTE publicada (endoflife.date, PyPI ou npm): a LTS mais
    recente quando o produto tem LTS; senão, a estável mais recente.

Alertas:
  CRÍTICO = sem suporte (EOL), atualização grande (versão principal nova) ou
            correção disponível; versão inválida
  AVISO   = atualização intermediária, definida não é LTS, fim de suporte
            próximo, fonte indisponível

Códigos de saída: 0 = tudo OK; 1 = há AVISO; 2 = há CRÍTICO.

Tudo é consultado online a cada execução (endoflife.date, PyPI, npm): nada de
versões fixas no código.

Requer apenas Python 3.11+ (biblioteca padrão).
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import shutil
import subprocess
import sys
import tomllib
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path

VERSAO = "1.3.3"
USER_AGENT = f"verificador-versoes/{VERSAO}"
TIMEOUT = 15  # segundos por consulta
DIAS_AVISO_EOL = 180  # avisa quando o fim do suporte estiver a menos disso


def caminho_recurso(nome: str) -> Path:
    """Resolve arquivos do projeto tanto em execução direta quanto empacotados em .exe."""
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    candidato = base / nome
    if candidato.exists():
        return candidato
    return Path(__file__).resolve().with_name(nome)

# Níveis de alerta (quanto maior, mais grave)
OK, INFO, AVISO, CRITICO = 0, 1, 2, 3
ROTULO = {OK: "OK", INFO: "INFO", AVISO: "AVISO", CRITICO: "CRÍTICO"}
COR = {OK: "\033[32m", INFO: "\033[36m", AVISO: "\033[33m", CRITICO: "\033[31m"}
FIM_COR = "\033[0m"

FONTES = {"endoflife": "endoflife.date", "pypi": "PyPI", "npm": "npm"}
ECOSSISTEMAS_OSV = {"pypi": "PyPI", "npm": "npm"}
URL_OSV = "https://api.osv.dev/v1/query"
URL_NVD = "https://services.nvd.nist.gov/rest/json/cves/2.0"
CPE_NVD = {
    "python": "cpe:2.3:a:python:python:{versao}:*:*:*:*:*:*:*",
    "postgresql": "cpe:2.3:a:postgresql:postgresql:{versao}:*:*:*:*:*:*:*",
    "nodejs": "cpe:2.3:a:nodejs:node.js:{versao}:*:*:*:*:*:*:*",
    "git": "cpe:2.3:a:git-scm:git:{versao}:*:*:*:*:*:*:*",
    "docker-engine": "cpe:2.3:a:docker:docker:{versao}:*:*:*:*:*:*:*",
    "go": "cpe:2.3:a:golang:go:{versao}:*:*:*:*:*:*:*",
    "php": "cpe:2.3:a:php:php:{versao}:*:*:*:*:*:*:*",
    "ruby": "cpe:2.3:a:ruby-lang:ruby:{versao}:*:*:*:*:*:*:*",
    "rust": "cpe:2.3:a:rust-lang:rust:{versao}:*:*:*:*:*:*:*",
    "dotnet": "cpe:2.3:a:microsoft:.net:{versao}:*:*:*:*:*:*:*",
}


# --------------------------------------------------------------------------- #
# Versões
# --------------------------------------------------------------------------- #
_RE_VERSAO = re.compile(r"\d+(?:\.\d+)*")


def versao(texto: str | None) -> tuple[int, ...] | None:
    """Extrai a primeira versão numérica de um texto: 'v24.1.0' -> (24, 1, 0)."""
    if not texto:
        return None
    m = _RE_VERSAO.search(str(texto))
    return tuple(int(p) for p in m.group().split(".")) if m else None


def fmt(v: tuple[int, ...] | None) -> str:
    return ".".join(map(str, v)) if v else "—"


def comparar(a: tuple[int, ...], b: tuple[int, ...]) -> int:
    """Compara versões completando com zeros (18.6 == 18.6.0). Retorna -1, 0 ou 1."""
    n = max(len(a), len(b))
    a, b = a + (0,) * (n - len(a)), b + (0,) * (n - len(b))
    return (a > b) - (a < b)


@dataclass
class Ciclo:
    """Uma linha de versões (ex.: PostgreSQL 18, Python 3.14, Node.js 26)."""
    nome: tuple[int, ...]
    ultima: tuple[int, ...] | None = None
    lts: bool = False
    eol: bool = False
    eol_data: str | None = None


def ciclo_de(v: tuple[int, ...] | None, ciclos: list[Ciclo]) -> Ciclo | None:
    """Encontra o ciclo ao qual a versão pertence (o de prefixo mais longo)."""
    if not v:
        return None
    candidatos = [c for c in ciclos if v[: len(c.nome)] == c.nome]
    return max(candidatos, key=lambda c: len(c.nome), default=None)


# --------------------------------------------------------------------------- #
# Fontes de "versão mais recente"
# --------------------------------------------------------------------------- #
HOSTS_PERMITIDOS = frozenset({
    "endoflife.date",
    "pypi.org",
    "registry.npmjs.org",
    "api.osv.dev",
    "services.nvd.nist.gov",
})


def validar_url_https(url: str) -> str:
    """Garante esquema HTTPS e host oficial permitido antes de abrir a conexão."""
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme != "https" or parsed.hostname not in HOSTS_PERMITIDOS:
        raise ValueError(f"URL não permitida: {url!r}")
    if parsed.username or parsed.password:
        raise ValueError("URL com credenciais embutidas não é permitida.")
    return url


def codificar_identificador(ident: str, permitir_escopo: bool = False) -> str:
    """Valida e codifica identificadores de pacote para uso seguro em caminhos de URL."""
    texto = str(ident).strip()
    if (not texto or ".." in texto or "?" in texto or "#" in texto
            or "\\" in texto or any(c.isspace() for c in texto)):
        raise ValueError(f"Identificador de pacote inválido: {ident!r}")
    if permitir_escopo:
        if texto.startswith("/") or texto.endswith("/") or "//" in texto:
            raise ValueError(f"Identificador de pacote inválido: {ident!r}")
        return urllib.parse.quote(texto, safe="@/")
    if "/" in texto:
        raise ValueError(f"Identificador de pacote inválido: {ident!r}")
    return urllib.parse.quote(texto, safe="")


def buscar_json(url: str):
    validar_url_https(url)
    req = urllib.request.Request(
        url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"}
    )
    with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:  # nosec B310
        return json.load(resp)


def ciclos_endoflife(produto: str) -> list[Ciclo]:
    slug = codificar_identificador(produto)
    dados = buscar_json(f"https://endoflife.date/api/v1/products/{slug}/")
    ciclos = []
    for r in dados["result"]["releases"]:
        nome = versao(r.get("name"))
        if not nome:
            continue
        ciclos.append(Ciclo(
            nome=nome,
            ultima=versao((r.get("latest") or {}).get("name")),
            lts=bool(r.get("isLts")),
            eol=bool(r.get("isEol")),
            eol_data=r.get("eolFrom") if isinstance(r.get("eolFrom"), str) else None,
        ))
    return ciclos


def ciclos_pypi(pacote: str) -> list[Ciclo]:
    """Agrupa as versões estáveis do PyPI por versão maior (ignora pré-lançamentos e yanked)."""
    slug = codificar_identificador(pacote)
    dados = buscar_json(f"https://pypi.org/pypi/{slug}/json")
    por_maior: dict[tuple[int, ...], tuple[int, ...]] = {}
    for texto, arquivos in dados.get("releases", {}).items():
        if not re.fullmatch(r"\d+(\.\d+)*", texto):
            continue
        if not arquivos or all(a.get("yanked") for a in arquivos):
            continue
        v = versao(texto)
        chave = v[:1]
        if chave not in por_maior or comparar(v, por_maior[chave]) > 0:
            por_maior[chave] = v
    return [Ciclo(nome=k, ultima=v) for k, v in por_maior.items()]


def ciclos_npm(pacote: str) -> list[Ciclo]:
    """npm: usa a tag 'latest' (versão estável mais recente)."""
    slug = codificar_identificador(pacote, permitir_escopo=True)
    dados = buscar_json(f"https://registry.npmjs.org/{slug}/latest")
    v = versao(dados.get("version"))
    return [Ciclo(nome=v[:1], ultima=v)] if v else []


BUSCADORES = {"endoflife": ciclos_endoflife, "pypi": ciclos_pypi, "npm": ciclos_npm}


# --------------------------------------------------------------------------- #
# Descoberta da stack de desenvolvimento instalada
# --------------------------------------------------------------------------- #
FERRAMENTAS_DESENVOLVIMENTO = [
    # nome exibido, fonte, identificador na fonte, comando de versão
    ("PostgreSQL", "endoflife", "postgresql", ("psql", "--version")),
    ("Node.js", "endoflife", "nodejs", ("node", "--version")),
    ("npm", "npm", "npm", ("npm", "--version")),
    ("Git", "endoflife", "git", ("git", "--version")),
    ("Docker Engine", "endoflife", "docker-engine", ("docker", "--version")),
    ("Go", "endoflife", "go", ("go", "version")),
    ("PHP", "endoflife", "php", ("php", "--version")),
    ("Ruby", "endoflife", "ruby", ("ruby", "--version")),
    ("Rust", "endoflife", "rust", ("rustc", "--version")),
    (".NET", "endoflife", "dotnet", ("dotnet", "--version")),
]


def detectar_ferramenta(nome: str, fonte: str, ident: str,
                        comando: tuple[str, ...]) -> tuple[dict | None, str | None]:
    """Detecta uma ferramenta pelo PATH e extrai sua versão instalada."""
    executavel = shutil.which(comando[0])
    if not executavel:
        return None, None
    try:
        proc = subprocess.run(
            [executavel, *comando[1:]],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            timeout=TIMEOUT, check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as e:
        return None, f"não foi possível identificar a versão de {nome}: {e}"
    saida = "\n".join(x for x in (proc.stdout, proc.stderr) if x).strip()
    instalada = versao(saida)
    if proc.returncode or not instalada:
        return None, f"não foi possível identificar a versão de {nome}"
    return {
        "nome": nome, "fonte": fonte, "id": ident,
        "definida": fmt(instalada), "executavel": executavel,
    }, None


def descobrir_pacotes_instalados() -> tuple[list[dict], list[str]]:
    """Descobre somente ferramentas que compõem uma stack de desenvolvimento."""
    pacotes = [{
        "nome": "Python", "fonte": "endoflife", "id": "python",
        "definida": fmt(sys.version_info[:3]), "executavel": sys.executable,
    }]
    avisos = []
    for especificacao in FERRAMENTAS_DESENVOLVIMENTO:
        pacote, aviso = detectar_ferramenta(*especificacao)
        if pacote:
            pacotes.append(pacote)
        if aviso:
            avisos.append(aviso)
    return pacotes, avisos


# --------------------------------------------------------------------------- #
# Avaliação
# --------------------------------------------------------------------------- #
@dataclass
class Fragilidade:
    """Vulnerabilidade conhecida retornada pelo OSV para a versão exata."""
    ident: str
    resumo: str
    severidade: str | None = None
    cvss: float | None = None
    cwes: list[str] = field(default_factory=list)
    fonte: str = "OSV"
    url: str | None = None


@dataclass
class Resultado:
    nome: str
    fonte: str
    definida: tuple[int, ...] | None
    mais_recente: tuple[int, ...] | None = None
    lts: bool = False  # se a mais recente é LTS
    alertas: list[tuple[int, str]] = field(default_factory=list)
    fragilidades: list[Fragilidade] = field(default_factory=list)
    log_fragilidades: str = "não consultado"

    @property
    def nivel(self) -> int:
        nivel_alertas = max((n for n, _ in self.alertas), default=OK)
        return max(nivel_alertas, CRITICO if self.fragilidades else OK)


def avaliar(nome: str, fonte: str, definida_txt: str, ciclos: list[Ciclo],
            hoje: dt.date) -> Resultado:
    definida = versao(definida_txt)
    res = Resultado(nome=nome, fonte=FONTES.get(fonte, fonte), definida=definida)
    alerta = res.alertas.append

    if not definida:
        alerta((CRITICO, f"versão definida inválida: {definida_txt!r}"))
        return res
    if not ciclos:
        alerta((AVISO, "a fonte não retornou versões"))
        return res

    # Mais recente: a LTS mais recente com suporte; sem LTS, a estável mais recente com suporte.
    ordenados = sorted(ciclos, key=lambda c: c.nome, reverse=True)
    lts = [c for c in ordenados if c.lts and not c.eol]
    suportados = [c for c in ordenados if not c.eol] or ordenados
    alvo = lts[0] if lts else suportados[0]
    res.mais_recente = alvo.ultima or alvo.nome
    res.lts = bool(lts)

    # 1) Suporte do ciclo da versão definida
    c_def = ciclo_de(definida, ciclos)
    if c_def is None:
        if fonte == "endoflife":
            alerta((AVISO, f"o ciclo da versão definida {fmt(definida)} não consta na fonte"))
    else:
        if c_def.eol:
            desde = f" desde {data_br(c_def.eol_data)}" if c_def.eol_data else ""
            alerta((CRITICO, f"versão definida {fmt(definida)} está SEM SUPORTE (EOL){desde}"))
        elif c_def.eol_data:
            dias = (dt.date.fromisoformat(c_def.eol_data) - hoje).days
            if 0 <= dias <= DIAS_AVISO_EOL:
                alerta((AVISO, f"suporte do ciclo {fmt(c_def.nome)} termina em "
                               f"{data_br(c_def.eol_data)} ({dias} dias)"))
        # Atualização dentro do mesmo ciclo (só dá para saber com a versão completa, ex.: 16.10)
        if (c_def.ultima and len(definida) > len(c_def.nome)
                and comparar(definida, c_def.ultima) < 0):
            # endoflife.date: tudo dentro do ciclo é correção (ex.: PostgreSQL 18.4 -> 18.6).
            # PyPI/npm (semver): correção = mesmo X.Y; mudança de Y é atualização intermediária.
            semver = fonte in ("pypi", "npm")
            n = len(c_def.nome) + 1
            if not semver or definida[:n] == c_def.ultima[:n]:
                alerta((CRITICO, f"CORREÇÃO disponível: {fmt(definida)} → {fmt(c_def.ultima)}"))
            else:
                alerta((AVISO, f"atualização intermediária disponível: "
                               f"{fmt(definida)} → {fmt(c_def.ultima)}"))

    # 2) Definida x mais recente: ciclo mais novo = atualização grande
    tipo = "LTS" if res.lts else "versão"
    base = c_def.nome if c_def else definida[: len(alvo.nome)]
    if comparar(base, alvo.nome) < 0:
        alerta((CRITICO, f"ATUALIZAÇÃO GRANDE disponível: {fmt(definida)} → "
                         f"{fmt(res.mais_recente)} ({tipo} mais recente)"))
    elif res.lts and (c_def is None or not c_def.lts):
        alerta((AVISO, f"versão definida {fmt(definida)} não é LTS "
                       f"(LTS mais recente: {fmt(res.mais_recente)})"))

    return res


def data_br(iso: str | None) -> str:
    try:
        return dt.date.fromisoformat(iso).strftime("%d/%m/%Y")
    except (TypeError, ValueError):
        return str(iso)


# --------------------------------------------------------------------------- #
# Saída
# --------------------------------------------------------------------------- #
_CORES_WINDOWS: bool | None = None


def ativar_cores_windows() -> bool:
    """No Windows, liga o suporte a cores ANSI do console (Windows 10 ou superior)."""
    global _CORES_WINDOWS
    if _CORES_WINDOWS is None:
        try:
            import ctypes
            kernel32 = ctypes.windll.kernel32
            handle = kernel32.GetStdHandle(-11)  # STD_OUTPUT_HANDLE
            modo = ctypes.c_uint32()
            _CORES_WINDOWS = bool(
                kernel32.GetConsoleMode(handle, ctypes.byref(modo))
                and kernel32.SetConsoleMode(handle, modo.value | 0x0004))  # VT processing
        except (AttributeError, OSError):
            _CORES_WINDOWS = False
    return _CORES_WINDOWS


def usar_cor() -> bool:
    if not sys.stdout.isatty() or os.environ.get("NO_COLOR"):
        return False
    return ativar_cores_windows() if os.name == "nt" else True


def saida_utf8() -> None:
    """Grava sempre em UTF-8, para símbolos como → e ★ não darem erro.

    No Windows, a saída redirecionada para arquivo usa por padrão a codificação
    cp1252, que não tem esses símbolos.
    """
    for fluxo in (sys.stdout, sys.stderr):
        try:
            if (fluxo.encoding or "").lower().replace("-", "") != "utf8":
                fluxo.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass


def colorir(texto: str, nivel: int) -> str:
    return f"{COR[nivel]}{texto}{FIM_COR}" if usar_cor() else texto


def imprimir_tabela(resultados: list[Resultado], data_base: str,
                    rotulo_versao: str = "Definida") -> None:
    cab = ["Pacote", "Fonte", rotulo_versao, "Mais recente", "Status"]
    linhas = [[
        r.nome, r.fonte, fmt(r.definida),
        rotulo_recente(r),
        ROTULO[r.nivel],
    ] for r in resultados]
    larg = [max(len(str(x)) for x in col) for col in zip(cab, *linhas)]

    print(f"Verificação de versões — data-base: {data_base}")
    print("Fontes: endoflife.date, PyPI e npm (consultadas agora)\n")
    print("  ".join(c.ljust(w) for c, w in zip(cab, larg)))
    print("  ".join("-" * w for w in larg))
    for r, linha in zip(resultados, linhas):
        colunas = "  ".join(str(c).ljust(w) for c, w in zip(linha[:-1], larg))
        print(f"{colunas}  {colorir(linha[-1], r.nivel)}")

    alertas = [(r, n, m) for r in resultados for n, m in r.alertas]
    if alertas:
        print("\nAlertas:")
        for r, n, m in sorted(alertas, key=lambda a: -a[1]):
            print(f"  [{colorir(ROTULO[n], n)}] {r.nome}: {m}")
    else:
        print("\nNenhum alerta: todas as versões definidas estão na mais recente.")

    imprimir_log_fragilidades(resultados)


def imprimir_log_fragilidades(resultados: list[Resultado]) -> None:
    """Exibe ao final um log separado de vulnerabilidades conhecidas."""
    print("\nLog de possíveis fragilidades (OSV + NVD):")
    for r in resultados:
        if r.fragilidades:
            print(f"  [{colorir('CRÍTICO', CRITICO)}] {r.nome} {fmt(r.definida)}: "
                  f"{len(r.fragilidades)} vulnerabilidade(s) conhecida(s)")
            for frag in r.fragilidades[:1]:
                sev = f" · severidade {frag.severidade}" if frag.severidade else ""
                cvss = f" · CVSS {frag.cvss}" if frag.cvss is not None else ""
                cwes = f" · {', '.join(frag.cwes)}" if frag.cwes else ""
                resumo = " ".join(frag.resumo.split())
                if len(resumo) > 140:
                    resumo = resumo[:137].rstrip() + "..."
                print(f"    - {frag.ident} · {frag.fonte}{sev}{cvss}{cwes}: {resumo}")
                if frag.url:
                    print(f"      {frag.url}")
            restantes = len(r.fragilidades) - 1
            if restantes > 0:
                print(f"    ... e mais {restantes} vulnerabilidade(s); use --json para detalhes.")
        else:
            print(f"  [INFO] {r.nome} {fmt(r.definida)}: {r.log_fragilidades}")


def rotulo_recente(r: Resultado) -> str:
    if not r.mais_recente:
        return "—"
    return f"{fmt(r.mais_recente)} ({'LTS' if r.lts else 'sem LTS'})"


def anotar_github(resultados: list[Resultado], data_base: str) -> None:
    """No GitHub Actions, gera anotações (::warning/::error) e o resumo da execução."""
    if os.environ.get("GITHUB_ACTIONS") != "true":
        return
    for r in resultados:
        for n, m in r.alertas:
            if n >= AVISO:
                tipo = "error" if n == CRITICO else "warning"
                print(f"::{tipo} title={r.nome}::{m}")
        for frag in r.fragilidades:
            print(f"::error title={r.nome} - {frag.ident}::{frag.resumo}")
    resumo = os.environ.get("GITHUB_STEP_SUMMARY")
    if resumo:
        with open(resumo, "a", encoding="utf-8") as f:
            f.write(f"## Verificação de versões\n\nData-base: {data_base} · "
                    "Fontes: endoflife.date, PyPI, npm\n\n")
            f.write("| Pacote | Definida | Mais recente | Status |\n|---|---|---|---|\n")
            for r in resultados:
                f.write(f"| {r.nome} | {fmt(r.definida)} | {rotulo_recente(r)} | "
                        f"{ROTULO[r.nivel]} |\n")


# --------------------------------------------------------------------------- #
# Verificação (comum aos dois modos)
# --------------------------------------------------------------------------- #
def _post_json(url: str, dados: dict):
    validar_url_https(url)
    corpo = json.dumps(dados).encode("utf-8")
    req = urllib.request.Request(
        url, data=corpo, method="POST",
        headers={"User-Agent": USER_AGENT, "Accept": "application/json",
                 "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:  # nosec B310
        return json.load(resp)


def severidade_osv(vuln: dict) -> str | None:
    """Obtém um rótulo legível sem tentar recalcular vetores CVSS."""
    valor = vuln.get("database_specific", {}).get("severity")
    if isinstance(valor, str) and valor:
        return valor.upper()
    for afetado in vuln.get("affected", []):
        valor = afetado.get("ecosystem_specific", {}).get("severity")
        if isinstance(valor, str) and valor:
            return valor.upper()
    severidades = vuln.get("severity") or []
    if severidades:
        tipo = severidades[0].get("type")
        return tipo.replace("_", " ") if tipo else None
    return None


def fragilidades_nvd(ident: str, definida: str) -> list[Fragilidade]:
    """Consulta o NVD com um CPE explícito do produto e da versão instalada."""
    modelo = CPE_NVD.get(ident)
    if not modelo:
        raise KeyError(f"produto {ident!r} sem mapeamento CPE")
    cpe = modelo.format(versao=definida)
    dados = buscar_json(f"{URL_NVD}?{urllib.parse.urlencode({'cpeName': cpe})}")
    fragilidades = []
    for item in dados.get("vulnerabilities", []):
        cve = item.get("cve", {})
        partes_produto = cpe.split(":")[3:5]
        correspondencias = [m for config in cve.get("configurations", [])
                             for node in config.get("nodes", [])
                             for m in node.get("cpeMatch", [])]
        if not any(m.get("vulnerable") is True
                   and m.get("criteria", "").split(":")[3:5] == partes_produto
                   for m in correspondencias):
            continue
        descricoes = cve.get("descriptions", [])
        resumo = next((d.get("value") for d in descricoes if d.get("lang") == "en"),
                      "sem resumo disponível")
        metrica = None
        for chave in ("cvssMetricV40", "cvssMetricV31", "cvssMetricV30", "cvssMetricV2"):
            if cve.get("metrics", {}).get(chave):
                metrica = cve["metrics"][chave][0].get("cvssData", {})
                break
        cwes = sorted({d.get("value") for w in cve.get("weaknesses", [])
                       for d in w.get("description", []) if d.get("value", "").startswith("CWE-")})
        ident_cve = cve.get("id", "CVE sem identificador")
        fragilidades.append(Fragilidade(
            ident=ident_cve, resumo=resumo,
            severidade=metrica.get("baseSeverity") if metrica else None,
            cvss=metrica.get("baseScore") if metrica else None,
            cwes=cwes, fonte="NVD",
            url=f"https://nvd.nist.gov/vuln/detail/{ident_cve}",
        ))
    return fragilidades


def consultar_fragilidades(pacote: dict, resultado: Resultado) -> None:
    """Consulta OSV para pacotes e NVD/CPE para ferramentas de desenvolvimento."""
    fonte = pacote["fonte"]
    ecossistema = ECOSSISTEMAS_OSV.get(fonte)
    definida = str(pacote["definida"]).strip().lstrip("vV")
    if not re.fullmatch(r"\d+(?:\.\d+)+", definida):
        resultado.log_fragilidades = "não verificada: informe a versão completa"
        return
    try:
        if ecossistema:
            dados = _post_json(URL_OSV, {
                "version": definida,
                "package": {"name": pacote["id"], "ecosystem": ecossistema},
            })
            resultado.fragilidades = [Fragilidade(
                ident=v.get("id", "OSV sem identificador"),
                resumo=v.get("summary") or "sem resumo disponível",
                severidade=severidade_osv(v), fonte="OSV",
                url=f"https://osv.dev/vulnerability/{v.get('id', '')}",
            ) for v in dados.get("vulns", [])]
            fonte_log = "OSV"
        elif pacote["id"] in CPE_NVD:
            resultado.fragilidades = fragilidades_nvd(pacote["id"], definida)
            fonte_log = "NVD/CPE"
        else:
            resultado.log_fragilidades = "não verificável: produto sem mapeamento OSV ou CPE"
            return
        if resultado.fragilidades:
            resultado.log_fragilidades = (
                f"{len(resultado.fragilidades)} vulnerabilidade(s) encontrada(s) no {fonte_log}"
            )
        else:
            resultado.log_fragilidades = (
                f"nenhuma vulnerabilidade conhecida encontrada no {fonte_log}; "
                "isso não garante ausência de falhas"
            )
    except (urllib.error.URLError, TimeoutError, OSError, ValueError, KeyError) as e:
        resultado.log_fragilidades = f"consulta indisponível: {e}"


def verificar(pacotes: list[dict], hoje: dt.date) -> list[Resultado]:
    """Consulta as fontes (em paralelo) e avalia cada pacote {nome, fonte, id, definida}."""
    def consultar(chave: tuple[str, str]):
        fonte, ident = chave
        if fonte not in BUSCADORES:
            return f"fonte desconhecida: {fonte!r} (use endoflife, pypi ou npm)"
        try:
            return BUSCADORES[fonte](ident)
        except (urllib.error.URLError, TimeoutError, OSError, ValueError, KeyError) as e:
            return f"FONTE INDISPONÍVEL ({FONTES.get(fonte, fonte)}): {e}"

    chaves = list(dict.fromkeys((p["fonte"], p["id"]) for p in pacotes))
    with ThreadPoolExecutor(max_workers=8) as ex:
        dados = dict(zip(chaves, ex.map(consultar, chaves)))

    resultados = []
    for pac in pacotes:
        obtido = dados[(pac["fonte"], pac["id"])]
        if isinstance(obtido, str):  # mensagem de erro
            resultados.append(Resultado(nome=pac["nome"], fonte=FONTES.get(pac["fonte"], pac["fonte"]),
                                        definida=versao(str(pac["definida"])),
                                        alertas=[(AVISO, obtido)]))
        else:
            resultados.append(avaliar(pac["nome"], pac["fonte"], str(pac["definida"]), obtido, hoje))
    with ThreadPoolExecutor(max_workers=4) as ex:
        list(ex.map(lambda par: consultar_fragilidades(*par), zip(pacotes, resultados)))
    return resultados


# --------------------------------------------------------------------------- #
# Modo interativo: lista de pacotes para selecionar
# --------------------------------------------------------------------------- #
# Seleção dos pacotes mais usados. Aqui ficam só os identificadores e o grupo
# em que aparecem na tela: nome, existência e versões são buscados online
# (endoflife.date, PyPI, npm) a cada execução, para nada ficar desatualizado.
# (grupo, fonte, id, palavras extras para a pesquisa)
CATALOGO = [
    ("Linguagens e plataformas", "endoflife", "python", ""),
    ("Linguagens e plataformas", "endoflife", "nodejs", ""),
    ("Linguagens e plataformas", "endoflife", "eclipse-temurin", "java openjdk jdk"),
    ("Linguagens e plataformas", "endoflife", "dotnet", "net csharp"),
    ("Linguagens e plataformas", "endoflife", "php", ""),
    ("Linguagens e plataformas", "endoflife", "go", ""),
    ("Linguagens e plataformas", "endoflife", "ruby", ""),
    ("Linguagens e plataformas", "endoflife", "rust", ""),
    ("Linguagens e plataformas", "endoflife", "kotlin", ""),
    ("Linguagens e plataformas", "npm", "typescript", "ts"),
    ("Bancos de dados", "endoflife", "postgresql", "postgres"),
    ("Bancos de dados", "endoflife", "mysql", ""),
    ("Bancos de dados", "endoflife", "mariadb", ""),
    ("Bancos de dados", "endoflife", "mongodb", ""),
    ("Bancos de dados", "endoflife", "redis", ""),
    ("Bancos de dados", "endoflife", "sqlite", ""),
    ("Bancos de dados", "endoflife", "elasticsearch", ""),
    ("Servidores e infraestrutura", "endoflife", "nginx", ""),
    ("Servidores e infraestrutura", "endoflife", "apache-http-server", ""),
    ("Servidores e infraestrutura", "endoflife", "docker-engine", ""),
    ("Servidores e infraestrutura", "endoflife", "kubernetes", "k8s"),
    ("Servidores e infraestrutura", "endoflife", "git", ""),
    ("Sistemas operacionais", "endoflife", "ubuntu", ""),
    ("Sistemas operacionais", "endoflife", "debian", ""),
    ("Sistemas operacionais", "endoflife", "rhel", ""),
    ("Frameworks", "endoflife", "django", ""),
    ("Frameworks", "pypi", "fastapi", ""),
    ("Frameworks", "pypi", "flask", ""),
    ("Frameworks", "endoflife", "spring-boot", ""),
    ("Frameworks", "endoflife", "laravel", ""),
    ("Frameworks", "endoflife", "symfony", ""),
    ("Frameworks", "endoflife", "rails", ""),
    ("Frameworks", "endoflife", "react", ""),
    ("Frameworks", "endoflife", "angular", ""),
    ("Frameworks", "endoflife", "vue", ""),
    ("Frameworks", "endoflife", "nextjs", ""),
    ("Frameworks", "endoflife", "express", ""),
]

ERROS_REDE = (urllib.error.URLError, TimeoutError, OSError, ValueError, KeyError)


CATEGORIAS_EOL = {
    "lang": "Linguagens e plataformas", "database": "Bancos de dados",
    "framework": "Frameworks", "os": "Sistemas operacionais",
    "server-app": "Servidores e infraestrutura", "app": "Aplicativos",
    "service": "Serviços", "device": "Dispositivos", "standard": "Padrões",
}


@dataclass
class Item:
    """Um pacote que pode ser escolhido na biblioteca ou na pesquisa."""
    nome: str
    fonte: str
    ident: str
    categoria: str
    popular: bool = False
    apelidos: str = ""

    @property
    def busca(self) -> str:
        return normalizar(f"{self.nome} {self.ident} {self.apelidos}")


def normalizar(texto: str) -> str:
    """Minúsculas e sem acentos, para a pesquisa ignorar 'é' x 'e'."""
    return "".join(c for c in unicodedata.normalize("NFKD", texto.lower())
                   if not unicodedata.combining(c))


TIPO_REGISTRO = {"pypi": "Biblioteca Python", "npm": "Biblioteca JavaScript"}


def nome_no_registro(fonte: str, nome: str) -> str | None:
    """Nome oficial do pacote no PyPI/npm, ou None se não existir (consulta online)."""
    try:
        slug = codificar_identificador(nome, permitir_escopo=(fonte == "npm"))
        url = {"pypi": f"https://pypi.org/pypi/{slug}/json",
               "npm": f"https://registry.npmjs.org/{slug}/latest"}[fonte]
        dados = buscar_json(url)
    except (*ERROS_REDE, ValueError):
        return None
    return (dados.get("info", {}).get("name") if fonte == "pypi" else dados.get("name")) or nome


def carregar_dados_online() -> tuple[list[Item], list[Item]]:
    """Monta a biblioteca e a lista de pesquisa com dados buscados online agora.

    Retorna (biblioteca, pesquisa). Itens que não existirem mais na fonte são omitidos.
    """
    with ThreadPoolExecutor(max_workers=8) as ex:
        f_produtos = ex.submit(buscar_json, "https://endoflife.date/api/v1/products/")
        f_registro = {(f, i): ex.submit(nome_no_registro, f, i)
                      for _g, f, i, _p in CATALOGO if f != "endoflife"}
        try:
            produtos = {p["name"]: p for p in f_produtos.result()["result"]}
        except ERROS_REDE:
            produtos = {}
        nomes_registro = {k: f.result() for k, f in f_registro.items()}

    bib = []
    for grupo, fonte, ident, palavras in CATALOGO:
        if fonte == "endoflife":
            p = produtos.get(ident)
            if not p:
                continue
            nome = p.get("label") or ident
            apelidos = " ".join(p.get("aliases") or []) + " " + palavras
        else:
            nome = nomes_registro.get((fonte, ident))
            if not nome:
                continue
            apelidos = palavras
        bib.append(Item(nome, fonte, ident, grupo, popular=True, apelidos=apelidos))

    pesquisa = bib + [Item(p.get("label") or p["name"], "endoflife", p["name"],
                           CATEGORIAS_EOL.get(p.get("category"), "Outros"),
                           apelidos=" ".join(p.get("aliases") or []))
                      for p in produtos.values()]
    return bib, pesquisa


def pesquisar(consulta: str, itens: list[Item]) -> list[Item]:
    """Pesquisa na biblioteca e no endoflife.date. Sem resultado, tenta PyPI e npm.

    Também aceita 'pypi:nome' ou 'npm:nome' para ir direto ao registro.
    """
    consulta = consulta.strip()
    m = re.fullmatch(r"(pypi|npm)\s*:\s*(\S+)", consulta, re.IGNORECASE)
    if m:
        fonte, nome = m.group(1).lower(), m.group(2)
        oficial = nome_no_registro(fonte, nome)
        return [Item(oficial, fonte, nome, TIPO_REGISTRO[fonte])] if oficial else []

    termos = normalizar(consulta).split()
    vistos, achados = set(), []
    for i in itens:
        if (i.fonte, i.ident) in vistos:
            continue
        if all(t in i.busca for t in termos):
            vistos.add((i.fonte, i.ident))
            achados.append(i)
    # Começa com o termo digitado primeiro; depois os mais usados; depois ordem alfabética
    achados.sort(key=lambda i: (not normalizar(i.nome).startswith(termos[0]) if termos else 0,
                                not i.popular, normalizar(i.nome)))
    if not achados and len(termos) == 1:
        with ThreadPoolExecutor(max_workers=2) as ex:
            oficial = dict(zip(("pypi", "npm"),
                               ex.map(lambda f: nome_no_registro(f, consulta), ("pypi", "npm"))))
        achados = [Item(oficial[f], f, consulta, TIPO_REGISTRO[f]) for f in ("pypi", "npm") if oficial[f]]
    return achados


# --------------------------- telas do modo interativo ----------------------- #
def perguntar(msg: str) -> str:
    try:
        return input(msg)
    except EOFError:
        raise KeyboardInterrupt


def escolher_numero(msg: str, total: int) -> int | None:
    """Pede um número de 1 a total. Enter (vazio) retorna None."""
    while True:
        texto = perguntar(msg).strip()
        if not texto:
            return None
        if texto.isdigit() and 1 <= int(texto) <= total:
            return int(texto)
        print(colorir(f"  Digite um número de 1 a {total}, ou Enter para voltar.", CRITICO))


def tela_biblioteca(itens: list[Item]) -> Item | None:
    print(colorir("\nBiblioteca: pacotes mais usados", INFO))
    categoria, linha = None, []

    def despejar():
        if linha:
            largura = max(len(x) for x in linha) + 2
            for k in range(0, len(linha), 3):
                print("  " + "".join(x.ljust(largura) for x in linha[k:k + 3]).rstrip())

    for n, item in enumerate(itens, 1):
        if item.categoria != categoria:
            despejar()
            linha, categoria = [], item.categoria
            print(f"\n {colorir(categoria, AVISO)}")
        linha.append(f"{n:>2}) {item.nome}")
    despejar()
    n = escolher_numero("\nNúmero do pacote (Enter = voltar): ", len(itens))
    return itens[n - 1] if n else None


def tela_pesquisa(itens: list[Item]) -> Item | None:
    while True:
        consulta = perguntar("\nDigite o nome do pacote (Enter = voltar; "
                             "pypi:nome ou npm:nome para bibliotecas): ").strip()
        if not consulta:
            return None
        print("Pesquisando...")
        achados = pesquisar(consulta, itens)
        if not achados:
            print(colorir(f"  Nenhum pacote encontrado para {consulta!r}. Tente outro nome.", AVISO))
            continue
        mostrados = achados[:15]
        print(f"\n{len(achados)} resultado(s)" + (" — mostrando os 15 primeiros" if len(achados) > 15 else "") + ":")
        for n, i in enumerate(mostrados, 1):
            estrela = " ★" if i.popular else ""
            print(f"  {n:>2}) {i.nome}{estrela}  {colorir(f'[{i.categoria} · {FONTES[i.fonte]}]', INFO)}")
        n = escolher_numero("\nNúmero do pacote (Enter = nova pesquisa): ", len(mostrados))
        if n:
            return mostrados[n - 1]


def tela_inicio(pacotes: list[dict]) -> str:
    print(colorir("\n=== Verificador de versões ===", INFO))
    if pacotes:
        print("Na lista: " + ", ".join(f"{p['nome']} {p['definida']}" for p in pacotes))
    print("Como deseja escolher o pacote?")
    print("  1) Consultar a biblioteca (pacotes mais usados)")
    print("  2) Pesquisar diretamente")
    print("  3) Verificar ferramentas de desenvolvimento instaladas")
    validas = ["1", "2", "3", "q"]
    if pacotes:
        print(f"  4) Seguir para a verificação ({len(pacotes)} na lista)")
        validas.insert(3, "4")
    print("  q) Sair")
    while True:
        op = perguntar("> ").strip().lower()
        if op in validas:
            return op
        print(colorir(f"  Opção inválida. Digite {', '.join(validas[:-1])} ou q.", CRITICO))


def confirmar(msg: str, padrao: bool = True) -> bool:
    sufixo = " [S/n]: " if padrao else " [s/N]: "
    while True:
        r = normalizar(perguntar(msg + sufixo).strip())
        if not r:
            return padrao
        if r in ("s", "sim", "y"):
            return True
        if r in ("n", "nao"):
            return False
        print(colorir("  Responda s (sim) ou n (não).", CRITICO))


def mostrar_versoes_online(item: Item, ciclos: list[Ciclo]) -> tuple[int, ...] | None:
    """Mostra as versões com suporte (consultadas agora) e retorna a mais recente."""
    ordenados = sorted(ciclos, key=lambda c: c.nome, reverse=True)
    suportados = [c for c in ordenados if not c.eol] or ordenados[:1]
    if not suportados:
        return None
    lts = [c for c in suportados if c.lts]
    alvo = lts[0] if lts else suportados[0]
    if item.fonte == "endoflife":
        partes = [f"{fmt(c.nome)} ({fmt(c.ultima)}{', LTS' if c.lts else ''})" for c in suportados[:6]]
        extra = f" e mais {len(suportados) - 6}" if len(suportados) > 6 else ""
        print(f"  Versões com suporte agora: {', '.join(partes)}{extra}")
    print(f"  Mais recente{' LTS' if lts else ''}: {colorir(fmt(alvo.ultima or alvo.nome), OK)}"
          f"   (consulta online: {dt.datetime.now().strftime('%d/%m/%Y %H:%M')})")
    return alvo.ultima or alvo.nome


def pedir_versao(item: Item, exemplo: str) -> str | None:
    while True:
        v = perguntar(f"Versão em uso de {item.nome} (ex.: {exemplo}; Enter = cancelar): ").strip().lstrip("vV")
        if not v:
            return None
        if re.fullmatch(r"\d+(\.\d+)*", v):
            return v
        print(colorir(f"  Versão inválida. Use números separados por ponto, ex.: {exemplo}", CRITICO))


def tela_lista(pacotes: list[dict]) -> str:
    print(colorir("\nLista para verificação:", INFO))
    for n, p in enumerate(pacotes, 1):
        print(f"  {n}) {p['nome']} {p['definida']}")
    print("\n  1) Adicionar mais um pacote")
    print("  2) Seguir para a verificação")
    print("  3) Remover um pacote da lista")
    print("  q) Cancelar")
    while True:
        op = perguntar("> ").strip().lower()
        if op in ("1", "2", "3", "q"):
            return op
        print(colorir("  Opção inválida. Digite 1, 2, 3 ou q.", CRITICO))


FORMULAS_BREW = {
    "python": "python", "postgresql": "postgresql", "nodejs": "node", "npm": "npm",
    "git": "git", "docker-engine": "docker", "go": "go", "php": "php", "ruby": "ruby",
    "rust": "rust", "dotnet": "dotnet",
}
PACOTES_APT = {
    "python": ["python3"], "postgresql": ["postgresql", "postgresql-{maior}",
                                                  "postgresql-client-{maior}"],
    "nodejs": ["nodejs"], "npm": ["npm"], "git": ["git"],
    "docker-engine": ["docker-ce", "docker.io"], "go": ["golang-go"],
    "php": ["php"], "ruby": ["ruby"], "rust": ["rustc"],
    "dotnet": ["dotnet-sdk-{maior}.0"],
}
IDS_WINGET = {
    "python": "Python.Python.3", "postgresql": "PostgreSQL.PostgreSQL",
    "nodejs": "OpenJS.NodeJS.LTS", "git": "Git.Git", "docker-engine": "Docker.DockerDesktop",
    "go": "GoLang.Go", "php": "PHP.PHP", "ruby": "RubyInstallerTeam.RubyWithDevKit",
    "rust": "Rustlang.Rustup", "dotnet": "Microsoft.DotNet.SDK.8",
}


def comando_atualizacao(pacote: dict) -> list[str] | None:
    """Monta um comando seguro para o gerenciador detectado, sem executá-lo."""
    ident = pacote["id"]
    if shutil.which("brew") and ident in FORMULAS_BREW:
        return ["brew", "upgrade", FORMULAS_BREW[ident]]
    if os.name == "nt" and shutil.which("winget") and ident in IDS_WINGET:
        return ["winget", "upgrade", "--id", IDS_WINGET[ident], "--exact"]
    if shutil.which("apt-get") and shutil.which("dpkg-query") and ident in PACOTES_APT:
        maior = str(pacote.get("definida", "")).split(".")[0]
        candidatos = [nome.format(maior=maior) for nome in PACOTES_APT[ident]]
        proc = subprocess.run(
            ["dpkg-query", "-W", "-f=${binary:Package}\n", *candidatos],
            capture_output=True, text=True,
            encoding="utf-8", errors="replace", check=False,
        )
        instalados = [linha.strip() for linha in proc.stdout.splitlines() if linha.strip()]
        if instalados:
            prefixo = ["sudo"] if shutil.which("sudo") else []
            return [*prefixo, "apt-get", "install", "--only-upgrade", *instalados]
    if ident == "npm" and shutil.which("npm"):
        return [shutil.which("npm") or "npm", "install", "-g", "npm@latest"]
    return None


def oferecer_atualizacoes(pacotes: list[dict], resultados: list[Resultado]) -> None:
    """Permite selecionar ferramentas desatualizadas e confirmar cada atualização."""
    candidatos = []
    for pacote, resultado in zip(pacotes, resultados):
        atrasado = (resultado.definida and resultado.mais_recente
                    and comparar(resultado.definida, resultado.mais_recente) < 0)
        comando = comando_atualizacao(pacote) if atrasado else None
        if comando:
            candidatos.append((pacote, resultado, comando))
    if not candidatos:
        print("\nNenhuma atualização gerenciável automaticamente foi encontrada.")
        return
    print(colorir("\nAtualizações disponíveis pelo gerenciador do sistema:", INFO))
    for n, (pacote, resultado, _comando) in enumerate(candidatos, 1):
        print(f"  {n}) {pacote['nome']}: {fmt(resultado.definida)} → "
              f"{fmt(resultado.mais_recente)}")
    texto = perguntar("Números separados por vírgula, ou 't' para todas (Enter = cancelar): ").strip()
    if not texto:
        return
    try:
        indices = (list(range(1, len(candidatos) + 1)) if texto.lower() == "t"
                   else sorted({int(x.strip()) for x in texto.split(",")}))
        if not indices or indices[0] < 1 or indices[-1] > len(candidatos):
            raise ValueError
    except ValueError:
        print(colorir("Seleção inválida; nenhuma atualização executada.", CRITICO))
        return
    escolhidos = [candidatos[i - 1] for i in indices]
    print("\nComandos que serão executados:")
    for pacote, _resultado, comando in escolhidos:
        print(f"  {pacote['nome']}: {' '.join(comando)}")
    if not confirmar("Executar essas atualizações?", padrao=False):
        return
    for pacote, _resultado, comando in escolhidos:
        print(f"\nAtualizando {pacote['nome']}...")
        proc = subprocess.run(comando, check=False)
        if proc.returncode:
            print(colorir(f"Falha ao atualizar {pacote['nome']} (código {proc.returncode}).", CRITICO))


def executar_verificacao(pacotes: list[dict], instalados: bool = False,
                         avisos: list[str] | None = None) -> int:
    print("\nConsultando versões mais recentes...\n")
    agora = dt.datetime.now()
    resultados = verificar(pacotes, agora.date())
    imprimir_tabela(resultados, agora.strftime("%d/%m/%Y %H:%M"),
                    "Instalada" if instalados else "Definida")
    for aviso in avisos or []:
        print(f"\n[AVISO] {aviso}")
    if instalados and confirmar("\nDeseja selecionar ferramentas para atualizar?", padrao=False):
        oferecer_atualizacoes(pacotes, resultados)
    return max((r.nivel for r in resultados), default=OK)


def modo_interativo() -> int:
    pior_geral = OK
    pacotes: list[dict] = []
    itens_biblioteca: list[Item] | None = None
    itens_pesquisa: list[Item] | None = None

    while True:
        # 1) Biblioteca, pesquisa, pacotes instalados ou lista montada
        op = tela_inicio(pacotes)
        if op == "q":
            return pior_geral
        if op == "3":
            print("\nDescobrindo ferramentas de desenvolvimento instaladas...")
            instalados, avisos = descobrir_pacotes_instalados()
            if not instalados:
                print(colorir("Nenhum pacote compatível foi encontrado.", AVISO))
                for aviso in avisos:
                    print(colorir(f"  {aviso}", AVISO))
            else:
                print(f"Encontrados {len(instalados)} pacote(s).")
                pior_geral = max(
                    pior_geral,
                    executar_verificacao(instalados, instalados=True, avisos=avisos),
                )
            if not confirmar("\nFazer outra verificação?", padrao=False):
                return pior_geral
            continue
        if op == "4":
            pior_geral = max(pior_geral, executar_verificacao(pacotes))
            pacotes = []
            if not confirmar("\nFazer outra verificação?", padrao=False):
                return pior_geral
            continue
        if itens_pesquisa is None:
            print("Carregando dados online (endoflife.date, PyPI, npm)...")
            itens_biblioteca, itens_pesquisa = carregar_dados_online()
            if not itens_pesquisa:
                print(colorir("Sem conexão com as fontes online. Verifique a internet e tente de novo.",
                              CRITICO))
                itens_biblioteca = itens_pesquisa = None
                continue
        if op == "1":
            item = tela_biblioteca(itens_biblioteca or [])
        else:
            item = tela_pesquisa(itens_pesquisa or [])
        if not item:
            continue

        # 2) Mostrar as versões atuais (online), confirmar o pacote e informar a versão
        print(f"\nPacote selecionado: {colorir(item.nome, OK)}  "
              f"[{item.categoria} · fonte: {FONTES[item.fonte]}]")
        try:
            ciclos = BUSCADORES[item.fonte](item.ident)
        except ERROS_REDE as e:
            print(colorir(f"  Não foi possível consultar {FONTES[item.fonte]} agora: {e}", CRITICO))
            continue
        recente = mostrar_versoes_online(item, ciclos)
        if not confirmar("É este o pacote?"):
            continue
        v = pedir_versao(item, fmt(recente) if recente else "1.2")
        if not v:
            continue
        pacotes = [p for p in pacotes if (p["fonte"], p["id"]) != (item.fonte, item.ident)]
        pacotes.append({"nome": item.nome, "fonte": item.fonte, "id": item.ident, "definida": v})

        # 3) Adicionar mais ou seguir
        while True:
            op = tela_lista(pacotes)
            if op == "3":
                n = escolher_numero("Número do pacote a remover (Enter = voltar): ", len(pacotes))
                if n:
                    pacotes.pop(n - 1)
                if not pacotes:
                    break
                continue
            break
        if op == "q":
            return pior_geral
        if op == "1" or not pacotes:
            continue

        # 4) Verificação
        pior_geral = max(pior_geral, executar_verificacao(pacotes))
        pacotes = []
        if not confirmar("\nFazer outra verificação?", padrao=False):
            return pior_geral


# --------------------------------------------------------------------------- #
# Principal
# --------------------------------------------------------------------------- #
def codigo_saida(pior: int) -> int:
    return 2 if pior == CRITICO else 1 if pior == AVISO else 0


def serializar_resultados(resultados: list[Resultado], data_base: str,
                          modo: str, avisos_descoberta: list[str] | None = None) -> dict:
    """Monta a estrutura padronizada para exportação JSON (CLI e GUI)."""
    return {
        "versao_ferramenta": VERSAO,
        "data_base": data_base,
        "modo": modo,
        "avisos_descoberta": list(avisos_descoberta or []),
        "pacotes": [{
            "nome": r.nome, "fonte": r.fonte, "definida": fmt(r.definida),
            "mais_recente": fmt(r.mais_recente) if r.mais_recente else None,
            "lts": r.lts,
            "status": ROTULO[r.nivel],
            "alertas": [{"nivel": ROTULO[n], "mensagem": m} for n, m in r.alertas],
            "fragilidades": [{
                "id": v.ident, "resumo": v.resumo, "severidade": v.severidade,
                "cvss": v.cvss, "cwes": v.cwes, "fonte": v.fonte, "url": v.url,
            } for v in r.fragilidades],
            "log_fragilidades": r.log_fragilidades,
        } for r in resultados],
    }


def main(argv: list[str] | None = None) -> int:
    saida_utf8()
    p = argparse.ArgumentParser(
        description="Compara a versão informada com a mais recente (LTS quando houver). "
                    "Sem opções, abre a lista interativa de pacotes.")
    p.add_argument("--version", action="version", version=f"%(prog)s {VERSAO}")
    p.add_argument("--gui", action="store_true",
                   help="abre a interface desktop nativa (sem navegador)")
    p.add_argument("-a", "--arquivo", action="store_true",
                   help="usa a lista do arquivo versoes.toml em vez da seleção interativa")
    p.add_argument("-c", "--config", default=None,
                   help="usa outro arquivo de configuração (implica --arquivo)")
    p.add_argument("-i", "--instalados", action="store_true",
                   help="verifica linguagens, bancos e ferramentas de desenvolvimento instaladas")
    p.add_argument("--json", action="store_true",
                   help="saída em JSON (usa --arquivo, salvo com --instalados)")
    args = p.parse_args(argv)

    if args.gui:
        from verificador_gui import iniciar_gui
        return iniciar_gui()

    if args.instalados and (args.arquivo or args.config):
        p.error("--instalados não pode ser combinado com --arquivo ou --config")

    interativo = not (args.arquivo or args.config or args.json or args.instalados) and sys.stdin.isatty()
    if interativo:
        try:
            return codigo_saida(modo_interativo())
        except KeyboardInterrupt:
            print("\nSaindo.")
            return 0

    avisos_descoberta: list[str] = []
    if args.instalados:
        pacotes, avisos_descoberta = descobrir_pacotes_instalados()
    else:
        config = args.config or str(caminho_recurso("versoes.toml"))
        with open(config, "rb") as f:
            pacotes = tomllib.load(f).get("pacote", [])

    agora = dt.datetime.now()
    data_base = agora.strftime("%d/%m/%Y %H:%M")
    resultados = verificar(pacotes, agora.date())

    if args.json:
        print(json.dumps(
            serializar_resultados(
                resultados, data_base,
                "instalados" if args.instalados else "arquivo",
                avisos_descoberta,
            ),
            ensure_ascii=False, indent=2,
        ))
    else:
        imprimir_tabela(resultados, data_base, "Instalada" if args.instalados else "Definida")
        for aviso in avisos_descoberta:
            print(f"\n[AVISO] {aviso}")
    anotar_github(resultados, data_base)

    return codigo_saida(max((r.nivel for r in resultados), default=OK))


if __name__ == "__main__":
    sys.exit(main())
