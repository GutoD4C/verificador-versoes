# Verificador de versões

Script básico que compara, para cada pacote (PostgreSQL, Python, Node.js etc.):

| Versão | De onde vem |
|---|---|
| **Definida** | o que o projeto adota, no arquivo `versoes.toml` |
| **Mais recente** | [endoflife.date](https://endoflife.date), [PyPI](https://pypi.org) ou [npm](https://www.npmjs.com), consultados na hora |

Ele emite um alerta quando a versão definida está desatualizada, sem suporte (EOL) ou perto do fim do suporte.

Precisa só do **Python 3.11 ou superior**, sem dependências externas.

## Como usar

```bash
python3 verificar_versoes.py                # relatório no terminal
python3 verificar_versoes.py --json         # saída em JSON
python3 verificar_versoes.py -c outro.toml  # outro arquivo de configuração
```

O relatório informa a **data-base** (data e hora da consulta) e as **fontes** usadas.

## Alertas

| Nível | Quando |
|---|---|
| **CRÍTICO** | a versão definida está sem suporte (**EOL**) ou é inválida |
| **AVISO** | a definida está atrás da LTS ou estável mais recente; o suporte acaba em menos de 180 dias; a fonte está indisponível |
| **INFO** | há uma correção (patch) no mesmo ciclo da versão definida |

**Mais recente** é a LTS mais recente quando o produto tem LTS (ex.: Node.js). Quando não tem (ex.: Python, PostgreSQL), é a estável mais recente com suporte.

### Código de saída (para cron e CI)

| Código | Significado |
|---|---|
| `0` | tudo OK, ou só INFO |
| `1` | há AVISO |
| `2` | há CRÍTICO (EOL ou versão inválida) |

## Configuração (`versoes.toml`)

```toml
[[pacote]]
nome = "PostgreSQL"   # nome no relatório
fonte = "endoflife"   # endoflife | pypi | npm
id = "postgresql"     # slug/nome na fonte
definida = "18"       # ciclo ("18") ou versão exata ("18.6")
```

Os slugs do endoflife.date estão em <https://endoflife.date/api/v1/products/>. Alguns exemplos: `python`, `postgresql`, `nodejs`, `docker-engine`, `nginx`, `redis`, `mysql`, `ubuntu`.

## Testes

```bash
python3 -m unittest -v
```

Os testes rodam offline e cobrem a lógica de comparação.
