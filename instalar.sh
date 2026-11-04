#!/usr/bin/env bash
# Instala o comando "verificar-versoes" para o usuário atual (sem sudo).
# Depois disso, basta digitar no terminal:  verificar-versoes
set -euo pipefail

PASTA="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DESTINO="${HOME}/.local/bin"

python3 -c 'import sys; sys.exit(sys.version_info < (3, 11))' \
  || { echo "Erro: é preciso Python 3.11 ou superior." >&2; exit 1; }

mkdir -p "$DESTINO"
chmod +x "$PASTA/verificar_versoes.py"
ln -sf "$PASTA/verificar_versoes.py" "$DESTINO/verificar-versoes"
echo "Instalado: $DESTINO/verificar-versoes -> $PASTA/verificar_versoes.py"

case ":$PATH:" in
  *":$DESTINO:"*) echo "Pronto. Rode no terminal:  verificar-versoes" ;;
  *) echo "Atenção: $DESTINO não está no PATH. Adicione ao ~/.bashrc:"
     echo "  export PATH=\"\$HOME/.local/bin:\$PATH\""
     echo "e abra um novo terminal. Depois rode:  verificar-versoes" ;;
esac
