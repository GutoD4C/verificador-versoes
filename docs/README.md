# Documentação — Verificador de Versões

Índice rápido da documentação operacional e técnica do projeto **Verificador de Versões**.

## Guias principais

| Documento | Conteúdo |
| --- | --- |
| [`README.md`](../README.md) | Visão geral, recursos, arquitetura, uso do aplicativo desktop (`.exe`) e da CLI |
| [`SECURITY.md`](../SECURITY.md) | Política de segurança, modelo de ameaças, relato responsável e checklist de *hardening* |
| [`CHANGELOG.md`](../CHANGELOG.md) | Histórico de versões SemVer |
| [`LICENSE`](../LICENSE) | Licença MIT (`Gustavo Ribeiro`) |
| [`versoes.toml`](../versoes.toml) | Exemplo de manifesto declarativo de versões para auditoria e CI |

## Referência rápida de execução

### Aplicativo Desktop (`.exe`, sem navegador)
- No Windows, execute `VerificadorDeVersoes.exe` (gerado via `build_exe.ps1` ou baixado da aba **Releases**).
- A partir do código-fonte (Windows/Linux/macOS com Tkinter):
  ```bash
  python3 verificador_gui.py
  # ou pela CLI:
  verificar-versoes --gui
  ```

### Linha de comando (CLI)
```bash
verificar-versoes                  # menu interativo
verificar-versoes --arquivo        # verifica versoes.toml
verificar-versoes -c outro.toml    # verifica outro arquivo TOML
verificar-versoes --instalados     # descobre e verifica ferramentas de dev instaladas
verificar-versoes --json           # saída estruturada em JSON
verificar-versoes --version        # exibe a versão atual
```

## Compilação dos pacotes (`.exe` Windows e `.deb` Linux)

No Windows (PowerShell):
```powershell
powershell -ExecutionPolicy Bypass -File .\build_exe.ps1 -IncluirCLI
```
Gera `dist\VerificadorDeVersoes.exe` (janela nativa sem console e sem navegador) e `dist\verificar-versoes-cli.exe`.

No Linux (Debian/Ubuntu):
```bash
./build_deb.sh
sudo apt install ./dist/verificador-versoes_1.3.3_all.deb
```
Gera `dist/verificador-versoes_1.3.3_all.deb` com CLI (`verificar-versoes`), GUI (`verificador-versoes-gui`), ícone e atalho `.desktop`.
