# HomeLauncher

Painel da casa para o Home Assistant: luzes, ar-condicionado e TV por cômodo, geladeira e lavadora LG, cenas e planta. Feito para tablet na parede, mas funciona em celular e computador.

Luzes, ares, aparelhos e cômodos aparecem sozinhos, com o nome e a área que têm no Home Assistant.

É uma integração personalizada do Home Assistant 2026.3 ou mais novo. Não precisa de token: ela usa o login do Home Assistant, e cada conta só vê e controla o que pode.

## Instalar

Pelo HACS:

1. No HACS, abra o menu de três pontos e entre em **Repositórios personalizados**.
2. Adicione `https://github.com/ijoaum/homelauncher` com o tipo **Integração** e baixe o **HomeLauncher**.
3. Reinicie o Home Assistant.
4. Em **Configurações**, **Dispositivos e serviços**, adicione **HomeLauncher**.

Sem HACS, copie `custom_components/homelauncher` para a pasta `custom_components` do Home Assistant e siga a partir do passo 3.

O painel aparece na barra lateral e, em tela cheia, em `http://IP-do-home-assistant:8123/homelauncher`.

Para um tablet na parede, entre com uma conta que não seja de administrador: o login fica guardado no aparelho.

## Gestos

| Gesto | O que faz |
|---|---|
| Deslizar para o lado | Troca de cômodo. No anel da lâmpada e na régua do ar, arrastar continua mudando o brilho e a temperatura |
| Segurar no quadradinho de cor da lâmpada | O widget inteiro vira a paleta, em blocos de cor, com favoritas, sugeridas e a paleta completa |
| Segurar num ar da lista | A lista vira o controle daquele ar: temperatura, modo, vento e balanço |

Um toque num ar do widget de ares abre esse ar no painel de ares. Solte o dedo sem arrastar e o controle fica aberto, no lugar do widget. Arraste até uma opção e solte para aplicar e fechar. Um toque fora fecha. No computador, o botão direito também abre. As cores favoritas ficam guardadas em cada aparelho.

## Termômetro

Um aparelho que só mede temperatura (Tuya, Tuya Local, Zigbee, MQTT ou BTHome) ganha um widget com a temperatura, a umidade e a hora da última leitura. Sem área no Home Assistant, ele aparece sozinho no Geral, ao lado do relógio; se você tirar, não volta.

## TV

Toda TV (`media_player` do tipo TV) ganha um widget no cômodo dela: o que está passando, tocar e pausar, volume, sem som, liga e desliga. Numa Android TV, use as duas integrações do Home Assistant: **Android TV Remote** liga, muda o volume e diz qual app está aberto; **Google Cast** conta o título, a imagem e o nível do volume. O painel junta as duas quando têm o mesmo nome de aparelho, e só a primeira precisa estar numa área.

O título só aparece nos apps que contam ao Cast o que estão tocando, como o YouTube. Nos outros aparece o nome do app, e em TV aberta ou HDMI aparece só isso.

No YouTube, a TV conta o título e o canal, mas não manda a capa. O painel então procura o vídeo na busca do YouTube, a mesma do site, e mostra a capa só quando o título e o canal batem. Essa busca não é uma API oficial: se o YouTube mudar algo, a capa some e o resto continua.

O botão de colar abre na TV o link do YouTube que você copiou, e liga a TV se precisar. Navegador só deixa ler a área de transferência em HTTPS: nesse caso basta um toque. Em HTTP, o widget vira um campo, você cola nele e o vídeo abre sozinho.

Para ter um botão que troca a TV para um aparelho ligado no HDMI, coloque em `entradas`, no `casa.json`, o nome dele e o endereço da entrada na TV, que muda conforme a marca. O do exemplo é de uma Philips com chip MediaTek, e o número no fim (`HW4`, `HW5`…) muda de modelo para modelo: teste até cair no HDMI certo. Para as outras marcas, veja [esta conversa](https://community.home-assistant.io/t/android-tv-hdmi/234411). Precisa do **Android TV Remote**. Se a TV estiver no descanso de tela, o painel aperta a tecla Home dela antes, porque ali ela ignora o pedido.

O botão do controle, ou um toque na imagem, abre um controle remoto na tela toda: setas, OK, voltar, tela inicial, configurações, avançar e voltar o vídeo, volume, YouTube, Netflix, Prime Video e as `entradas`. O teclado escreve no campo que estiver aberto na TV. Precisa do **Android TV Remote**.

Arraste na barra para mudar o volume. Um toque solto nela não faz nada.

Se o som sai por uma soundbar ou receiver, o número que ele mostra costuma ser outro. Para o painel mostrar o mesmo, coloque em `volume`, no `casa.json`, o volume da TV (0 a 100) em cada número do aparelho, do 0 ao máximo. Num aparelho que vai até 10: `"volume": { "tv": [0, 10, 20, 30, 40, 50, 60, 70, 80, 90, 100] }`.

## Planta e apelidos (opcional)

Copie [`casa.exemplo.json`](casa.exemplo.json) para `homelauncher/casa.json`, dentro da pasta de configuração do Home Assistant, e troque pelos seus cômodos. Os nomes em `comodos` são os das áreas do Home Assistant. Depois de mudar, recarregue a integração. Sem esse arquivo, tudo funciona, mas a aba Mapa não aparece.

## Servidor separado (modo antigo)

A mesma página também roda fora do Home Assistant, num servidor próprio que usa um token.

> **Sem login:** nesse modo, quem estiver na sua rede de casa consegue abrir o painel e mexer nas luzes, nos ares e na TV. Não exponha na internet.

### Instalar pela loja do LarOS

1. No LarOS, abra a **Loja** e entre em **Fontes**.
2. Em **Adicionar loja**, use o nome `HomeLauncher` e o endereço `https://github.com/ijoaum/homelauncher/archive/refs/heads/main.zip`.
3. Procure por **HomeLauncher** e instale. Preencha `CASA_HA` com o endereço do Home Assistant, usando o IP da máquina, e `CASA_TOKEN` com o token.

O painel abre na porta 18590. A planta é opcional: coloque o `casa.json` na pasta `AppData/<id do app>/config` e reinicie o app.

### Com Docker

Crie o token no Home Assistant: seu perfil, **Segurança**, **Tokens de acesso de longa duração**. Ele fica só no servidor e não vai para o navegador.

```sh
docker build -t homelauncher .
docker run -d --name homelauncher -p 18590:8090 \
  -e CASA_HA=http://192.168.1.10:8123 \
  -e CASA_TOKEN=cole-o-token-aqui \
  -v "$PWD/config:/config:ro" \
  homelauncher
```

Depois abra `http://IP-do-servidor:18590`.

### Variáveis

| Variável | O que é | Padrão sem Docker | Padrão na imagem |
|---|---|---|---|
| `CASA_HA` | Endereço do Home Assistant, `http` ou `https` | `http://127.0.0.1:8123` | igual; **defina**, porque dentro do contêiner esse endereço é o próprio contêiner |
| `CASA_TOKEN` | **Segredo.** Token do Home Assistant | nenhum | nenhum |
| `CASA_REDE` | Redes que podem abrir o painel, separadas por espaço | redes privadas comuns | igual |
| `CASA_CONFIG` | Caminho do `casa.json` | `/opt/casa-dash/casa.json` | `/config/casa.json` |
| `CASA_PORTA` | Porta do servidor | `8090` | `8090` |
| `CASA_WEB` | Pasta com `index.html` e `fonts` | `/opt/casa-dash/web` | `/app/web` |
| `CASA_LAROS` | Porta do LarOS na mesma máquina, se o painel ficar na frente dele na porta 80 | desligado | desligado |
| `CASA_NOMES` | Com `CASA_LAROS`, outros nomes da máquina onde o painel abre em `/casa/` | nenhum | nenhum |
| `CASA_HA_NOMES` | Nomes, separados por espaço, que o servidor repassa inteiros ao `CASA_HA` (WebSocket incluso), para abrir o Home Assistant sem porta. Vai sem cabeçalhos `X-Forwarded-*`, então o Home Assistant vê o pedido vindo do servidor | nenhum | nenhum |
| `CASA_TLS_PORTA` | Porta extra em HTTPS. A porta HTTP continua no ar | desligado | desligado |
| `CASA_TLS_CERT`, `CASA_TLS_CHAVE` | Caminhos do certificado (cadeia completa, PEM) e da chave. São lidos ao iniciar: reinicie o servidor depois de renovar | nenhum | nenhum |
| `CASA_TLS_NOMES` | Nomes do certificado, separados por espaço. Abrem o painel na raiz e, em HTTP, redirecionam para `https://` na porta 443 | nenhum | nenhum |

Sem `CASA_TOKEN`, o servidor procura o token num arquivo chamado `token`, na pasta de `CREDENTIALS_DIRECTORY` (o `LoadCredential` do systemd preenche essa variável) ou em `/run/secrets`. Sem token em nenhum dos dois, ele não inicia.

Nesse modo, o `casa.json` fica em `config/casa.json`. Reinicie o servidor depois de mudar.

## App do tablet (opcional)

App Android que só abre o painel do servidor separado em tela cheia. Ele usa `http://DASH_IP/casa/`, na porta 80.

Precisa do Android SDK (platform 34 e build-tools), de um JDK e de bash (no Windows, o Git Bash).

```sh
cp tablet/.env.example tablet/.env   # preencha antes de seguir
bash tablet/monta.sh                 # gera tablet/dash.apk
```

| Variável | O que é | Padrão |
|---|---|---|
| `DASH_IP` | IP do servidor do painel | obrigatória |
| `DASH_CHAVE_SENHA` | **Segredo.** Senha da chave que assina o app | obrigatória |
| `DASH_CHAVE` | Caminho da chave | `chave.jks`, em `tablet/` |
| `ANDROID_HOME` | Pasta do Android SDK | `%LOCALAPPDATA%\Android\Sdk`; fora do Windows, defina |
| `ANDROID_BUILD_TOOLS` | Versão do build-tools | `34.0.0` |

O que estiver no `tablet/.env` vale mais que a variável de mesmo nome no ambiente. Se a chave não existir, o primeiro uso cria uma com a senha que você escolheu.

**Guarde uma cópia da `chave.jks` e da senha num lugar seguro.** Sem as duas, não dá para atualizar o app por cima: só desinstalando e instalando de novo.

Nunca coloque token, senha ou chave no código: o `.gitignore` já ignora `tablet/.env` e `tablet/chave.jks`.

## Fontes

Sora e Manrope são distribuídas sob a SIL Open Font License; os textos estão em `custom_components/homelauncher/web/fonts/`.
