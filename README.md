# Verificador de versões

Script básico que compara, para cada pacote (PostgreSQL, Python, Node.js etc.):

| Versão | De onde vem |
|---|---|
| **Definida** | o que o projeto adota, no arquivo `versoes.toml` |
| **Mais recente** | consultada na hora no [endoflife.date](https://endoflife.date), [PyPI](https://pypi.org) ou [npm](https://www.npmjs.com) |

A coluna **Mais recente** mostra a **LTS** mais recente quando o produto tem LTS (ex.: Node.js, Django). Quando não tem (ex.: Python, PostgreSQL), mostra a versão estável mais recente, marcada como **"sem LTS"**.

Precisa só do **Python 3.11 ou superior**, sem dependências externas.

## Instalação (uma vez)

```bash
git clone https://github.com/GutoD4C/verificador-versoes.git
cd verificador-versoes
./instalar.sh
```

O `instalar.sh` cria o comando `verificar-versoes` em `~/.local/bin`, sem precisar de sudo.

## Como usar

Em qualquer pasta do terminal, rode **um único comando**:

```bash
verificar-versoes
```

Opções:

```bash
verificar-versoes --json          # saída em JSON
verificar-versoes -c outro.toml   # outro arquivo de configuração
```

O relatório informa a **data-base** (data e hora da consulta) e as **fontes** usadas. Por padrão, ele lê o `versoes.toml` da pasta do repositório.

## Alertas

| Nível | Quando |
|---|---|
| **CRÍTICO** | a versão definida está sem suporte (**EOL**) ou é inválida |
| **AVISO** | a definida está atrás da mais recente; o produto tem LTS e a definida não é LTS; o suporte acaba em menos de 180 dias; a fonte está indisponível |
| **INFO** | há uma correção (patch) no mesmo ciclo da versão definida |

### Código de saída (para cron e CI)

| Código | Significado |
|---|---|
| `0` | tudo OK, ou só INFO |
| `1` | há AVISO |
| `2` | há CRÍTICO (EOL ou versão inválida) |

## Configuração (`versoes.toml`)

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
