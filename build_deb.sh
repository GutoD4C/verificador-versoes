#!/usr/bin/env bash
# Empacota o Verificador de Versões (Desktop nativo Tkinter + CLI) em um arquivo .deb para Debian/Ubuntu.
# Uso: ./build_deb.sh
set -euo pipefail

RAIZ="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
VERSAO="$(tr -d '[:space:]' < "$RAIZ/VERSION")"
PACOTE="verificador-versoes"
ARQ="all"
SAIDA="$RAIZ/dist/${PACOTE}_${VERSAO}_${ARQ}.deb"
STAGE="$RAIZ/build/deb-pkg"

command -v dpkg-deb >/dev/null 2>&1 || {
  echo "Erro: 'dpkg-deb' não encontrado. Instale o pacote dpkg." >&2
  exit 1
}

echo "Executando testes unitários offline..."
(cd "$RAIZ" && python3 -m unittest -v)

rm -rf "$STAGE"
mkdir -p \
  "$STAGE/DEBIAN" \
  "$STAGE/usr/share/$PACOTE/assets" \
  "$STAGE/usr/bin" \
  "$STAGE/usr/share/applications" \
  "$STAGE/usr/share/icons/hicolor/scalable/apps" \
  "$RAIZ/dist"

# Arquivos da aplicação
install -m 0644 "$RAIZ/verificar_versoes.py" "$STAGE/usr/share/$PACOTE/verificar_versoes.py"
install -m 0644 "$RAIZ/verificador_gui.py"   "$STAGE/usr/share/$PACOTE/verificador_gui.py"
install -m 0644 "$RAIZ/versoes.toml"         "$STAGE/usr/share/$PACOTE/versoes.toml"
install -m 0644 "$RAIZ/VERSION"              "$STAGE/usr/share/$PACOTE/VERSION"
install -m 0644 "$RAIZ/LICENSE"              "$STAGE/usr/share/$PACOTE/LICENSE"
install -m 0644 "$RAIZ/assets/banner.svg"    "$STAGE/usr/share/$PACOTE/assets/banner.svg"
install -m 0644 "$RAIZ/assets/icon.svg"      "$STAGE/usr/share/icons/hicolor/scalable/apps/$PACOTE.svg"

# Comando CLI: verificar-versoes
cat > "$STAGE/usr/bin/verificar-versoes" <<'EOF'
#!/usr/bin/env sh
exec python3 /usr/share/verificador-versoes/verificar_versoes.py "$@"
EOF
chmod 0755 "$STAGE/usr/bin/verificar-versoes"

# Comando Desktop GUI: verificador-versoes-gui
cat > "$STAGE/usr/bin/verificador-versoes-gui" <<'EOF'
#!/usr/bin/env sh
exec python3 /usr/share/verificador-versoes/verificador_gui.py "$@"
EOF
chmod 0755 "$STAGE/usr/bin/verificador-versoes-gui"

# Atalho no menu de aplicativos Linux (.desktop)
cat > "$STAGE/usr/share/applications/$PACOTE.desktop" <<EOF
[Desktop Entry]
Version=1.0
Type=Application
Name=Verificador de Versões
GenericName=Auditor de Versões e CVEs
Comment=Compara versões definidas/instaladas com LTS/EOL e vulnerabilidades OSV + NVD (sem navegador)
Exec=/usr/bin/verificador-versoes-gui
Icon=$PACOTE
Terminal=false
Categories=Development;Utility;System;
Keywords=versoes;lts;eol;cve;osv;nvd;python;nodejs;postgresql;
EOF
chmod 0644 "$STAGE/usr/share/applications/$PACOTE.desktop"

# Metadados Debian
TAMANHO_KB="$(du -sk "$STAGE/usr" | awk '{print $1}')"
cat > "$STAGE/DEBIAN/control" <<EOF
Package: $PACOTE
Version: $VERSAO
Section: devel
Priority: optional
Architecture: $ARQ
Installed-Size: $TAMANHO_KB
Maintainer: Gustavo Ribeiro <gus95993@gmail.com>
Depends: python3 (>= 3.11), python3-tk
Homepage: https://github.com/GutoD4C/verificador-versoes
Description: Verificador de versões (Desktop nativo e CLI) com auditoria OSV + NVD
 Aplicativo desktop nativo (Tkinter/ttk, sem navegador) e CLI para comparar
 versões definidas, instaladas ou pesquisadas contra publicações oficiais
 (endoflife.date, PyPI e npm), com suporte a LTS/EOL e análise de
 vulnerabilidades conhecidas no OSV e no NVD.
EOF
chmod 0644 "$STAGE/DEBIAN/control"
find "$STAGE" -type d -exec chmod 0755 {} +

dpkg-deb --root-owner-group --build "$STAGE" "$SAIDA"
echo "Pacote gerado com sucesso: $SAIDA"
