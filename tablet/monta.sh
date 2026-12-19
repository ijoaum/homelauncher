#!/bin/bash
# Compila e assina dash.apk (sem Gradle). Precisa do Android SDK (build-tools e platform 34) e de um JDK.
# Le as variaveis do ambiente ou de tablet/.env; veja .env.example.
# Guarde a chave e a senha: sem as duas nao da pra atualizar o app por cima.
set -e; cd "$(dirname "$0")"
if [ -f .env ]; then set -a; . ./.env; set +a; fi
: "${DASH_IP:?falta DASH_IP: copie .env.example para .env e preencha}"
: "${DASH_CHAVE_SENHA:?falta DASH_CHAVE_SENHA: copie .env.example para .env e preencha}"
export DASH_CHAVE_SENHA
CHAVE=${DASH_CHAVE:-chave.jks}
[[ $DASH_IP =~ ^[0-9]+(\.[0-9]+){3}$ ]] || { echo "DASH_IP invalido: $DASH_IP"; exit 1; }
K=${ANDROID_HOME:-$LOCALAPPDATA/Android/Sdk}; K=${K//\\//}
B=$K/build-tools/${ANDROID_BUILD_TOOLS:-34.0.0}; J=$K/platforms/android-34/android.jar
rm -rf out; mkdir -p out/c
$B/aapt2 compile --dir res -o out/r.zip
$B/aapt2 link -I $J --manifest AndroidManifest.xml -o out/u.apk out/r.zip
sed "s/@DASH_IP@/$DASH_IP/" src/info/casa/dash/Dash.java > out/Dash.java
javac -encoding UTF-8 -source 8 -target 8 -Xlint:-options -bootclasspath "$J;$B/core-lambda-stubs.jar" -d out/c out/Dash.java
java -cp $B/lib/d8.jar com.android.tools.r8.D8 --min-api 26 --lib $J --output out $(find out/c -name '*.class')
(cd out && jar uf u.apk classes.dex)
$B/zipalign -f 4 out/u.apk out/a.apk
[ -f "$CHAVE" ] || keytool -genkeypair -keystore "$CHAVE" -storepass:env DASH_CHAVE_SENHA -alias casa -keyalg RSA -validity 10000 -dname CN=casa >/dev/null 2>&1
java -jar $B/lib/apksigner.jar sign --ks "$CHAVE" --ks-pass env:DASH_CHAVE_SENHA --out dash.apk out/a.apk
rm -rf out dash.apk.idsig; ls -la dash.apk
