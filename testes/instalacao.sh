#!/bin/bash
# Sobe a imagem como a loja do LarOS faz e espera ficar saudavel. Uso (como root): testes/instalacao.sh IMAGEM
# O LarOS cria a pasta /config fechada (0700) e entrega ao "user:" do docker-compose.yml da loja.
set -u
img=$1; compose=${2:-$(dirname "$0")/../Apps/homelauncher/docker-compose.yml}
dono=$(sed -n 's/^ *user: *"\([0-9]*:[0-9]*\)".*/\1/p' "$compose")
[ -n "$dono" ] || { echo "FALHOU: o docker-compose.yml da loja precisa de user: com numeros"; exit 1; }
erros=0
testa() {   # nome, dono da pasta, tem casa.json?
  local d n=hl-teste-$$ s=; d=$(mktemp -d); mkdir "$d/config"
  [ "$3" = sim ] && echo '{"comodos":{}}' > "$d/config/casa.json"
  chown -R "$2" "$d/config"; chmod 700 "$d/config"; chmod 755 "$d"
  docker run -d --name "$n" --user "$dono" -v "$d/config:/config:ro" -e CASA_HA=http://127.0.0.1:1 -e CASA_TOKEN=falso "$img" >/dev/null
  for _ in $(seq 20); do s=$(docker inspect -f '{{.State.Status}} {{.State.Health.Status}}' "$n"); case $s in "running healthy"|exited*) break;; esac; sleep 1; done
  if [ "$s" = "running healthy" ]; then echo "ok: $1"; else echo "FALHOU: $1 ($s)"; docker logs "$n" 2>&1 | tail -4; erros=1; fi
  docker rm -f "$n" >/dev/null; rm -rf "$d"
}
testa "pasta nova e vazia, como na loja" "$dono" nao
testa "pasta com casa.json" "$dono" sim
testa "pasta sem permissao: abre mesmo assim" 0:0 sim
exit $erros
