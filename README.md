# Verificador de versões

Script básico que compara três versões de cada pacote (PostgreSQL, Python, Node.js etc.):

| Versão | De onde vem |
|---|---|
| **Definida** | o que o projeto adota, no arquivo `versoes.toml` |
| **Instalada** | o comando de versão do programa nesta máquina (ex.: `psql --version`) |
| **Mais recente** | [endoflife.date](https://endoflife.date), [PyPI](https://pypi.org) ou [npm](https://www.npmjs.com), consultados na hora |

Ele emite um alerta quando encontra incompatibilidade, versão sem suporte ou atualização disponível.

Precisa só do **Python 3.11 ou superior**, sem dependências externas.

## Como usar

```bash
python3 verificar_versoes.py                    # verifica tudo (definida x instalada x mais recente)
python3 verificar_versoes.py --sem-instaladas   # só definida x mais recente (útil em CI)
python3 verificar_versoes.py --json             # saída em JSON
python3 verificar_versoes.py -c outro.toml      # outro arquivo de configuração
```

O relatório informa a **data-base** (data e hora da consulta) e as **fontes** usadas.

## Alertas

| Nível | Quando |
|---|---|
| **CRÍTICO** | a versão instalada é de outro ciclo que a definida (**INCOMPATÍVEL**), ou a versão está sem suporte (**EOL**) |
| **AVISO** | a definida está atrás da LTS ou estável mais recente; o suporte acaba em menos de 180 dias; a instalada é anterior à definida exata; o pacote não está instalado; a fonte está indisponível |
| **INFO** | há uma correção (patch) no mesmo ciclo |

**Recomendada** é a LTS mais recente quando o produto tem LTS (ex.: Node.js). Quando não tem (ex.: Python, PostgreSQL), é a estável mais recente com suporte.

### Código de saída (para cron e CI)

| Código | Significado |
|---|---|
| `0` | tudo OK, ou só INFO |
| `1` | há AVISO |
| `2` | há CRÍTICO (incompatibilidade ou EOL) |

## Configuração (`versoes.toml`)

```toml
[[pacote]]
nome = "PostgreSQL"              # nome no relatório
fonte = "endoflife"              # endoflife | pypi | npm
id = "postgresql"                # slug/nome na fonte
definida = "18"                  # "18" aceita qualquer 18.x; "18.6" exige 18.6 ou superior
comando = ["psql", "--version"]  # opcional: como ler a versão instalada
```

Os slugs do endoflife.date estão em <https://endoflife.date/api/v1/products/>. Alguns exemplos: `python`, `postgresql`, `nodejs`, `docker-engine`, `nginx`, `redis`, `mysql`, `ubuntu`.

> **PostgreSQL:** `psql --version` informa a versão do **cliente**. Para a versão do servidor, use por exemplo
> `comando = ["psql", "-tAc", "SHOW server_version"]` com acesso ao banco configurado.

## Testes

```bash
python3 -m unittest -v
```

Os testes rodam offline e cobrem a lógica de comparação.
