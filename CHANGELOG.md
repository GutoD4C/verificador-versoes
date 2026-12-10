# Changelog — Verificador de Versões

Todas as alterações relevantes do **Verificador de Versões** são registradas neste arquivo seguindo [Versionamento Semântico (SemVer)](https://semver.org/lang/pt-BR/).

## [1.3.3] — 2026-12-10

### Segurança
- **Validação estrita de URLs HTTPS e lista de hosts oficiais (`validar_url_https`):** todas as requisições de `buscar_json` e `_post_json` agora validam explicitamente esquema `https://`, ausência de credenciais embutidas e host permitido (`endoflife.date`, `pypi.org`, `registry.npmjs.org`, `api.osv.dev` e `services.nvd.nist.gov`).
- **Sanitização e codificação de identificadores de pacote (`codificar_identificador`):** impede *path traversal* (`..`), *query/fragment injection* (`?`, `#`) e espaços nos identificadores interpolados em URLs de consulta.
- **Testes unitários de segurança (`TestSegurancaRede`):** cobertura offline para rejeição de esquemas não-HTTPS, hosts externos e identificadores malformados.

### Documentação
- Incluído `build_deb.sh` no escopo formal de [`SECURITY.md`](SECURITY.md).

## [1.3.2] — 2026-12-08

### Corrigido
- **Captura de código de saída no `build_exe.ps1`:** redirecionada a saída de `Invoke-Python` para `Out-Host` para evitar que linhas de `stdout` dos testes contaminassem o valor retornado de `$LASTEXITCODE` no PowerShell.

## [1.3.1] — 2026-12-08

### Adicionado
- **Empacotamento Linux `.deb` (`build_deb.sh` + `assets/icon.svg`):** gera `verificador-versoes_<versao>_all.deb` com dependência declarada de `python3 (>= 3.11)` e `python3-tk`, comandos `verificar-versoes` (CLI) e `verificador-versoes-gui` (Desktop), ícone SVG e entrada `.desktop` no menu de aplicativos.
- **Job Linux `.deb` no GitHub Actions (`.github/workflows/build-exe.yml`):** compila e anexa `verificador-versoes_<versao>_all.deb` às releases automaticamente ao lado de `VerificadorDeVersoes.exe` e `verificar-versoes-cli.exe`.

### Corrigido
- **Detecção de Python no `build_exe.ps1`:** prioriza `python` do PATH (ambiente `setup-python` no Windows/CI) antes do launcher `py` e valida explicitamente a criação de `dist\VerificadorDeVersoes.exe` e `dist\verificar-versoes-cli.exe`.

## [1.3.0] — 2026-12-08

### Adicionado
- **Interface Desktop nativa (`verificador_gui.py` / `VerificadorDeVersoes.exe`) sem navegador:**
  - Janela nativa Tkinter/ttk com tema escuro moderno, sem servidor local nem dependência de navegador.
  - **Pesquisa em tempo real e menu suspenso (Combobox)** com filtro por categoria, busca online (`endoflife.date`, `pypi:pacote`, `npm:pacote`) e pré-visualização da versão mais recente/LTS ao selecionar um pacote.
  - **Verificação rápida (1 clique)** de pacote único, montagem de lista personalizada, abertura/verificação de arquivo `versoes.toml` e verificação das ferramentas de desenvolvimento instaladas na máquina.
  - **Painel de resultados interativo** com cards de resumo (`Total`, `OK`, `AVISO`, `CRÍTICO`, `CVEs`), tabela ordenável com destaque de severidade, painel de detalhes de alertas e fragilidades (OSV + NVD), exportação em JSON/TXT, cópia rápida de resumo e atualização seletiva com janela de confirmação explícita.
- **Flag `--gui` na CLI (`verificar_versoes.py`):** permite abrir o aplicativo desktop diretamente a partir do terminal mantendo integralmente o modo CLI interativo e automatizado.
- **Empacotamento Windows `.exe`:** adicionados `build_exe.ps1`, `verificador_versoes.spec` e workflow GitHub Actions (`.github/workflows/build-exe.yml`) para compilar automaticamente `VerificadorDeVersoes.exe` (GUI sem console) e `verificar-versoes-cli.exe` em `windows-latest` e anexá-los às releases.
- **Padronização documental e governança (modelo Guardião de Rede):**
  - `VERSION` (`1.3.0`), `LICENSE` (MIT — Gustavo Ribeiro), `SECURITY.md`, `CHANGELOG.md`, `assets/banner.svg` e `docs/README.md`.
- **Novos testes offline:** cobertura para helpers da interface desktop (filtragem do menu suspenso, resumo de métricas, exportação de relatório e plano de atualização) e sincronização de `VERSION`.

### Alterado
- **`README.md` reestruturado** no padrão visual e documental do repositório `guardiao-de-rede`, com banner centralizado, barra de links rápidos, tabela de camadas/recursos, diagrama de arquitetura, guia da interface desktop (`.exe`) e da CLI, segurança, estrutura do repositório e validação/compilação.
- **Resolução de recursos compatível com PyInstaller (`_MEIPASS`):** leitura de `VERSION` e `versoes.toml` funciona tanto em execução direta quanto empacotada em `.exe`.

## [1.2.1] — 2026-11-30

### Alterado
- Log de vulnerabilidades resumido a uma CVE por ferramenta, com descrição de uma linha; os detalhes completos continuam disponíveis em `--json`.
- Corrigida a atualização via `apt` para incluir os pacotes instalados da ferramenta, incluindo servidor e cliente do PostgreSQL.
- Adicionada a seleção `t` para atualizar todas as ferramentas oferecidas.

## [1.2.0] — 2026-11-30

### Adicionado
- Consulta NVD/CPE para ferramentas sem ecossistema OSV, incluindo CVE, severidade, pontuação CVSS, CWE, fonte e link.
- Seleção interativa de ferramentas desatualizadas e confirmação dos comandos antes de atualizar pelo gerenciador detectado.

## [1.1.0] — 2026-11-30

### Adicionado
- Modo `--instalados` (e terceira opção do menu interativo) para descobrir e verificar linguagens, bancos de dados e ferramentas do ambiente de desenvolvimento.
- Compatibilidade com `--json` e relato de falhas de descoberta sem interromper os demais ecossistemas.

## [1.0.1] — 2026-11-30

### Adicionado
- Consulta de vulnerabilidades conhecidas no OSV para versões completas de pacotes PyPI e npm.
- Seção “Log de possíveis fragilidades” no relatório, na saída JSON e nas anotações do GitHub Actions.
- Opção `--version` e testes offline para severidade, fragilidades e versões incompletas.
