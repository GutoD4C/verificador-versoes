# Verificador de versões

**Versão atual: 1.2.1**

Script básico que compara, para cada pacote (PostgreSQL, Python, Node.js etc.):

| Versão | De onde vem |
|---|---|
| **Definida** | o que o projeto adota, no arquivo `versoes.toml` |
| **Mais recente** | consultada na hora no [endoflife.date](https://endoflife.date), [PyPI](https://pypi.org) ou [npm](https://www.npmjs.com) |

A coluna **Mais recente** mostra a **LTS** mais recente quando o produto tem LTS (ex.: Node.js, Django). Quando não tem (ex.: Python, PostgreSQL), mostra a versão estável mais recente, marcada como **"sem LTS"**.

Precisa só do **Python 3.11 ou superior**, sem dependências externas.

## Instalação (uma vez)

### Linux e macOS

```bash
git clone https://github.com/GutoD4C/verificador-versoes.git
cd verificador-versoes
./instalar.sh
```

O `instalar.sh` cria o comando `verificar-versoes` em `~/.local/bin`, sem precisar de sudo.

### Windows (10 ou 11)

1. Instale o **Python 3.11 ou superior** em <https://www.python.org/downloads/>. Na instalação, marque **"Add python.exe to PATH"**.
2. Baixe o repositório: `git clone https://github.com/GutoD4C/verificador-versoes.git`. Se não tiver o Git, use **Code > Download ZIP** no GitHub e extraia a pasta.
3. Abra o **PowerShell** na pasta do repositório e rode:

   ```powershell
   powershell -ExecutionPolicy Bypass -File .\instalar.ps1
   ```

4. **Feche e abra o terminal** e rode `verificar-versoes`.

O `instalar.ps1` coloca a pasta do repositório no PATH do usuário, sem precisar de administrador. Nessa pasta está o `verificar-versoes.cmd`, que é o comando em si. O parâmetro `-ExecutionPolicy Bypass` vale só para essa execução: o Windows bloqueia scripts do PowerShell por padrão.

**Observações para Windows:**
- **Terminal:** prefira o **Windows Terminal**, que é o padrão no Windows 11. As cores também funcionam no prompt antigo do Windows 10.
- **Pasta do repositório:** não mova nem apague a pasta depois de instalar. Se mover, rode o `instalar.ps1` de novo na pasta nova.
- **Sem instalar:** dá para rodar direto com `py verificar_versoes.py` dentro da pasta.
- **Remover o comando:** apague a pasta do repositório da variável PATH do usuário (Configurações > Sistema > Sobre > Configurações avançadas do sistema > Variáveis de Ambiente).

## Como usar

Em qualquer pasta do terminal, rode **um único comando**:

```bash
verificar-versoes
```

### Dados sempre online

Nada fica fixo no código. A cada execução, o programa busca nas fontes oficiais:
- os nomes dos pacotes e a lista de pesquisa ([endoflife.date](https://endoflife.date), [PyPI](https://pypi.org), [npm](https://www.npmjs.com));
- as versões com suporte, a mais recente, a LTS e o fim do suporte;
- o exemplo de versão mostrado na pergunta.

O código só guarda **quais** pacotes aparecem na biblioteca e em qual grupo. Se algum deixar de existir na fonte, ele some da lista automaticamente. Sem internet, o programa avisa e encerra.

### Sem interação (arquivo `versoes.toml`)

Para agendamentos e CI, use a lista fixa do arquivo:

```bash
verificar-versoes --arquivo        # verifica os pacotes do versoes.toml
verificar-versoes --json           # o mesmo, em JSON
verificar-versoes -c outro.toml    # outro arquivo
```

### Verificar os pacotes instalados

Para descobrir automaticamente os pacotes do ambiente e comparar cada versão
instalada com a publicação mais recente:

```bash
verificar-versoes --instalados
verificar-versoes --instalados --json
```

No menu interativo, a mesma função aparece como a terceira opção:

```text
1) Consultar a biblioteca (pacotes mais usados)
2) Pesquisar diretamente
3) Verificar ferramentas de desenvolvimento instaladas
```

Esse modo examina apenas ferramentas que interferem diretamente no ambiente de
desenvolvimento: **Python, PostgreSQL, Node.js, npm, Git, Docker Engine, Go, PHP,
Ruby, Rust e .NET**. Só entram no relatório as ferramentas realmente encontradas
no computador; bibliotecas internas do Python e pacotes do sistema operacional não
são listados.

Depois da verificação interativa, o programa permite selecionar individualmente as
ferramentas desatualizadas. Antes de executar, mostra os comandos e exige uma segunda
confirmação. São usados o gerenciador detectado (`apt`, Homebrew, winget ou npm) e o
pacote proprietário do executável quando ele pode ser identificado com segurança.
O gerenciador instala a melhor versão disponível nos repositórios configurados no
sistema, que pode ser anterior à versão mais recente indicada pela fonte online.

O relatório informa a **data-base** (data e hora da consulta) e as **fontes** usadas.

Ao final, o **log de possíveis fragilidades** consulta o banco público
[OSV](https://osv.dev) para versões completas de pacotes PyPI e npm e o
[NVD](https://nvd.nist.gov) por CPE explícito para ferramentas como Python,
PostgreSQL, Node.js e Git. Uma
vulnerabilidade conhecida torna o resultado **CRÍTICO** e inclui o identificador,
a severidade disponível e o link do registro. A mensagem “nenhuma vulnerabilidade
conhecida” não garante que a versão esteja livre de falhas.

Produtos consultados pelo `endoflife.date` não são associados automaticamente a
um ecossistema OSV, pois uma correspondência apenas pelo nome poderia gerar falsos
positivos. O log deixa essa limitação explícita. Versões incompletas (por exemplo,
apenas `2`) também não são consultadas; informe a versão completa (`2.32.5`).

## Alertas

| Nível | Quando | Exemplo |
|---|---|---|
| **CRÍTICO** | **atualização grande**: existe uma versão principal mais nova | PostgreSQL 16 → 18.6 |
| **CRÍTICO** | **correção disponível** dentro da mesma versão | PostgreSQL 16.10 → 16.15 |
| **CRÍTICO** | versão **sem suporte (EOL)** ou inválida | PostgreSQL 13 |
| **AVISO** | atualização intermediária (PyPI/npm, ex.: 2.31 → 2.32.5); produto tem LTS e a versão não é LTS; suporte acaba em menos de 180 dias; fonte indisponível | |

Para checar correções, informe a **versão completa** (ex.: `16.10`, e não só `16`).

### Código de saída (para cron e CI)

| Código | Significado |
|---|---|
| `0` | tudo OK |
| `1` | há AVISO |
| `2` | há CRÍTICO (atualização grande, correção disponível, EOL ou versão inválida) |

## Configuração do modo `--arquivo` (`versoes.toml`)

```toml
[[pacote]]
nome = "Node.js"     # nome no relatório
fonte = "endoflife"  # endoflife | pypi | npm
id = "nodejs"        # slug/nome na fonte
definida = "26"      # ciclo ("26") ou versão exata ("26.13.0")
```

Os slugs do endoflife.date estão em <https://endoflife.date/api/v1/products/>. Alguns exemplos: `python`, `postgresql`, `nodejs`, `django`, `docker-engine`, `nginx`, `redis`, `mysql`, `ubuntu`.

Só o endoflife.date informa LTS. Pacotes com fonte `pypi` ou `npm` mostram a estável mais recente, marcada como "sem LTS". Se o produto existir no endoflife.date, prefira essa fonte, como já é feito com o Django.

## Testes

```bash
python3 -m unittest -v
```

Os testes rodam offline e cobrem a lógica de comparação.

## Histórico de alterações

### 1.2.1

- Log de vulnerabilidades resumido a uma CVE por ferramenta, com descrição de
  uma linha; os detalhes completos continuam disponíveis em `--json`.
- Corrigida a atualização via `apt` para incluir os pacotes instalados da ferramenta,
  incluindo servidor e cliente do PostgreSQL.
- Adicionada a seleção `t` para atualizar todas as ferramentas oferecidas.

### 1.2.0

- Adicionada consulta NVD/CPE para ferramentas sem ecossistema OSV, incluindo
  CVE, severidade, pontuação CVSS, CWE, fonte e link.
- Adicionada seleção interativa de ferramentas desatualizadas e confirmação dos
  comandos antes de atualizar pelo gerenciador detectado.

### 1.1.0

- Adicionado `--instalados` para descobrir e verificar linguagens, bancos de dados
  e ferramentas que compõem o ambiente de desenvolvimento.
- O modo pode ser combinado com `--json` e informa falhas de descoberta sem
  interromper os demais ecossistemas.

### 1.0.1

- Adicionada consulta de vulnerabilidades conhecidas no OSV para versões completas
  de pacotes PyPI e npm.
- Adicionado o “Log de possíveis fragilidades (OSV)” ao final do relatório, com
  identificador, severidade, resumo e link da vulnerabilidade.
- Vulnerabilidades conhecidas agora definem o status e o código de saída como
  **CRÍTICO**.
- As fragilidades também são incluídas na saída JSON e nas anotações do GitHub
  Actions.
- Consultas sem correspondência segura no OSV, versões incompletas e falhas de
  conexão são informadas explicitamente sem gerar falsos positivos.
- Adicionada a opção `--version` e atualizado o identificador enviado nas consultas
  HTTP para `verificador-versoes/1.0.1`.
- Adicionados testes offline para severidade, preenchimento das fragilidades,
  versões incompletas e versão do programa.
