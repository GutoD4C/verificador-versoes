#!/usr/bin/env python3
"""Verificador de versões de pacotes.

Para cada pacote do arquivo de configuração (versoes.toml), compara:
  - a versão DEFINIDA (a que o projeto adota);
  - a versão INSTALADA nesta máquina (obtida executando um comando);
  - a versão MAIS RECENTE publicada (endoflife.date, PyPI ou npm).

Emite alertas de incompatibilidade, fim de suporte (EOL) e atualização disponível.

Códigos de saída:
  0 = tudo OK
  1 = há avisos (atualização disponível, não instalado, fonte indisponível)
  2 = há incompatibilidade ou versão sem suporte (EOL)

Requer apenas Python 3.11+ (biblioteca padrão).
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import subprocess
import sys
import tomllib
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path

USER_AGENT = "verificador-versoes/1.0"
TIMEOUT = 15  # segundos por consulta
DIAS_AVISO_EOL = 180  # avisa quando o fim do suporte estiver a menos disso

# Níveis de alerta (quanto maior, mais grave)
OK, INFO, AVISO, CRITICO = 0, 1, 2, 3
ROTULO = {OK: "OK", INFO: "INFO", AVISO: "AVISO", CRITICO: "CRÍTICO"}
COR = {OK: "\033[32m", INFO: "\033[36m", AVISO: "\033[33m", CRITICO: "\033[31m"}
FIM_COR = "\033[0m"

FONTES = {"endoflife": "endoflife.date", "pypi": "PyPI", "npm": "npm"}


# --------------------------------------------------------------------------- #
# Versões
# --------------------------------------------------------------------------- #
_RE_VERSAO = re.compile(r"\d+(?:\.\d+)*")


def versao(texto: str | None) -> tuple[int, ...] | None:
    """Extrai a primeira versão numérica de um texto.

    'psql (PostgreSQL) 16.15 (Ubuntu ...)' -> (16, 15); 'v24.1.0' -> (24, 1, 0)
    """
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
def buscar_json(url: str):
    req = urllib.request.Request(
        url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"}
    )
    with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
        return json.load(resp)


def ciclos_endoflife(produto: str) -> list[Ciclo]:
    dados = buscar_json(f"https://endoflife.date/api/v1/products/{produto}/")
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
    dados = buscar_json(f"https://pypi.org/pypi/{pacote}/json")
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
    dados = buscar_json(f"https://registry.npmjs.org/{pacote}/latest")
    v = versao(dados.get("version"))
    return [Ciclo(nome=v[:1], ultima=v)] if v else []


BUSCADORES = {"endoflife": ciclos_endoflife, "pypi": ciclos_pypi, "npm": ciclos_npm}


# --------------------------------------------------------------------------- #
# Versão instalada
# --------------------------------------------------------------------------- #
def versao_instalada(comando: list[str] | None) -> tuple[int, ...] | None:
    if not comando:
        return None
    try:
        r = subprocess.run(comando, capture_output=True, text=True, timeout=15)
    except (FileNotFoundError, PermissionError, subprocess.TimeoutExpired):
        return None
    if r.returncode != 0:
        return None
    # Alguns programas (ex.: java) escrevem a versão em stderr
    return versao(r.stdout) or versao(r.stderr)


# --------------------------------------------------------------------------- #
# Avaliação
# --------------------------------------------------------------------------- #
@dataclass
class Resultado:
    nome: str
    fonte: str
    definida: tuple[int, ...] | None
    instalada: tuple[int, ...] | None = None
    ultima_ciclo: tuple[int, ...] | None = None
    recomendada: tuple[int, ...] | None = None
    recomendada_rotulo: str = ""
    alertas: list[tuple[int, str]] = field(default_factory=list)

    @property
    def nivel(self) -> int:
        return max((n for n, _ in self.alertas), default=OK)


def avaliar(
    nome: str,
    fonte: str,
    definida_txt: str,
    ciclos: list[Ciclo],
    instalada: tuple[int, ...] | None,
    checar_instalada: bool,
    hoje: dt.date,
) -> Resultado:
    definida = versao(definida_txt)
    res = Resultado(nome=nome, fonte=FONTES.get(fonte, fonte), definida=definida, instalada=instalada)
    alerta = res.alertas.append

    if not definida:
        alerta((CRITICO, f"versão definida inválida: {definida_txt!r}"))
        return res
    if not ciclos:
        alerta((AVISO, "a fonte não retornou versões"))
        return res

    # Versão recomendada pela política: LTS mais recente; sem LTS, a estável mais recente com suporte.
    ordenados = sorted(ciclos, key=lambda c: c.nome, reverse=True)
    lts = [c for c in ordenados if c.lts and not c.eol]
    suportados = [c for c in ordenados if not c.eol] or ordenados
    alvo = lts[0] if lts else suportados[0]
    res.recomendada = alvo.ultima or alvo.nome
    res.recomendada_rotulo = "LTS" if lts else "estável"

    # 1) Versão definida x ciclo / suporte
    c_def = ciclo_de(definida, ciclos)
    if c_def is None:
        if fonte == "endoflife":
            alerta((AVISO, f"o ciclo da versão definida {fmt(definida)} não consta na fonte"))
    else:
        res.ultima_ciclo = c_def.ultima
        if c_def.eol:
            desde = f" desde {data_br(c_def.eol_data)}" if c_def.eol_data else ""
            alerta((CRITICO, f"versão definida {fmt(definida)} está SEM SUPORTE (EOL){desde}"))
        elif c_def.eol_data:
            dias = (dt.date.fromisoformat(c_def.eol_data) - hoje).days
            if 0 <= dias <= DIAS_AVISO_EOL:
                alerta((AVISO, f"suporte do ciclo {fmt(c_def.nome)} termina em "
                               f"{data_br(c_def.eol_data)} ({dias} dias)"))
        if (c_def.ultima and len(definida) > len(c_def.nome)
                and comparar(definida, c_def.ultima) < 0):
            alerta((INFO, f"correção disponível no mesmo ciclo: {fmt(c_def.ultima)}"))

    # 2) Versão definida x mais recente da política
    base = c_def.nome if c_def else definida[: len(alvo.nome)]
    if comparar(base, alvo.nome) < 0:
        alerta((AVISO, f"versão definida {fmt(definida)} está atrás da {res.recomendada_rotulo} "
                       f"mais recente ({fmt(res.recomendada)})"))

    # 3) Versão instalada x definida
    if checar_instalada:
        if instalada is None:
            alerta((AVISO, "não instalado nesta máquina (ou comando de versão não encontrado)"))
        else:
            # A granularidade segue a versão definida: "18" aceita qualquer 18.x;
            # "18.6" exige 18.6.x no mínimo; "3.14" aceita qualquer 3.14.x.
            n = len(c_def.nome) if c_def else len(definida)
            if instalada[:n] != definida[:n]:
                alerta((CRITICO, f"INCOMPATÍVEL: instalada {fmt(instalada)} não corresponde "
                                 f"à definida {fmt(definida)}"))
                c_inst = ciclo_de(instalada, ciclos)
                if c_inst and c_inst.eol:
                    alerta((CRITICO, f"a versão instalada {fmt(instalada)} está SEM SUPORTE (EOL)"))
            elif comparar(instalada, definida) < 0:
                alerta((AVISO, f"instalada {fmt(instalada)} é anterior à definida {fmt(definida)}"))
            elif c_def and c_def.ultima and comparar(instalada, c_def.ultima) < 0:
                alerta((INFO, f"correção disponível para a instalada: {fmt(c_def.ultima)}"))

    return res


def data_br(iso: str | None) -> str:
    try:
        return dt.date.fromisoformat(iso).strftime("%d/%m/%Y")
    except (TypeError, ValueError):
        return str(iso)


# --------------------------------------------------------------------------- #
# Saída
# --------------------------------------------------------------------------- #
def usar_cor() -> bool:
    return sys.stdout.isatty() and not os.environ.get("NO_COLOR")


def colorir(texto: str, nivel: int) -> str:
    return f"{COR[nivel]}{texto}{FIM_COR}" if usar_cor() else texto


def imprimir_tabela(resultados: list[Resultado], data_base: str, checar_instalada: bool) -> None:
    cab = ["Pacote", "Fonte", "Definida", "Instalada", "Última do ciclo", "Recomendada", "Status"]
    linhas = []
    for r in resultados:
        linhas.append([
            r.nome, r.fonte, fmt(r.definida),
            fmt(r.instalada) if checar_instalada else "(não verificada)",
            fmt(r.ultima_ciclo),
            f"{fmt(r.recomendada)} ({r.recomendada_rotulo})" if r.recomendada else "—",
            ROTULO[r.nivel],
        ])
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
        print("\nNenhum alerta: todas as versões estão conforme o definido.")


def anotar_github(resultados: list[Resultado], data_base: str) -> None:
    """No GitHub Actions, gera anotações (::warning/::error) e o resumo da execução."""
    if os.environ.get("GITHUB_ACTIONS") != "true":
        return
    for r in resultados:
        for n, m in r.alertas:
            if n >= AVISO:
                tipo = "error" if n == CRITICO else "warning"
                print(f"::{tipo} title={r.nome}::{m}")
    resumo = os.environ.get("GITHUB_STEP_SUMMARY")
    if resumo:
        with open(resumo, "a", encoding="utf-8") as f:
            f.write(f"## Verificação de versões\n\nData-base: {data_base} · "
                    "Fontes: endoflife.date, PyPI, npm\n\n")
            f.write("| Pacote | Definida | Instalada | Recomendada | Status |\n|---|---|---|---|---|\n")
            for r in resultados:
                f.write(f"| {r.nome} | {fmt(r.definida)} | {fmt(r.instalada)} | "
                        f"{fmt(r.recomendada)} | {ROTULO[r.nivel]} |\n")


# --------------------------------------------------------------------------- #
# Principal
# --------------------------------------------------------------------------- #
def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Verifica versões definidas, instaladas e mais recentes.")
    p.add_argument("-c", "--config", default=str(Path(__file__).with_name("versoes.toml")),
                   help="arquivo de configuração (padrão: versoes.toml ao lado do script)")
    p.add_argument("--sem-instaladas", action="store_true",
                   help="não verifica as versões instaladas (útil em CI)")
    p.add_argument("--json", action="store_true", help="saída em JSON")
    args = p.parse_args(argv)

    with open(args.config, "rb") as f:
        pacotes = tomllib.load(f).get("pacote", [])

    agora = dt.datetime.now()
    data_base = agora.strftime("%d/%m/%Y %H:%M")
    checar_instalada = not args.sem_instaladas
    cache: dict[tuple[str, str], list[Ciclo]] = {}
    resultados = []

    for pac in pacotes:
        nome, fonte, ident = pac["nome"], pac["fonte"], pac["id"]
        erro = None
        if fonte not in BUSCADORES:
            erro = f"fonte desconhecida: {fonte!r} (use endoflife, pypi ou npm)"
            ciclos = []
        elif (fonte, ident) in cache:
            ciclos = cache[(fonte, ident)]
        else:
            try:
                ciclos = cache[(fonte, ident)] = BUSCADORES[fonte](ident)
            except (urllib.error.URLError, TimeoutError, OSError, ValueError, KeyError) as e:
                ciclos, erro = [], f"FONTE INDISPONÍVEL ({FONTES.get(fonte, fonte)}): {e}"

        instalada = versao_instalada(pac.get("comando")) if checar_instalada else None
        res = avaliar(nome, fonte, str(pac["definida"]), ciclos if not erro else [],
                      instalada, checar_instalada, agora.date())
        if erro:
            res.alertas = [(AVISO, erro)] + [a for a in res.alertas if "não retornou" not in a[1]]
        resultados.append(res)

    if args.json:
        print(json.dumps({
            "data_base": data_base,
            "pacotes": [{
                "nome": r.nome, "fonte": r.fonte, "definida": fmt(r.definida),
                "instalada": fmt(r.instalada) if checar_instalada else None,
                "ultima_do_ciclo": fmt(r.ultima_ciclo), "recomendada": fmt(r.recomendada),
                "status": ROTULO[r.nivel],
                "alertas": [{"nivel": ROTULO[n], "mensagem": m} for n, m in r.alertas],
            } for r in resultados],
        }, ensure_ascii=False, indent=2))
    else:
        imprimir_tabela(resultados, data_base, checar_instalada)
    anotar_github(resultados, data_base)

    pior = max((r.nivel for r in resultados), default=OK)
    return 2 if pior == CRITICO else 1 if pior == AVISO else 0


if __name__ == "__main__":
    sys.exit(main())
