#!/usr/bin/env python3
"""Interface desktop nativa (Tkinter/ttk, sem navegador) do Verificador de Versões.

Pode ser executada diretamente (`python3 verificador_gui.py`), pela CLI
(`verificar-versoes --gui`) ou empacotada como executável Windows
(`VerificadorDeVersoes.exe`) via PyInstaller.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import re
import subprocess
import sys
import threading
import tomllib
from pathlib import Path

from verificar_versoes import (
    AVISO,
    BUSCADORES,
    CATALOGO,
    CRITICO,
    ERROS_REDE,
    FONTES,
    OK,
    ROTULO,
    VERSAO,
    Ciclo,
    Item,
    Resultado,
    caminho_recurso,
    carregar_dados_online,
    comando_atualizacao,
    comparar,
    descobrir_pacotes_instalados,
    fmt,
    normalizar,
    pesquisar,
    rotulo_recente,
    serializar_resultados,
    verificar,
)

CATEGORIA_TODAS = "Todas as categorias"

# Paleta escura inspirada no padrão Guardião de Rede
CORES = {
    "bg": "#0b1220",
    "painel": "#131c31",
    "card": "#18243d",
    "borda": "#263554",
    "texto": "#f8fafc",
    "texto_sec": "#94a3b8",
    "destaque": "#22d3ee",
    "destaque_hover": "#06b6d4",
    "ok": "#10b981",
    "ok_bg": "#0b2e24",
    "aviso": "#f59e0b",
    "aviso_bg": "#33250b",
    "critico": "#ef4444",
    "critico_bg": "#381219",
    "input_bg": "#0f172a",
    "selecao": "#1d4ed8",
}


# --------------------------------------------------------------------------- #
# Helpers puros (testáveis offline sem Tk / display)
# --------------------------------------------------------------------------- #
def catalogo_offline_padrao() -> list[Item]:
    """Cria lista inicial de pacotes a partir do CATALOGO antes da carga online."""
    itens: list[Item] = []
    for grupo, fonte, ident, apelidos in CATALOGO:
        nome_legivel = ident.replace("-", " ").title()
        mapeamento = {
            "python": "Python",
            "nodejs": "Node.js",
            "eclipse-temurin": "Eclipse Temurin (Java)",
            "dotnet": ".NET",
            "php": "PHP",
            "go": "Go",
            "ruby": "Ruby",
            "rust": "Rust",
            "kotlin": "Kotlin",
            "typescript": "TypeScript",
            "postgresql": "PostgreSQL",
            "mysql": "MySQL",
            "mariadb": "MariaDB",
            "mongodb": "MongoDB",
            "redis": "Redis",
            "sqlite": "SQLite",
            "elasticsearch": "Elasticsearch",
            "nginx": "NGINX",
            "apache-http-server": "Apache HTTP Server",
            "docker-engine": "Docker Engine",
            "kubernetes": "Kubernetes",
            "git": "Git",
            "ubuntu": "Ubuntu",
            "debian": "Debian",
            "rhel": "Red Hat Enterprise Linux",
            "django": "Django",
            "fastapi": "FastAPI",
            "flask": "Flask",
            "spring-boot": "Spring Boot",
            "laravel": "Laravel",
            "symfony": "Symfony",
            "rails": "Ruby on Rails",
            "react": "React",
            "angular": "Angular",
            "vue": "Vue.js",
            "nextjs": "Next.js",
            "express": "Express",
        }
        itens.append(Item(
            nome=mapeamento.get(ident, nome_legivel),
            fonte=fonte,
            ident=ident,
            categoria=grupo,
            popular=True,
            apelidos=apelidos,
        ))
    return itens


def extrair_categorias(itens: list[Item]) -> list[str]:
    """Retorna categorias únicas preservando 'Todas as categorias' primeiro."""
    unicas = sorted({i.categoria for i in itens if i.categoria}, key=normalizar)
    return [CATEGORIA_TODAS, *unicas]


def formatar_rotulo_item(item: Item) -> str:
    """Formata um item para exibição clara no menu suspenso."""
    estrela = "★ " if item.popular else ""
    fonte = FONTES.get(item.fonte, item.fonte)
    return f"{estrela}{item.nome}  [{fonte} · {item.ident}]"


def filtrar_itens_dropdown(itens: list[Item], categoria: str = CATEGORIA_TODAS,
                           termo: str = "") -> list[Item]:
    """Filtra itens do menu suspenso por categoria e termo de busca local."""
    base = itens
    if categoria and categoria != CATEGORIA_TODAS:
        base = [i for i in base if i.categoria == categoria]
    consulta = termo.strip()
    if not consulta:
        vistos: set[tuple[str, str]] = set()
        dedup: list[Item] = []
        for i in base:
            chave = (i.fonte, i.ident)
            if chave not in vistos:
                vistos.add(chave)
                dedup.append(i)
        dedup.sort(key=lambda i: (not i.popular, normalizar(i.nome)))
        return dedup

    termos = normalizar(consulta).split()
    vistos = set()
    achados: list[Item] = []
    for i in base:
        chave = (i.fonte, i.ident)
        if chave in vistos:
            continue
        if all(t in i.busca for t in termos):
            vistos.add(chave)
            achados.append(i)
    achados.sort(key=lambda i: (
        not normalizar(i.nome).startswith(termos[0]) if termos else 0,
        not i.popular,
        normalizar(i.nome),
    ))
    return achados


def validar_versao_texto(texto: str) -> str | None:
    """Normaliza e valida uma versão digitada (ex.: 'v18.6' -> '18.6')."""
    limpo = texto.strip().lstrip("vV")
    if re.fullmatch(r"\d+(?:\.\d+)*", limpo):
        return limpo
    return None


def resumir_resultados(resultados: list[Resultado]) -> dict[str, int]:
    """Calcula contadores para os cards de resumo."""
    return {
        "total": len(resultados),
        "ok": sum(1 for r in resultados if r.nivel == OK),
        "aviso": sum(1 for r in resultados if r.nivel == AVISO),
        "critico": sum(1 for r in resultados if r.nivel == CRITICO),
        "cves": sum(len(r.fragilidades) for r in resultados),
    }


def montar_plano_atualizacoes(
    pacotes: list[dict], resultados: list[Resultado]
) -> list[tuple[dict, Resultado, list[str]]]:
    """Identifica ferramentas desatualizadas com comando suportado no sistema."""
    plano: list[tuple[dict, Resultado, list[str]]] = []
    for pacote, resultado in zip(pacotes, resultados):
        atrasado = bool(
            resultado.definida
            and resultado.mais_recente
            and comparar(resultado.definida, resultado.mais_recente) < 0
        )
        if not atrasado:
            continue
        cmd = comando_atualizacao(pacote)
        if cmd:
            plano.append((pacote, resultado, cmd))
    return plano


def formatar_detalhes_resultado(r: Resultado, rotulo_versao: str = "Definida") -> str:
    """Formata os detalhes de alertas e fragilidades de um resultado."""
    linhas = [
        f"Pacote: {r.nome} ({r.fonte})",
        f"{rotulo_versao}: {fmt(r.definida)}   |   Mais recente: {rotulo_recente(r)}   |   Status: {ROTULO[r.nivel]}",
        "",
    ]
    if r.alertas:
        linhas.append("Alertas:")
        for nivel, msg in sorted(r.alertas, key=lambda a: -a[0]):
            linhas.append(f"  [{ROTULO[nivel]}] {msg}")
    else:
        linhas.append("Alertas: nenhum — versão em dia.")

    linhas.append("")
    linhas.append("Possíveis fragilidades (OSV + NVD):")
    if r.fragilidades:
        for frag in r.fragilidades:
            sev = f" · {frag.severidade}" if frag.severidade else ""
            cvss = f" · CVSS {frag.cvss}" if frag.cvss is not None else ""
            cwes = f" · {', '.join(frag.cwes)}" if frag.cwes else ""
            resumo = " ".join(frag.resumo.split())
            linhas.append(f"  • {frag.ident} ({frag.fonte}{sev}{cvss}{cwes})")
            linhas.append(f"    {resumo}")
            if frag.url:
                linhas.append(f"    {frag.url}")
    else:
        linhas.append(f"  {r.log_fragilidades}")
    return "\n".join(linhas)


def formatar_relatorio_texto(
    resultados: list[Resultado],
    data_base: str,
    rotulo_versao: str = "Definida",
    avisos: list[str] | None = None,
) -> str:
    """Gera relatório completo em texto puro para cópia ou exportação .txt."""
    resumo = resumir_resultados(resultados)
    linhas = [
        f"Verificador de Versões v{VERSAO} — Relatório",
        f"Data-base: {data_base}",
        "Fontes: endoflife.date, PyPI, npm, OSV e NVD",
        (
            f"Resumo: {resumo['total']} verificado(s) · "
            f"{resumo['ok']} OK · {resumo['aviso']} AVISO · "
            f"{resumo['critico']} CRÍTICO · {resumo['cves']} CVE(s)"
        ),
        "=" * 76,
    ]
    for r in resultados:
        linhas.append(formatar_detalhes_resultado(r, rotulo_versao))
        linhas.append("-" * 76)
    if avisos:
        linhas.append("Avisos de descoberta:")
        for aviso in avisos:
            linhas.append(f"  [AVISO] {aviso}")
    return "\n".join(linhas) + "\n"


def _resumir_versao_online(ciclos: list[Ciclo]) -> tuple[str, str]:
    """Extrai (texto_preview, versao_sugerida) dos ciclos retornados online."""
    ordenados = sorted(ciclos, key=lambda c: c.nome, reverse=True)
    suportados = [c for c in ordenados if not c.eol] or ordenados[:1]
    if not suportados:
        return "Sem versões publicadas encontradas.", ""
    lts = [c for c in suportados if c.lts]
    alvo = lts[0] if lts else suportados[0]
    versao_alvo = fmt(alvo.ultima or alvo.nome)
    tipo = "LTS" if lts else "estável (sem LTS)"
    return f"Mais recente online: {versao_alvo} ({tipo})", versao_alvo


# --------------------------------------------------------------------------- #
# Interface Desktop Nativa (Tkinter / ttk)
# --------------------------------------------------------------------------- #
def _ativar_dpi_windows() -> None:
    if os.name != "nt":
        return
    try:
        import ctypes
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        pass


def iniciar_gui() -> int:
    """Inicia a janela desktop nativa do Verificador de Versões (sem navegador)."""
    try:
        import tkinter as tk
        from tkinter import filedialog, messagebox, ttk
    except ModuleNotFoundError:
        print(
            "Erro: o módulo 'tkinter' não está disponível neste Python.\n"
            "No Ubuntu/Debian instale com: sudo apt install python3-tk\n"
            "No Windows, o Tkinter já vem incluído no instalador oficial do Python "
            "e no executável VerificadorDeVersoes.exe.",
            file=sys.stderr,
        )
        return 1

    _ativar_dpi_windows()

    class AplicativoVerificador:
        def __init__(self, root: tk.Tk) -> None:
            self.root = root
            self.root.title(f"Verificador de Versões v{VERSAO}")
            self.root.geometry("1220x780")
            self.root.minsize(980, 640)
            self.root.configure(bg=CORES["bg"])

            # Estado interno
            self.catalogo_completo: list[Item] = catalogo_offline_padrao()
            self.itens_filtrados: list[Item] = []
            self.mapa_rotulo_item: dict[str, Item] = {}
            self.item_atual: Item | None = None
            self.ultima_sugestao_versao: str = ""
            self.fila_pacotes: list[dict] = []
            self.ultimos_pacotes: list[dict] = []
            self.ultimos_resultados: list[Resultado] = []
            self.ultima_data_base: str = "—"
            self.ultimo_modo: str = "manual"
            self.ultimos_avisos: list[str] = []
            self.ocupado: bool = False
            self._ordenacao_reversa: dict[str, bool] = {}

            # Variáveis Tk
            self.var_categoria = tk.StringVar(value=CATEGORIA_TODAS)
            self.var_busca = tk.StringVar()
            self.var_pacote = tk.StringVar()
            self.var_versao = tk.StringVar()
            self.var_preview = tk.StringVar(
                value="Selecione um pacote no menu suspenso ou pesquise (ex.: python, pypi:fastapi, npm:vite)."
            )
            self.var_status = tk.StringVar(value="Pronto. Carregando catálogo online em segundo plano...")
            self.var_catalogo = tk.StringVar(value=f"Catálogo local: {len(self.catalogo_completo)} pacotes")
            self.var_data_base = tk.StringVar(value="Data-base: —")

            self.vars_cards = {
                "total": tk.StringVar(value="0"),
                "ok": tk.StringVar(value="0"),
                "aviso": tk.StringVar(value="0"),
                "critico": tk.StringVar(value="0"),
                "cves": tk.StringVar(value="0"),
            }

            self._configurar_estilo()
            self._construir_layout()
            self._atualizar_categorias_e_dropdown()
            self._carregar_catalogo_online_async()

        # ---------------------- Estilo ttk ---------------------- #
        def _configurar_estilo(self) -> None:
            style = ttk.Style(self.root)
            try:
                style.theme_use("clam")
            except tk.TclError:
                pass

            fonte_base = ("Segoe UI", 10) if os.name == "nt" else ("DejaVu Sans", 10)
            fonte_negrito = (fonte_base[0], 10, "bold")
            fonte_titulo = (fonte_base[0], 14, "bold")

            style.configure(".", background=CORES["bg"], foreground=CORES["texto"], font=fonte_base)
            style.configure("TFrame", background=CORES["bg"])
            style.configure("Painel.TFrame", background=CORES["painel"])
            style.configure("Card.TFrame", background=CORES["card"])
            style.configure("TLabel", background=CORES["bg"], foreground=CORES["texto"])
            style.configure("Painel.TLabel", background=CORES["painel"], foreground=CORES["texto"])
            style.configure("Sec.TLabel", background=CORES["painel"], foreground=CORES["texto_sec"])
            style.configure("Titulo.TLabel", background=CORES["painel"], foreground=CORES["texto"], font=fonte_titulo)
            style.configure("Secao.TLabel", background=CORES["painel"], foreground=CORES["destaque"], font=fonte_negrito)

            style.configure(
                "TEntry",
                fieldbackground=CORES["input_bg"],
                foreground=CORES["texto"],
                insertcolor=CORES["texto"],
                bordercolor=CORES["borda"],
                lightcolor=CORES["borda"],
                darkcolor=CORES["borda"],
                padding=6,
            )
            style.configure(
                "TCombobox",
                fieldbackground=CORES["input_bg"],
                background=CORES["card"],
                foreground=CORES["texto"],
                arrowcolor=CORES["destaque"],
                bordercolor=CORES["borda"],
                padding=5,
            )
            style.map(
                "TCombobox",
                fieldbackground=[("readonly", CORES["input_bg"])],
                foreground=[("readonly", CORES["texto"])],
            )

            style.configure(
                "Primario.TButton",
                background=CORES["destaque"],
                foreground="#04121d",
                font=fonte_negrito,
                borderwidth=0,
                padding=(12, 7),
            )
            style.map(
                "Primario.TButton",
                background=[("active", CORES["destaque_hover"]), ("disabled", CORES["borda"])],
                foreground=[("disabled", CORES["texto_sec"])],
            )

            style.configure(
                "Sucesso.TButton",
                background=CORES["ok"],
                foreground="#031a12",
                font=fonte_negrito,
                borderwidth=0,
                padding=(12, 7),
            )
            style.map(
                "Sucesso.TButton",
                background=[("active", "#059669"), ("disabled", CORES["borda"])],
                foreground=[("disabled", CORES["texto_sec"])],
            )

            style.configure(
                "Secundario.TButton",
                background=CORES["card"],
                foreground=CORES["texto"],
                font=fonte_base,
                bordercolor=CORES["borda"],
                padding=(10, 6),
            )
            style.map(
                "Secundario.TButton",
                background=[("active", CORES["borda"]), ("disabled", CORES["painel"])],
                foreground=[("disabled", CORES["texto_sec"])],
            )

            style.configure(
                "Treeview",
                background=CORES["input_bg"],
                fieldbackground=CORES["input_bg"],
                foreground=CORES["texto"],
                rowheight=28,
                bordercolor=CORES["borda"],
                font=fonte_base,
            )
            style.configure(
                "Treeview.Heading",
                background=CORES["card"],
                foreground=CORES["destaque"],
                font=fonte_negrito,
                relief="flat",
                padding=6,
            )
            style.map(
                "Treeview",
                background=[("selected", CORES["selecao"])],
                foreground=[("selected", "#ffffff")],
            )
            style.configure(
                "Horizontal.TProgressbar",
                troughcolor=CORES["input_bg"],
                background=CORES["destaque"],
                bordercolor=CORES["borda"],
            )

        # ---------------------- Layout ---------------------- #
        def _construir_layout(self) -> None:
            # Cabeçalho superior
            topo = ttk.Frame(self.root, style="Painel.TFrame", padding=(16, 12))
            topo.pack(fill="x", side="top")

            esq_topo = ttk.Frame(topo, style="Painel.TFrame")
            esq_topo.pack(side="left", fill="x", expand=True)
            ttk.Label(esq_topo, text="Verificador de Versões", style="Titulo.TLabel").pack(anchor="w")
            ttk.Label(
                esq_topo,
                text="Desktop nativo sem navegador · LTS / EOL · Vulnerabilidades OSV + NVD",
                style="Sec.TLabel",
            ).pack(anchor="w")

            dir_topo = ttk.Frame(topo, style="Painel.TFrame")
            dir_topo.pack(side="right")
            ttk.Label(
                dir_topo,
                text=f"v{VERSAO}",
                background=CORES["card"],
                foreground=CORES["destaque"],
                padding=(10, 4),
            ).pack(side="right", padx=(8, 0))
            self.btn_recarregar = ttk.Button(
                dir_topo,
                text="Recarregar catálogo",
                style="Secundario.TButton",
                command=self._carregar_catalogo_online_async,
            )
            self.btn_recarregar.pack(side="right", padx=(8, 0))
            ttk.Label(dir_topo, textvariable=self.var_catalogo, style="Sec.TLabel").pack(side="right")

            # Corpo principal (2 colunas)
            corpo = ttk.Frame(self.root, padding=12)
            corpo.pack(fill="both", expand=True)

            # Coluna esquerda (Controles)
            col_esq = ttk.Frame(corpo, width=390)
            col_esq.pack(side="left", fill="y", padx=(0, 12))
            col_esq.pack_propagate(False)

            self._construir_painel_selecao(col_esq)
            self._construir_painel_fila(col_esq)
            self._construir_painel_acoes_rapidas(col_esq)

            # Coluna direita (Resultados + Detalhes)
            col_dir = ttk.Frame(corpo)
            col_dir.pack(side="left", fill="both", expand=True)

            self._construir_cards_resumo(col_dir)
            self._construir_tabela_resultados(col_dir)
            self._construir_painel_detalhes(col_dir)
            self._construir_barra_acoes_resultados(col_dir)

            # Barra de status inferior
            rodape = ttk.Frame(self.root, style="Painel.TFrame", padding=(14, 6))
            rodape.pack(fill="x", side="bottom")
            ttk.Label(rodape, textvariable=self.var_status, style="Sec.TLabel").pack(side="left", fill="x", expand=True)
            self.progresso = ttk.Progressbar(rodape, mode="indeterminate", length=180)
            self.progresso.pack(side="right")

        def _construir_painel_selecao(self, pai: ttk.Frame) -> None:
            box = ttk.Frame(pai, style="Painel.TFrame", padding=12)
            box.pack(fill="x", pady=(0, 10))

            ttk.Label(box, text="1. Pesquisar ou selecionar pacote", style="Secao.TLabel").pack(anchor="w", pady=(0, 8))

            # Categoria
            ttk.Label(box, text="Categoria", style="Sec.TLabel").pack(anchor="w")
            self.cb_categoria = ttk.Combobox(
                box, textvariable=self.var_categoria, state="readonly"
            )
            self.cb_categoria.pack(fill="x", pady=(2, 8))
            self.cb_categoria.bind("<<ComboboxSelected>>", lambda _e: self._filtrar_dropdown())

            # Pesquisa rápida / online
            ttk.Label(box, text="Pesquisar (nome, slug, pypi:pacote ou npm:pacote)", style="Sec.TLabel").pack(anchor="w")
            linha_busca = ttk.Frame(box, style="Painel.TFrame")
            linha_busca.pack(fill="x", pady=(2, 8))
            self.ent_busca = ttk.Entry(linha_busca, textvariable=self.var_busca)
            self.ent_busca.pack(side="left", fill="x", expand=True, padx=(0, 6))
            self.ent_busca.bind("<KeyRelease>", lambda _e: self._filtrar_dropdown())
            self.ent_busca.bind("<Return>", lambda _e: self._buscar_online_async())
            self.btn_buscar_online = ttk.Button(
                linha_busca, text="Buscar", style="Secundario.TButton", command=self._buscar_online_async
            )
            self.btn_buscar_online.pack(side="right")

            # Menu suspenso de pacotes
            ttk.Label(box, text="Pacote (menu suspenso)", style="Sec.TLabel").pack(anchor="w")
            self.cb_pacote = ttk.Combobox(box, textvariable=self.var_pacote, state="readonly")
            self.cb_pacote.pack(fill="x", pady=(2, 6))
            self.cb_pacote.bind("<<ComboboxSelected>>", lambda _e: self._ao_selecionar_pacote())

            # Prévia da versão mais recente
            self.lbl_preview = ttk.Label(
                box, textvariable=self.var_preview, style="Sec.TLabel", wraplength=355, justify="left"
            )
            self.lbl_preview.pack(anchor="w", pady=(0, 8))

            # Versão em uso / definida
            ttk.Label(box, text="Versão em uso / definida (ex.: 18, 18.6 ou 2.32.5)", style="Sec.TLabel").pack(anchor="w")
            linha_ver = ttk.Frame(box, style="Painel.TFrame")
            linha_ver.pack(fill="x", pady=(2, 10))
            self.ent_versao = ttk.Entry(linha_ver, textvariable=self.var_versao)
            self.ent_versao.pack(side="left", fill="x", expand=True, padx=(0, 6))
            self.ent_versao.bind("<Return>", lambda _e: self._verificar_pacote_atual())
            self.btn_usar_recente = ttk.Button(
                linha_ver, text="Usar recente", style="Secundario.TButton", command=self._preencher_versao_sugerida
            )
            self.btn_usar_recente.pack(side="right")

            # Botões de ação do pacote
            linha_btns = ttk.Frame(box, style="Painel.TFrame")
            linha_btns.pack(fill="x")
            self.btn_verificar_agora = ttk.Button(
                linha_btns, text="Verificar agora", style="Primario.TButton", command=self._verificar_pacote_atual
            )
            self.btn_verificar_agora.pack(side="left", fill="x", expand=True, padx=(0, 6))
            self.btn_adicionar = ttk.Button(
                linha_btns, text="+ Lista", style="Secundario.TButton", command=self._adicionar_a_fila
            )
            self.btn_adicionar.pack(side="right")

        def _construir_painel_fila(self, pai: ttk.Frame) -> None:
            box = ttk.Frame(pai, style="Painel.TFrame", padding=12)
            box.pack(fill="both", expand=True, pady=(0, 10))

            ttk.Label(box, text="2. Lista de verificação em lote", style="Secao.TLabel").pack(anchor="w", pady=(0, 6))

            self.tree_fila = ttk.Treeview(
                box, columns=("pacote", "versao", "fonte"), show="headings", height=5, selectmode="browse"
            )
            self.tree_fila.heading("pacote", text="Pacote")
            self.tree_fila.heading("versao", text="Versão")
            self.tree_fila.heading("fonte", text="Fonte")
            self.tree_fila.column("pacote", width=155, anchor="w")
            self.tree_fila.column("versao", width=85, anchor="center")
            self.tree_fila.column("fonte", width=95, anchor="center")
            self.tree_fila.pack(fill="both", expand=True, pady=(0, 8))

            btns = ttk.Frame(box, style="Painel.TFrame")
            btns.pack(fill="x")
            self.btn_verificar_fila = ttk.Button(
                btns, text="Verificar lista (0)", style="Sucesso.TButton", command=self._verificar_fila
            )
            self.btn_verificar_fila.pack(side="left", fill="x", expand=True, padx=(0, 6))
            ttk.Button(btns, text="Remover", style="Secundario.TButton", command=self._remover_da_fila).pack(
                side="left", padx=(0, 4)
            )
            ttk.Button(btns, text="Limpar", style="Secundario.TButton", command=self._limpar_fila).pack(side="right")

        def _construir_painel_acoes_rapidas(self, pai: ttk.Frame) -> None:
            box = ttk.Frame(pai, style="Painel.TFrame", padding=12)
            box.pack(fill="x")

            ttk.Label(box, text="3. Auditoria rápida", style="Secao.TLabel").pack(anchor="w", pady=(0, 8))

            self.btn_instalados = ttk.Button(
                box,
                text="Verificar ferramentas instaladas na máquina",
                style="Primario.TButton",
                command=self._verificar_instalados_async,
            )
            self.btn_instalados.pack(fill="x", pady=(0, 6))

            linha_toml = ttk.Frame(box, style="Painel.TFrame")
            linha_toml.pack(fill="x")
            self.btn_toml_padrao = ttk.Button(
                linha_toml,
                text="Verificar versoes.toml",
                style="Secundario.TButton",
                command=lambda: self._verificar_arquivo_toml(caminho_recurso("versoes.toml")),
            )
            self.btn_toml_padrao.pack(side="left", fill="x", expand=True, padx=(0, 6))
            self.btn_abrir_toml = ttk.Button(
                linha_toml,
                text="Abrir outro .toml...",
                style="Secundario.TButton",
                command=self._escolher_e_verificar_toml,
            )
            self.btn_abrir_toml.pack(side="right")

        def _construir_cards_resumo(self, pai: ttk.Frame) -> None:
            barra = ttk.Frame(pai)
            barra.pack(fill="x", pady=(0, 10))

            definicoes = [
                ("total", "Verificados", CORES["destaque"]),
                ("ok", "OK", CORES["ok"]),
                ("aviso", "AVISO", CORES["aviso"]),
                ("critico", "CRÍTICO", CORES["critico"]),
                ("cves", "CVEs", "#fb7185"),
            ]
            for chave, titulo, cor in definicoes:
                card = ttk.Frame(barra, style="Card.TFrame", padding=(12, 8))
                card.pack(side="left", fill="x", expand=True, padx=(0, 8))
                ttk.Label(card, text=titulo, background=CORES["card"], foreground=CORES["texto_sec"]).pack(anchor="w")
                ttk.Label(
                    card,
                    textvariable=self.vars_cards[chave],
                    background=CORES["card"],
                    foreground=cor,
                    font=("Segoe UI" if os.name == "nt" else "DejaVu Sans", 16, "bold"),
                ).pack(anchor="w")

            info = ttk.Frame(barra, style="Card.TFrame", padding=(12, 8))
            info.pack(side="right", fill="y")
            ttk.Label(info, text="Consulta", background=CORES["card"], foreground=CORES["texto_sec"]).pack(anchor="w")
            ttk.Label(info, textvariable=self.var_data_base, background=CORES["card"], foreground=CORES["texto"]).pack(
                anchor="w", pady=(4, 0)
            )

        def _construir_tabela_resultados(self, pai: ttk.Frame) -> None:
            frame = ttk.Frame(pai, style="Painel.TFrame", padding=10)
            frame.pack(fill="both", expand=True, pady=(0, 10))

            ttk.Label(frame, text="Resultados da verificação", style="Secao.TLabel").pack(anchor="w", pady=(0, 6))

            container = ttk.Frame(frame, style="Painel.TFrame")
            container.pack(fill="both", expand=True)

            colunas = ("pacote", "fonte", "definida", "recente", "status", "cves")
            self.tree_res = ttk.Treeview(container, columns=colunas, show="headings", selectmode="browse")
            titulos = {
                "pacote": ("Pacote", 180, "w"),
                "fonte": ("Fonte", 110, "center"),
                "definida": ("Definida / Instalada", 130, "center"),
                "recente": ("Mais recente", 165, "center"),
                "status": ("Status", 95, "center"),
                "cves": ("CVEs", 65, "center"),
            }
            for col, (txt, larg, anc) in titulos.items():
                self.tree_res.heading(col, text=txt, command=lambda c=col: self._ordenar_tabela(c))
                self.tree_res.column(col, width=larg, anchor=anc)

            self.tree_res.tag_configure("ok", background=CORES["ok_bg"], foreground=CORES["ok"])
            self.tree_res.tag_configure("aviso", background=CORES["aviso_bg"], foreground=CORES["aviso"])
            self.tree_res.tag_configure("critico", background=CORES["critico_bg"], foreground="#fca5a5")

            sb = ttk.Scrollbar(container, orient="vertical", command=self.tree_res.yview)
            self.tree_res.configure(yscrollcommand=sb.set)
            self.tree_res.pack(side="left", fill="both", expand=True)
            sb.pack(side="right", fill="y")
            self.tree_res.bind("<<TreeviewSelect>>", lambda _e: self._mostrar_detalhes_selecionado())

        def _construir_painel_detalhes(self, pai: ttk.Frame) -> None:
            frame = ttk.Frame(pai, style="Painel.TFrame", padding=10)
            frame.pack(fill="both", expand=False, pady=(0, 10))

            ttk.Label(
                frame, text="Detalhes, alertas e vulnerabilidades (OSV + NVD)", style="Secao.TLabel"
            ).pack(anchor="w", pady=(0, 6))

            container = ttk.Frame(frame, style="Painel.TFrame")
            container.pack(fill="both", expand=True)

            self.txt_detalhes = tk.Text(
                container,
                height=9,
                wrap="word",
                bg=CORES["input_bg"],
                fg=CORES["texto"],
                insertbackground=CORES["texto"],
                relief="flat",
                padx=10,
                pady=8,
                font=("Consolas", 9) if os.name == "nt" else ("DejaVu Sans Mono", 9),
            )
            sb = ttk.Scrollbar(container, orient="vertical", command=self.txt_detalhes.yview)
            self.txt_detalhes.configure(yscrollcommand=sb.set)
            self.txt_detalhes.pack(side="left", fill="both", expand=True)
            sb.pack(side="right", fill="y")
            self._definir_texto_detalhes(
                "Selecione um pacote à esquerda ou clique em 'Verificar ferramentas instaladas na máquina' "
                "ou 'Verificar versoes.toml' para começar."
            )

        def _construir_barra_acoes_resultados(self, pai: ttk.Frame) -> None:
            barra = ttk.Frame(pai)
            barra.pack(fill="x")

            self.btn_atualizar = ttk.Button(
                barra,
                text="Atualizar ferramentas...",
                style="Sucesso.TButton",
                command=self._abrir_dialogo_atualizacao,
                state="disabled",
            )
            self.btn_atualizar.pack(side="left")

            ttk.Button(barra, text="Exportar JSON", style="Secundario.TButton", command=self._exportar_json).pack(
                side="right", padx=(6, 0)
            )
            ttk.Button(barra, text="Exportar TXT", style="Secundario.TButton", command=self._exportar_txt).pack(
                side="right", padx=(6, 0)
            )
            ttk.Button(barra, text="Copiar resumo", style="Secundario.TButton", command=self._copiar_resumo).pack(
                side="right"
            )

        # ---------------------- Estado e Threading ---------------------- #
        def _set_ocupado(self, ocupado: bool, mensagem: str) -> None:
            self.ocupado = ocupado
            self.var_status.set(mensagem)
            estado = "disabled" if ocupado else "normal"
            for btn in (
                self.btn_verificar_agora,
                self.btn_verificar_fila,
                self.btn_instalados,
                self.btn_toml_padrao,
                self.btn_abrir_toml,
                self.btn_buscar_online,
                self.btn_recarregar,
            ):
                btn.configure(state=estado)
            if ocupado:
                self.progresso.start(12)
            else:
                self.progresso.stop()

        def _definir_texto_detalhes(self, texto: str) -> None:
            self.txt_detalhes.configure(state="normal")
            self.txt_detalhes.delete("1.0", "end")
            self.txt_detalhes.insert("1.0", texto)
            self.txt_detalhes.configure(state="disabled")

        # ---------------------- Catálogo, Busca e Menu Suspenso ---------------------- #
        def _carregar_catalogo_online_async(self) -> None:
            self.var_status.set("Atualizando catálogo online (endoflife.date, PyPI, npm)...")
            self.progresso.start(12)

            def tarefa() -> None:
                try:
                    _bib, pesquisa = carregar_dados_online()
                except Exception:
                    pesquisa = []
                self.root.after(0, lambda: self._ao_carregar_catalogo_online(pesquisa))

            threading.Thread(target=tarefa, daemon=True).start()

        def _ao_carregar_catalogo_online(self, pesquisa: list[Item]) -> None:
            if not self.ocupado:
                self.progresso.stop()
            if pesquisa:
                self.catalogo_completo = pesquisa
                self.var_catalogo.set(f"Catálogo online: {len(pesquisa)} pacotes")
                self.var_status.set("Catálogo online atualizado.")
                self._atualizar_categorias_e_dropdown()
            else:
                self.var_catalogo.set(f"Catálogo local: {len(self.catalogo_completo)} pacotes (offline)")
                self.var_status.set("Sem conexão para atualizar o catálogo; usando lista local.")

        def _atualizar_categorias_e_dropdown(self) -> None:
            categorias = extrair_categorias(self.catalogo_completo)
            self.cb_categoria.configure(values=categorias)
            if self.var_categoria.get() not in categorias:
                self.var_categoria.set(CATEGORIA_TODAS)
            self._filtrar_dropdown()

        def _filtrar_dropdown(self) -> None:
            filtrados = filtrar_itens_dropdown(
                self.catalogo_completo,
                categoria=self.var_categoria.get(),
                termo=self.var_busca.get(),
            )
            self.itens_filtrados = filtrados
            self.mapa_rotulo_item = {formatar_rotulo_item(i): i for i in filtrados}
            rotulos = list(self.mapa_rotulo_item.keys())
            self.cb_pacote.configure(values=rotulos)
            if rotulos:
                if self.var_pacote.get() not in self.mapa_rotulo_item:
                    self.var_pacote.set(rotulos[0])
                    self.item_atual = self.mapa_rotulo_item[rotulos[0]]
            else:
                self.var_pacote.set("")
                self.item_atual = None
                self.var_preview.set("Nenhum item local correspondeu. Clique em 'Buscar' para consultar PyPI/npm.")

        def _buscar_online_async(self) -> None:
            consulta = self.var_busca.get().strip()
            if not consulta:
                self._filtrar_dropdown()
                return
            self._set_ocupado(True, f"Pesquisando '{consulta}' nas fontes online...")

            def tarefa() -> None:
                try:
                    achados = pesquisar(consulta, self.catalogo_completo)
                except Exception:
                    achados = []
                self.root.after(0, lambda: self._ao_terminar_busca_online(consulta, achados))

            threading.Thread(target=tarefa, daemon=True).start()

        def _ao_terminar_busca_online(self, consulta: str, achados: list[Item]) -> None:
            self._set_ocupado(False, f"Pesquisa concluída: {len(achados)} resultado(s) para '{consulta}'.")
            if not achados:
                messagebox.showinfo(
                    "Nenhum pacote encontrado",
                    f"Nenhum pacote encontrado para '{consulta}'.\n"
                    "Dica: use 'pypi:nome' para pacotes Python ou 'npm:nome' para pacotes Node/JS.",
                )
                return
            # Adiciona novos itens encontrados (PyPI/npm) ao catálogo em memória
            chaves_existentes = {(i.fonte, i.ident) for i in self.catalogo_completo}
            for item in achados:
                if (item.fonte, item.ident) not in chaves_existentes:
                    self.catalogo_completo.append(item)
                    chaves_existentes.add((item.fonte, item.ident))

            self.itens_filtrados = achados
            self.mapa_rotulo_item = {formatar_rotulo_item(i): i for i in achados}
            rotulos = list(self.mapa_rotulo_item.keys())
            self.cb_pacote.configure(values=rotulos)
            self.var_pacote.set(rotulos[0])
            self._ao_selecionar_pacote()

        def _ao_selecionar_pacote(self) -> None:
            item = self.mapa_rotulo_item.get(self.var_pacote.get())
            self.item_atual = item
            self.ultima_sugestao_versao = ""
            if not item:
                return
            self.var_preview.set(f"Consultando versão mais recente de {item.nome}...")

            def tarefa() -> None:
                try:
                    ciclos = BUSCADORES[item.fonte](item.ident)
                    texto, sugestao = _resumir_versao_online(ciclos)
                except ERROS_REDE as exc:
                    texto, sugestao = f"Não foi possível consultar {FONTES[item.fonte]}: {exc}", ""
                self.root.after(0, lambda: self._atualizar_preview(item, texto, sugestao))

            threading.Thread(target=tarefa, daemon=True).start()

        def _atualizar_preview(self, item: Item, texto: str, sugestao: str) -> None:
            if self.item_atual is None or (self.item_atual.fonte, self.item_atual.ident) != (item.fonte, item.ident):
                return
            self.ultima_sugestao_versao = sugestao
            self.var_preview.set(texto)

        def _preencher_versao_sugerida(self) -> None:
            if self.ultima_sugestao_versao:
                self.var_versao.set(self.ultima_sugestao_versao)
            elif self.item_atual:
                self._ao_selecionar_pacote()

        # ---------------------- Fila e Verificações ---------------------- #
        def _ler_pacote_atual(self) -> dict | None:
            item = self.mapa_rotulo_item.get(self.var_pacote.get()) or self.item_atual
            if not item:
                messagebox.showwarning("Selecione um pacote", "Escolha um pacote no menu suspenso ou faça uma busca.")
                return None
            versao_ok = validar_versao_texto(self.var_versao.get())
            if not versao_ok:
                messagebox.showwarning(
                    "Versão inválida",
                    "Informe uma versão numérica válida (ex.: 18, 18.6 ou 2.32.5).",
                )
                self.ent_versao.focus_set()
                return None
            return {
                "nome": item.nome,
                "fonte": item.fonte,
                "id": item.ident,
                "definida": versao_ok,
            }

        def _verificar_pacote_atual(self) -> None:
            pacote = self._ler_pacote_atual()
            if not pacote:
                return
            self._executar_verificacao_async([pacote], modo="manual")

        def _adicionar_a_fila(self) -> None:
            pacote = self._ler_pacote_atual()
            if not pacote:
                return
            self.fila_pacotes = [
                p for p in self.fila_pacotes if (p["fonte"], p["id"]) != (pacote["fonte"], pacote["id"])
            ]
            self.fila_pacotes.append(pacote)
            self._atualizar_tree_fila()
            self.var_versao.set("")
            self.var_status.set(f"{pacote['nome']} {pacote['definida']} adicionado à lista.")

        def _remover_da_fila(self) -> None:
            sel = self.tree_fila.selection()
            if not sel:
                return
            idx = self.tree_fila.index(sel[0])
            if 0 <= idx < len(self.fila_pacotes):
                self.fila_pacotes.pop(idx)
                self._atualizar_tree_fila()

        def _limpar_fila(self) -> None:
            self.fila_pacotes.clear()
            self._atualizar_tree_fila()

        def _atualizar_tree_fila(self) -> None:
            self.tree_fila.delete(*self.tree_fila.get_children())
            for p in self.fila_pacotes:
                self.tree_fila.insert(
                    "", "end", values=(p["nome"], p["definida"], FONTES.get(p["fonte"], p["fonte"]))
                )
            self.btn_verificar_fila.configure(text=f"Verificar lista ({len(self.fila_pacotes)})")

        def _verificar_fila(self) -> None:
            if not self.fila_pacotes:
                messagebox.showinfo("Lista vazia", "Adicione pelo menos um pacote à lista antes de verificar.")
                return
            self._executar_verificacao_async(list(self.fila_pacotes), modo="lote")

        def _verificar_arquivo_toml(self, caminho: Path) -> None:
            if not caminho.exists():
                messagebox.showerror("Arquivo não encontrado", f"O arquivo não foi encontrado:\n{caminho}")
                return
            try:
                with open(caminho, "rb") as f:
                    pacotes = tomllib.load(f).get("pacote", [])
            except Exception as exc:
                messagebox.showerror("Erro ao ler TOML", f"Não foi possível ler {caminho.name}:\n{exc}")
                return
            if not pacotes:
                messagebox.showinfo("Arquivo vazio", f"Nenhum [[pacote]] encontrado em {caminho.name}.")
                return
            self._executar_verificacao_async(pacotes, modo="arquivo")

        def _escolher_e_verificar_toml(self) -> None:
            arquivo = filedialog.askopenfilename(
                title="Selecionar arquivo de versões (.toml)",
                filetypes=[("Arquivos TOML", "*.toml"), ("Todos os arquivos", "*.*")],
            )
            if arquivo:
                self._verificar_arquivo_toml(Path(arquivo))

        def _verificar_instalados_async(self) -> None:
            self._set_ocupado(True, "Descobrindo ferramentas de desenvolvimento instaladas...")

            def tarefa() -> None:
                pacotes, avisos = descobrir_pacotes_instalados()
                agora = dt.datetime.now()
                data_base = agora.strftime("%d/%m/%Y %H:%M")
                resultados = verificar(pacotes, agora.date()) if pacotes else []
                self.root.after(
                    0,
                    lambda: self._exibir_resultados(pacotes, resultados, data_base, "instalados", avisos),
                )

            threading.Thread(target=tarefa, daemon=True).start()

        def _executar_verificacao_async(self, pacotes: list[dict], modo: str) -> None:
            self._set_ocupado(True, f"Verificando {len(pacotes)} pacote(s) online (versões + OSV/NVD)...")

            def tarefa() -> None:
                agora = dt.datetime.now()
                data_base = agora.strftime("%d/%m/%Y %H:%M")
                resultados = verificar(pacotes, agora.date())
                self.root.after(
                    0,
                    lambda: self._exibir_resultados(pacotes, resultados, data_base, modo, []),
                )

            threading.Thread(target=tarefa, daemon=True).start()

        # ---------------------- Renderização de Resultados ---------------------- #
        def _exibir_resultados(
            self,
            pacotes: list[dict],
            resultados: list[Resultado],
            data_base: str,
            modo: str,
            avisos: list[str],
        ) -> None:
            self.ultimos_pacotes = pacotes
            self.ultimos_resultados = resultados
            self.ultima_data_base = data_base
            self.ultimo_modo = modo
            self.ultimos_avisos = avisos

            resumo = resumir_resultados(resultados)
            for chave, valor in resumo.items():
                self.vars_cards[chave].set(str(valor))
            self.var_data_base.set(data_base)

            rotulo_col = "Instalada" if modo == "instalados" else "Definida"
            self.tree_res.heading("definida", text=rotulo_col)
            self.tree_res.delete(*self.tree_res.get_children())

            for idx, r in enumerate(resultados):
                tag = "critico" if r.nivel == CRITICO else "aviso" if r.nivel == AVISO else "ok"
                self.tree_res.insert(
                    "",
                    "end",
                    iid=str(idx),
                    values=(
                        r.nome,
                        r.fonte,
                        fmt(r.definida),
                        rotulo_recente(r),
                        ROTULO[r.nivel],
                        len(r.fragilidades),
                    ),
                    tags=(tag,),
                )

            if resultados:
                self.tree_res.selection_set("0")
                self._mostrar_detalhes_selecionado()
            else:
                self._definir_texto_detalhes("Nenhum pacote compatível foi encontrado.")

            plano = montar_plano_atualizacoes(pacotes, resultados) if modo == "instalados" else []
            self.btn_atualizar.configure(state="normal" if plano else "disabled")

            self._set_ocupado(
                False,
                f"Verificação concluída: {resumo['total']} pacote(s) · "
                f"{resumo['ok']} OK · {resumo['aviso']} AVISO · {resumo['critico']} CRÍTICO.",
            )

        def _mostrar_detalhes_selecionado(self) -> None:
            sel = self.tree_res.selection()
            if not sel or not self.ultimos_resultados:
                return
            try:
                idx = int(sel[0])
            except ValueError:
                return
            if not (0 <= idx < len(self.ultimos_resultados)):
                return
            rotulo = "Instalada" if self.ultimo_modo == "instalados" else "Definida"
            texto = formatar_detalhes_resultado(self.ultimos_resultados[idx], rotulo)
            if self.ultimos_avisos:
                texto += "\n\nAvisos de descoberta:\n" + "\n".join(f"  [AVISO] {a}" for a in self.ultimos_avisos)
            self._definir_texto_detalhes(texto)

        def _ordenar_tabela(self, coluna: str) -> None:
            reverso = self._ordenacao_reversa.get(coluna, False)
            linhas = [(self.tree_res.set(iid, coluna), iid) for iid in self.tree_res.get_children("")]
            if coluna == "cves":
                linhas.sort(key=lambda t: int(t[0]), reverse=reverso)
            else:
                linhas.sort(key=lambda t: normalizar(t[0]), reverse=reverso)
            for pos, (_val, iid) in enumerate(linhas):
                self.tree_res.move(iid, "", pos)
            self._ordenacao_reversa[coluna] = not reverso

        # ---------------------- Exportação e Atualização ---------------------- #
        def _copiar_resumo(self) -> None:
            if not self.ultimos_resultados:
                messagebox.showinfo("Sem resultados", "Execute uma verificação antes de copiar o resumo.")
                return
            rotulo = "Instalada" if self.ultimo_modo == "instalados" else "Definida"
            texto = formatar_relatorio_texto(
                self.ultimos_resultados, self.ultima_data_base, rotulo, self.ultimos_avisos
            )
            self.root.clipboard_clear()
            self.root.clipboard_append(texto)
            self.var_status.set("Relatório copiado para a área de transferência.")

        def _exportar_txt(self) -> None:
            if not self.ultimos_resultados:
                messagebox.showinfo("Sem resultados", "Execute uma verificação antes de exportar.")
                return
            destino = filedialog.asksaveasfilename(
                title="Salvar relatório em texto",
                defaultextension=".txt",
                initialfile="relatorio-versoes.txt",
                filetypes=[("Arquivo de texto", "*.txt"), ("Todos os arquivos", "*.*")],
            )
            if not destino:
                return
            rotulo = "Instalada" if self.ultimo_modo == "instalados" else "Definida"
            conteudo = formatar_relatorio_texto(
                self.ultimos_resultados, self.ultima_data_base, rotulo, self.ultimos_avisos
            )
            Path(destino).write_text(conteudo, encoding="utf-8")
            self.var_status.set(f"Relatório TXT salvo em {destino}")

        def _exportar_json(self) -> None:
            if not self.ultimos_resultados:
                messagebox.showinfo("Sem resultados", "Execute uma verificação antes de exportar.")
                return
            destino = filedialog.asksaveasfilename(
                title="Salvar relatório em JSON",
                defaultextension=".json",
                initialfile="relatorio-versoes.json",
                filetypes=[("JSON", "*.json"), ("Todos os arquivos", "*.*")],
            )
            if not destino:
                return
            dados = serializar_resultados(
                self.ultimos_resultados, self.ultima_data_base, self.ultimo_modo, self.ultimos_avisos
            )
            Path(destino).write_text(json.dumps(dados, ensure_ascii=False, indent=2), encoding="utf-8")
            self.var_status.set(f"Relatório JSON salvo em {destino}")

        def _abrir_dialogo_atualizacao(self) -> None:
            plano = montar_plano_atualizacoes(self.ultimos_pacotes, self.ultimos_resultados)
            if not plano:
                messagebox.showinfo(
                    "Sem atualizações automáticas",
                    "Nenhuma atualização gerenciável automaticamente foi encontrada.",
                )
                return

            dlg = tk.Toplevel(self.root)
            dlg.title("Atualização seletiva de ferramentas")
            dlg.geometry("700x480")
            dlg.configure(bg=CORES["bg"])
            dlg.transient(self.root)
            dlg.grab_set()

            ttk.Label(
                dlg,
                text="Selecione as ferramentas para atualizar e revise os comandos exatos:",
                style="Secao.TLabel",
            ).pack(anchor="w", padx=14, pady=(12, 8))

            lista_frame = ttk.Frame(dlg, style="Painel.TFrame", padding=10)
            lista_frame.pack(fill="x", padx=14, pady=(0, 10))

            selecoes: list[tuple[tk.BooleanVar, dict, list[str]]] = []
            for pacote, res, cmd in plano:
                var = tk.BooleanVar(value=True)
                texto = f"{pacote['nome']}: {fmt(res.definida)} → {fmt(res.mais_recente)}   |   {' '.join(cmd)}"
                cb = tk.Checkbutton(
                    lista_frame,
                    text=texto,
                    variable=var,
                    bg=CORES["painel"],
                    fg=CORES["texto"],
                    selectcolor=CORES["input_bg"],
                    activebackground=CORES["painel"],
                    activeforeground=CORES["destaque"],
                    anchor="w",
                )
                cb.pack(fill="x", pady=2)
                selecoes.append((var, pacote, cmd))

            log_box = tk.Text(
                dlg,
                height=12,
                bg=CORES["input_bg"],
                fg=CORES["texto"],
                relief="flat",
                padx=8,
                pady=6,
                font=("Consolas", 9) if os.name == "nt" else ("DejaVu Sans Mono", 9),
            )
            log_box.pack(fill="both", expand=True, padx=14, pady=(0, 10))

            def escrever_log(msg: str) -> None:
                log_box.insert("end", msg + "\n")
                log_box.see("end")

            def executar_selecionadas() -> None:
                escolhidas = [(p, c) for v, p, c in selecoes if v.get()]
                if not escolhidas:
                    messagebox.showinfo("Nada selecionado", "Marque ao menos uma ferramenta.", parent=dlg)
                    return
                resumo_cmds = "\n".join(f"• {p['nome']}: {' '.join(c)}" for p, c in escolhidas)
                if not messagebox.askyesno(
                    "Confirmar execução",
                    f"Executar os comandos abaixo?\n\n{resumo_cmds}",
                    parent=dlg,
                ):
                    return
                btn_exec.configure(state="disabled")

                def worker() -> None:
                    for p, cmd in escolhidas:
                        dlg.after(0, lambda n=p["nome"], c=cmd: escrever_log(f">>> {n}: {' '.join(c)}"))
                        try:
                            proc = subprocess.run(
                                cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", check=False
                            )
                            saida = (proc.stdout or "") + (proc.stderr or "")
                            status = "OK" if proc.returncode == 0 else f"FALHA (código {proc.returncode})"
                            dlg.after(0, lambda s=saida, st=status: escrever_log(f"{s.strip()}\n[{st}]\n"))
                        except OSError as exc:
                            dlg.after(0, lambda e=exc: escrever_log(f"[ERRO] {e}\n"))
                    dlg.after(0, lambda: btn_exec.configure(state="normal"))

                threading.Thread(target=worker, daemon=True).start()

            rod = ttk.Frame(dlg, padding=(14, 0, 14, 12))
            rod.pack(fill="x")
            btn_exec = ttk.Button(
                rod, text="Executar atualizações selecionadas", style="Sucesso.TButton", command=executar_selecionadas
            )
            btn_exec.pack(side="left")
            ttk.Button(rod, text="Fechar", style="Secundario.TButton", command=dlg.destroy).pack(side="right")

    root = tk.Tk()
    AplicativoVerificador(root)
    root.mainloop()
    return 0


if __name__ == "__main__":
    sys.exit(iniciar_gui())
