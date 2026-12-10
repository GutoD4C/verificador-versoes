# Política de Segurança — Verificador de Versões

A confiabilidade na identificação de versões desatualizadas e vulnerabilidades conhecidas é parte central do **Verificador de Versões**. Este documento define quais versões recebem suporte, como reportar vulnerabilidades com responsabilidade e quais práticas de endurecimento (*hardening*) devem ser seguidas.

---

## 1. Versões suportadas

| Versão | Suporte a correções de segurança |
| --- | --- |
| `1.3.x` | Sim (versão atual — CLI + Desktop `.exe`) |
| `< 1.3.0` | Não |

---

## 2. Como reportar uma vulnerabilidade

**Não abra uma Issue pública** para relatar falhas de segurança, injeção de comandos na rotina de atualização, bypass de validação de versão/pacote ou exposição indevida de dados.

Use um dos canais privados abaixo:

1. **GitHub Security Advisories (preferencial):** na aba **Security → Advisories → Report a vulnerability** do repositório `GutoD4C/verificador-versoes`.
2. **Contato direto:** envie um e-mail para `gus95993@gmail.com` com o assunto `[SECURITY] Verificador de Versões — <resumo curto>`.

### O que incluir no relato
- Descrição clara do problema e impacto potencial.
- Passos mínimos para reprodução (com exemplos fictícios, sem expor segredos reais).
- Versão afetada (obtida via `verificar-versoes --version` ou exibida no topo do aplicativo desktop).
- Sugestão de mitigação ou correção, se houver.

### Prazos esperados
- **Confirmação de recebimento:** até 48 horas.
- **Triagem inicial e severidade:** até 5 dias úteis.
- **Correção e publicação de release:** priorizada conforme criticidade (falhas de execução de comandos ou integridade do executável têm prioridade imediata).

---

## 3. Modelo de segurança e garantias do projeto

- **Sem navegador e sem servidor HTTP local:** o modo desktop (`.exe` / `verificador_gui.py`) roda inteiramente como janela nativa Tkinter/ttk, sem expor portas locais nem depender de navegador.
- **Consultas exclusivamente HTTPS e somente leitura:** todas as consultas de catálogo, versões e vulnerabilidades usam HTTPS direto nas fontes oficiais (`endoflife.date`, `pypi.org`, `registry.npmjs.org`, `api.osv.dev` e `services.nvd.nist.gov`) com *timeout* fixo e sem envio de telemetria.
- **Execução de atualizações somente sob confirmação explícita:** nenhuma atualização de ferramenta via `winget`, `apt-get`, `brew` ou `npm` é disparada automaticamente; os comandos exatos são construídos em lista de argumentos (sem `shell=True`) a partir de mapeamentos fixos e exibidos para confirmação do usuário antes da execução.
- **Sem falsos positivos automáticos em CVEs:** consultas ao OSV exigem ecossistema explícito (`PyPI`/`npm`) e versão completa; consultas ao NVD usam CPE explícito verificado contra o produto alvo.
- **Privacidade por padrão:** nenhuma credencial, dado pessoal ou lista de pacotes é persistida em nuvem ou enviada a terceiros além dos identificadores de pacote consultados.

---

## 4. Checklist de endurecimento (*Hardening*)

1. **Use executáveis oficiais:** ao utilizar o `VerificadorDeVersoes.exe`, obtenha-o diretamente da aba **Releases** do repositório ou compile localmente com `build_exe.ps1`.
2. **Revise comandos antes de atualizar:** sempre confira a lista de comandos exibida antes de confirmar atualizações do sistema (`winget`/`apt`/`brew`/`npm`).
3. **Informe versões completas para auditoria de CVEs:** versões de ciclo (ex.: `18` ou `2`) verificam suporte e EOL, mas a verificação de vulnerabilidades OSV/NVD exige a versão exata (ex.: `18.6`, `2.32.5`).
4. **Integre em CI com código de saída:** use `verificar-versoes --arquivo` ou `--instalados` em pipelines automatizados tratando código `2` (`CRÍTICO`) como bloqueio de qualidade.
5. **Mantenha o Python e o ambiente atualizados:** ao rodar via fonte, utilize Python 3.11+ de origem oficial.

---

## 5. Escopo

- **Dentro do escopo:** motor CLI (`verificar_versoes.py`), interface desktop nativa (`verificador_gui.py`), scripts de instalação e empacotamento (`instalar.sh`, `instalar.ps1`, `build_exe.ps1`, `build_deb.sh`, `verificador_versoes.spec`) e workflow de build (`.github/workflows/build-exe.yml`).
- **Fora do escopo:** indisponibilidade ou dados incorretos publicados pelas APIs públicas externas (`endoflife.date`, PyPI, npm, OSV, NVD), vulnerabilidades nos gerenciadores de pacotes do sistema operacional ou no próprio runtime do sistema host.
