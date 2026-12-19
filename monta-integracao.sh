#!/usr/bin/env bash
# Poe a pagina dentro da integracao do Home Assistant: custom_components/homelauncher fica pronta para copiar.
set -euo pipefail
cd "$(dirname "$0")"
web=custom_components/homelauncher/web
rm -rf "$web"; mkdir -p "$web/fonts"
cp index.html "$web/"; cp fonts/*.ttf fonts/OFL-*.txt "$web/fonts/"
echo "pronto: copie custom_components/homelauncher para a pasta custom_components do Home Assistant"
