<p align="center">
  <img src="assets/banner.svg" alt="Verificador de Versões — Desktop (.exe) e CLI" width="760" />
</p>

<h1 align="center">🔍 Verificador de Versões</h1>

<p align="center">
  <strong>Aplicativo desktop nativo (<code>.exe</code>, sem navegador) e CLI em Python para auditar versões definidas, instaladas e mais recentes (LTS/EOL) com análise de vulnerabilidades OSV + NVD.</strong>
</p>

<p align="center">
  <a href="VERSION"><strong>Versão 1.3.3</strong></a> ·
  <a href="LICENSE"><strong>Licença MIT</strong></a> ·
  <a href="SECURITY.md"><strong>Política de Segurança</strong></a> ·
  <a href="docs/README.md"><strong>Documentação</strong></a> ·
  <a href="CHANGELOG.md"><strong>Changelog</strong></a>
</p>

---

## Visão geral

O **Verificador de Versões** compara, em tempo real e sem dados fixos no código, as versões adotadas em um projeto (`versoes.toml`), informadas manualmente ou instaladas na máquina contra as publicações oficiais mais recentes ([endoflife.date](https://endoflife.date), [PyPI](https://pypi.org) e [npm](https://www.npmjs.com)), priorizando versões **LTS** quando o produto possui suporte de longo prazo.

O projeto oferece **dois modos de uso integrados** sobre o mesmo motor em Python 3.11+ (biblioteca padrão, sem dependências externas em tempo de execução):

- **Aplicativo Desktop nativo (`VerificadorDeVersoes.exe` / `verificador_gui.py`):** interface gráfica nativa Tkinter/ttk, **sem navegador e sem servidor HTTP local**, com pesquisa inteligente, menu suspenso filtrável por categoria, verificação em 1 clique, verificação da stack instalada, painel de CVEs e exportação de relatórios.
- **CLI completa (`verificar-versoes` / `verificar_versoes.py`):** menu interativo no terminal, auditoria via `versoes.toml`, descoberta automática de ferramentas de desenvolvimento instaladas (`--instalados`), saída JSON (`--json`), anotações para GitHub Actions e atualização seletiva com confirmação explícita.

---

## Recursos e camadas de verificação

| # | Camada / Recurso | Escopo | O que faz |
| --- | --- | --- | --- |
| 1 | **Interface Desktop Nativa (`.exe`)** | Windows / Linux / macOS | Janela nativa sem navegador com menu suspenso, busca instantânea (`endoflife`, `pypi:`, `npm:`), lista de lote, cards de status e exportação JSON/TXT |
| 2 | **CLI Interativa e Automatizada** | Terminal / CI | Menu interativo, `--arquivo`, `--instalados`, `--json`, `--gui`, `--version` e códigos de saída (`0`, `1`, `2`) |
| 3 | **Catálogo Online Dinâmico** | `endoflife.date`, PyPI, npm | Busca nomes oficiais, ciclos suportados, LTS e datas de EOL na hora; nada fica fixo ou obsoleto no código |
| 4 | **Motor de Comparação SemVer / Ciclo** | Avaliador central | Identifica **atualização grande** (major), **correção disponível** (patch), **atualização intermediária** (minor), **EOL** e fim de suporte em menos de 180 dias |
| 5 | **Auditoria de Vulnerabilidades (CVE)** | OSV + NVD (CPE) | Consulta vulnerabilidades conhecidas no **OSV** (PyPI/npm) e no **NVD** por CPE explícito (Python, PostgreSQL, Node.js, Git, Docker, Go, PHP, Ruby, Rust, .NET) |
| 6 | **Descoberta da Stack Instalada** | PATH do sistema | Detecta automaticamente ferramentas de desenvolvimento instaladas sem listar bibliotecas internas ou pacotes genéricos do SO |
| 7 | **Atualização Seletiva Segura** | `winget`, `apt`, `brew`, `npm` | Monta comandos seguros (sem `shell=True`) para ferramentas desatualizadas e exige confirmação explícita antes de executar |

---

## Arquitetura e fluxo

```text
[Usuário]
  ├──► VerificadorDeVersoes.exe (Tkinter/ttk · janela nativa, sem navegador)
  └──► verificar-versoes (CLI interativa · --arquivo · --instalados · --json · --gui)
                │
                ▼
      [Motor verificar_versoes.py (Python 3.11+ · stdlib)]
        ├── Catálogo & Versões ──► HTTPS: endoflife.date · PyPI · npm (paralelo)
        ├── Descoberta Local   ──► PATH: Python, PostgreSQL, Node.js, npm, Git, Docker, Go, PHP, Ruby, Rust, .NET
        ├── Fragilidades (CVE) ──► HTTPS: OSV (PyPI/npm) + NVD/CPE (ferramentas)
        └── Ações & Saída      ──► Tabela / Cards · JSON / TXT · GitHub Actions · Atualização confirmada
```

---

## Interface Desktop (`.exe`) e Modo CLI

### 1. Aplicativo Desktop (`.exe`, sem contato com navegador)

- **Pesquisa + Menu Suspenso:** filtre por categoria (Linguagens, Bancos de dados, Frameworks, Infraestrutura, SOs), digite para filtrar instantaneamente o menu suspenso ou pesquise qualquer pacote direto no `endoflife.date`, `pypi:<pacote>` ou `npm:<pacote>`.
- **Pré-visualização instantânea:** ao selecionar um pacote no menu suspenso, a versão mais recente (LTS ou estável) é consultada automaticamente e sugerida como exemplo.
- **Verificação em 1 clique:** verifique um único pacote imediatamente, monte uma lista personalizada, abra qualquer `versoes.toml` ou audite todas as ferramentas de desenvolvimento instaladas na máquina.
- **Painel de resultados e CVEs:** cards de resumo (`Total`, `OK`, `AVISO`, `CRÍTICO`, `CVEs`), tabela com destaque por severidade, painel de detalhes com alertas e vulnerabilidades (CVSS/CWE/link), exportação em `.json`/`.txt`, cópia de resumo e diálogo de atualização seletiva com confirmação explícita.

### 2. Modo CLI (mantido integralmente)

```bash
verificar-versoes                  # menu interativo no terminal
verificar-versoes --gui            # abre a interface desktop nativa
verificar-versoes --arquivo        # verifica os pacotes do versoes.toml
verificar-versoes -c outro.toml    # verifica outro arquivo TOML
verificar-versoes --instalados     # descobre e verifica ferramentas instaladas
verificar-versoes --instalados --json
verificar-versoes --version
```

### Alertas e códigos de saída (cron e CI)

| Nível | Código de saída | Quando ocorre | Exemplo |
| --- | --- | --- | --- |
| **OK** | `0` | Versão em dia, suportada e sem vulnerabilidades conhecidas | Node.js `26.13.0` |
| **AVISO** | `1` | Atualização intermediária (PyPI/npm), versão não-LTS, EOL em `< 180` dias ou fonte indisponível | `requests 2.31 → 2.32.5` |
| **CRÍTICO** | `2` | Atualização grande, correção disponível, versão EOL/inválida ou **CVE conhecida (OSV/NVD)** | PostgreSQL `16 → 18.6` ou `16.10 → 16.15` |

> Para verificar correções de patch e CVEs (OSV/NVD), informe a **versão completa** (ex.: `16.10` ou `2.32.5`, e não apenas `16` ou `2`).

---

## Segurança e privacidade

A política de segurança completa está documentada em [SECURITY.md](SECURITY.md):

- **Sem navegador e sem porta local:** o app desktop roda como janela nativa do sistema operacional, eliminando superfícies de ataque de servidores HTTP locais.
- **Consultas exclusivamente HTTPS:** sem telemetria e sem envio de dados pessoais; apenas os identificadores consultados são enviados às APIs oficiais.
- **Atualizações sempre confirmadas:** comandos de upgrade (`winget`, `apt-get`, `brew`, `npm`) são montados em lista de argumentos (sem `shell=True`) e exigem confirmação explícita antes de rodar.
- **Relato responsável:** nunca abra issue pública para falhas de segurança — siga as instruções de [SECURITY.md](SECURITY.md).

---

## Estrutura do repositório

| Caminho | Conteúdo |
| --- | --- |
| [`VERSION`](VERSION) / [`CHANGELOG.md`](CHANGELOG.md) | Versionamento SemVer (`1.3.3`) e histórico de lançamentos |
| [`LICENSE`](LICENSE) / [`SECURITY.md`](SECURITY.md) | Licença MIT (Gustavo Ribeiro) e política de segurança |
| [`verificar_versoes.py`](verificar_versoes.py) | Motor principal, consultas online (endoflife/PyPI/npm/OSV/NVD), CLI interativa e modo automatizado |
| [`verificador_gui.py`](verificador_gui.py) | Interface Desktop nativa Tkinter/ttk (sem navegador) + helpers testáveis offline |
| [`test_verificar_versoes.py`](test_verificar_versoes.py) | Suíte de testes unitários offline (motor + helpers GUI + sincronização de versão) |
| [`versoes.toml`](versoes.toml) | Manifesto de exemplo para verificação em lote (`--arquivo` ou botão Abrir na GUI) |
| [`build_exe.ps1`](build_exe.ps1) / [`verificador_versoes.spec`](verificador_versoes.spec) | Script PowerShell e especificação PyInstaller para gerar `VerificadorDeVersoes.exe` |
| [`build_deb.sh`](build_deb.sh) | Script Linux (`dpkg-deb`) para empacotar `verificador-versoes_<versao>_all.deb` (GUI + CLI + `.desktop`) |
| [`instalar.sh`](instalar.sh) / [`instalar.ps1`](instalar.ps1) / [`verificar-versoes.cmd`](verificar-versoes.cmd) | Instaladores do comando `verificar-versoes` no Linux/macOS e Windows |
| [`.github/workflows/build-exe.yml`](.github/workflows/build-exe.yml) | Pipeline CI/CD Windows + Linux que testa, compila `.exe` e `.deb` e publica nas Releases |
| [`assets/banner.svg`](assets/banner.svg) / [`assets/icon.svg`](assets/icon.svg) | Banner visual e ícone do aplicativo |
| [`docs/README.md`](docs/README.md) | Índice de documentação operacional |

---

## Validação local, compilação do `.exe` e implantação

### 1. Executar testes offline (Python 3.11+)

```bash
python3 -m unittest -v
```

### 2. Instalar a CLI (Linux, macOS e Windows)

- **Linux / macOS:**
  ```bash
  git clone https://github.com/GutoD4C/verificador-versoes.git
  cd verificador-versoes
  ./instalar.sh
  ```
- **Windows (PowerShell):**
  ```powershell
  git clone https://github.com/GutoD4C/verificador-versoes.git
  cd verificador-versoes
  powershell -ExecutionPolicy Bypass -File .\instalar.ps1
  ```

### 3. Compilar e instalar pacotes (`.exe` no Windows e `.deb` no Linux)

- **Windows (`.exe` nativo sem navegador):**
  ```powershell
  powershell -ExecutionPolicy Bypass -File .\build_exe.ps1 -IncluirCLI
  ```
  Gera `dist\VerificadorDeVersoes.exe` (desktop nativo sem console e sem navegador) e `dist\verificar-versoes-cli.exe` (CLI).

- **Linux Debian/Ubuntu (`.deb` com GUI + CLI + atalho no menu):**
  ```bash
  ./build_deb.sh
  sudo apt install ./dist/verificador-versoes_1.3.3_all.deb
  ```
  Instala automaticamente `python3-tk`, os comandos `verificar-versoes` (CLI) e `verificador-versoes-gui` (Desktop) e o atalho **Verificador de Versões** no menu de aplicativos.

Ao publicar uma tag `v*` no GitHub, o workflow [`.github/workflows/build-exe.yml`](.github/workflows/build-exe.yml) compila automaticamente `VerificadorDeVersoes.exe`, `verificar-versoes-cli.exe` e `verificador-versoes_<versao>_all.deb` e anexa todos à Release.

---

## Documentação

Consulte o índice em [docs/README.md](docs/README.md):

- [Política de Segurança (`SECURITY.md`)](SECURITY.md)
- [Histórico de Alterações (`CHANGELOG.md`)](CHANGELOG.md)
- [Exemplo de configuração (`versoes.toml`)](versoes.toml)

---

## Licença

Este projeto é licenciado sob a **Licença MIT** — `Copyright (c) 2026 Gustavo Ribeiro`. Consulte o texto completo em [`LICENSE`](LICENSE).
