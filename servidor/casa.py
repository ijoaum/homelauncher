#!/usr/bin/env python3
"""Servidor do dash da casa. Com CASA_LAROS, fica na frente do LarOS e repassa para ele o que nao e do dash.

O token do Home Assistant so existe aqui. O navegador recebe os estados por SSE
(api/eventos) e manda comandos por POST (api/comando), limitados a lista COMANDOS.
So biblioteca padrao do Python.
"""
import asyncio, difflib, hashlib, http.client, ipaddress, json, logging, os, pathlib, re, ssl, threading, time, unicodedata, urllib.request
from urllib.parse import urlsplit

PORTA = int(os.environ.get("CASA_PORTA", "8090"))
LAROS = ("127.0.0.1", int(os.environ.get("CASA_LAROS") or 0))   # sem CASA_LAROS nao ha LarOS atras: tudo aqui e o dash
HA = urlsplit(os.environ.get("CASA_HA") or "http://127.0.0.1:8123")
REDE = [ipaddress.ip_network(n) for n in os.environ.get("CASA_REDE", "10.0.0.0/8 172.16.0.0/12 192.168.0.0/16 127.0.0.0/8").split()]
NOMES = {"homelauncher.local", "homelauncher"}          # abrem o dash direto na raiz
# Opcional: HTTPS numa porta a mais. Os CASA_TLS_NOMES abrem o dash na raiz e, em HTTP, vao para o HTTPS.
TLS_PORTA = int(os.environ.get("CASA_TLS_PORTA") or 0)
TLS_CERT, TLS_CHAVE = os.environ.get("CASA_TLS_CERT", ""), os.environ.get("CASA_TLS_CHAVE", "")
TLS_NOMES = set(os.environ.get("CASA_TLS_NOMES", "").lower().split()) if TLS_PORTA else set()
NOMES |= TLS_NOMES
DONOS = NOMES | {"localhost"} | set(os.environ.get("CASA_NOMES", "").lower().split())   # aqui o dash fica em /casa/
HA_NOMES = set(os.environ.get("CASA_HA_NOMES", "").lower().split())   # nomes repassados inteiros ao Home Assistant
WEB = pathlib.Path(os.environ.get("CASA_WEB", "/opt/casa-dash/web"))
TOKEN = os.environ.get("CASA_TOKEN", "").strip() or (pathlib.Path(os.environ.get("CREDENTIALS_DIRECTORY", "/run/secrets")) / "token").read_text().strip()
PUBLICOS = ("light.", "climate.", "weather.")
# Opcional: apelidos, ordem dos comodos e planta desta casa. Sem ele o dash usa so o que vem do Home Assistant.
CONFIG = pathlib.Path(os.environ.get("CASA_CONFIG", "/opt/casa-dash/casa.json"))
# Geladeira e lavadora (LG ThinQ), so para olhar: papel -> (dominio, finais do nome da entidade em portugues e ingles).
APARELHOS = {
    "geladeira": ("REFRIGERATOR", {
        "porta": ("binary_sensor", ("_porta", "_door")),
        "expresso": ("switch", ("_modo_expresso", "_express_mode", "_ice_plus")),
        "resfriamento": ("switch", ("_resfriamento_expresso", "_express_cool")),
        "filtro": ("sensor", ("_filtro_de_agua", "_water_filter"))}),
    "lavadora": ("WASHER", {
        "status": ("sensor", ("_status_atual", "_current_status")),
        "falta": ("sensor", ("_tempo_restante", "_remaining_time")),
        "ciclos": ("sensor", ("_ciclos", "_cycles"))}),
}
LG = ("{% set ns = namespace(o=[]) %}{% for e in integration_entities('lg_thinq') %}"
      "{% set ns.o = ns.o + [[e, device_id(e), device_attr(e, 'name_by_user') or device_attr(e, 'name'), device_attr(e, 'model') or '']] %}"
      "{% endfor %}{{ ns.o | to_json }}")
# Todo media_player e todo controle de Android TV: [entidade, classe (ou "remoto"), e do Cast?, nome que o aparelho se da, nome no Home Assistant]
TOCADORES = ("{% set cast = integration_entities('cast') %}{% set remotos = integration_entities('androidtv_remote') | select('match', 'remote[.]') | list %}"
             "{% set ns = namespace(o=[]) %}{% for s in states.media_player | list + states.remote | selectattr('entity_id', 'in', remotos) | list %}{% set e = s.entity_id %}"
             "{% set ns.o = ns.o + [[e, 'remoto' if e in remotos else s.attributes.device_class | default(''), e in cast, device_attr(e, 'name') or e, "
             "device_attr(e, 'name_by_user') or device_attr(e, 'name') or s.name]] %}{% endfor %}{{ ns.o | to_json }}")
# Termometro: aparelho destas integracoes que mede temperatura e nao faz mais nada (ar e tomada tambem medem).
TERMOMETROS = {"tuya", "tuya_local", "zha", "mqtt", "bthome"}
MEDIDAS = {"temperature": "temperatura", "humidity": "umidade", "battery": "bateria"}
PILHA = ("bateria", "battery")     # sem porcentagem, a pilha da Tuya vem como lista: low, middle, high
NAO_TERMOMETRO = {"climate", "fan", "humidifier", "light", "media_player", "switch", "vacuum", "water_heater", "weather"}
# Cada entidade dessas integracoes: [entidade, aparelho, nome do aparelho, classe]
MEDEM = ("{% set ns = namespace(o=[]) %}{% for i in " + json.dumps(sorted(TERMOMETROS)) + " %}{% for e in integration_entities(i) %}{% if device_id(e) %}"
         "{% set ns.o = ns.o + [[e, device_id(e), device_attr(e, 'name_by_user') or device_attr(e, 'name') or '', state_attr(e, 'device_class') or '']] %}"
         "{% endif %}{% endfor %}{% endfor %}{{ ns.o | to_json }}")
AREAS = ("{% set ns = namespace(o=[]) %}{% for a in areas() %}{% for e in area_entities(a) %}"
         "{% set ns.o = ns.o + [[e, area_name(a)]] %}{% endfor %}{% endfor %}{{ ns.o | to_json }}")
# play_media so abre video do YouTube ou entrada da propria TV (HDMI): nada de app ou endereco qualquer
ABRE = r"vnd\.youtube://[\w-]{11}|content://android\.media\.tv/passthrough/[\w.%-]+"
# Os apps que o controle da TV abre, e as teclas dele. text: escreve no campo que estiver aberto na TV.
APPS = {"com.google.android.youtube.tv", "com.netflix.ninja", "com.amazon.amazonvideo.livingroom"}
TECLAS = r"HOME|BACK|DPAD_(?:UP|DOWN|LEFT|RIGHT|CENTER)|SETTINGS|DEL|MEDIA_REWIND|MEDIA_FAST_FORWARD|text:.{1,200}"
COMANDOS = {
    "light": {"turn_on": {"brightness_pct", "color_temp_kelvin", "hs_color"}, "turn_off": set()},
    "climate": {"turn_on": set(), "turn_off": set(), "set_temperature": {"temperature"}, "set_hvac_mode": {"hvac_mode"},
                "set_fan_mode": {"fan_mode"}, "set_swing_mode": {"swing_mode"},
                "set_swing_horizontal_mode": {"swing_horizontal_mode"}},
    "media_player": {"turn_on": set(), "turn_off": set(), "media_play": set(), "media_pause": set(), "media_play_pause": set(),
                     "volume_up": set(), "volume_down": set(), "volume_set": {"volume_level"}, "volume_mute": {"is_volume_muted"},
                     "play_media": {"media_content_type", "media_content_id"}},
    "remote": {"send_command": {"command"}},
}
TIPOS = {".html": "text/html; charset=utf-8", ".ttf": "font/ttf", ".woff2": "font/woff2", ".json": "application/json", ".svg": "image/svg+xml", ".png": "image/png", ".webp": "image/webp"}
log = logging.getLogger("casa")
tls_no_ar = False


# ---------- Home Assistant ----------
def ha(metodo, rota, corpo=None, prazo=20):
    tipo = http.client.HTTPSConnection if HA.scheme == "https" else http.client.HTTPConnection
    c = tipo(HA.hostname, HA.port, timeout=prazo)
    c.request(metodo, rota, None if corpo is None else json.dumps(corpo),
              {"Authorization": "Bearer " + TOKEN, "Content-Type": "application/json"})
    return c, c.getresponse()


class Central:
    """Uma conexao so com o HA, espalhada para todos os aparelhos abertos."""
    def __init__(self, loop):
        self.loop, self.estados, self.areas, self.online, self.filas = loop, {}, {}, False, set()
        self.aparelhos, self.olhar = [], set()     # olhar: entidades dos aparelhos

    def espalha(self, msg):
        for f in list(self.filas):
            if f.full():
                self.filas.discard(f)     # aparelho travado: derruba e ele reconecta
                f.get_nowait(); f.put_nowait(None)
            else:
                f.put_nowait(msg)

    def retrato(self):
        return {"t": "tudo", "v": VERSAO, "online": self.online, "areas": self.areas, "aparelhos": self.aparelhos, "cfg": CFG, "estados": list(self.estados.values())}

    def publica(self, ent):
        return ent.startswith(PUBLICOS) or ent in self.olhar

    def _tudo(self, estados, areas, aparelhos):
        self.areas, self.aparelhos = areas, aparelhos
        self.olhar = {e for a in aparelhos for e in a["ents"].values()}
        self.estados = {s["entity_id"]: s for s in estados if self.publica(s["entity_id"])}
        self.online = True
        self.espalha(self.retrato())

    def _um(self, d):
        i, s = d["entity_id"], d.get("new_state")
        if s: self.estados[i] = s
        else: self.estados.pop(i, None)
        self.espalha({"t": "um", "id": i, "s": s})

    def _caiu(self):
        if self.online:
            self.online = False
            self.espalha({"t": "ha", "online": False})

    def segue(self):
        while True:
            c = None
            try:
                c, r = ha("GET", "/api/stream?restrict=state_changed,entity_registry_updated,device_registry_updated,area_registry_updated", prazo=75)   # o HA manda ping a cada 50 s
                if r.status != 200: raise OSError(f"stream {r.status}")
                casa = descobre()
                self.loop.call_soon_threadsafe(self._tudo, estados(), *casa)
                log.info("ligado no Home Assistant")
                while linha := r.readline():
                    if not linha.startswith(b"data: {"): continue
                    ev = json.loads(linha[6:])
                    if ev.get("event_type", "").endswith("_registry_updated"):
                        nova = descobre()      # algo mudou de comodo, de nome ou chegou no HA
                        if nova != casa:
                            casa = nova
                            self.loop.call_soon_threadsafe(self._tudo, estados(), *casa)
                        continue
                    d = ev.get("data", {})
                    if self.publica(d.get("entity_id", "")):
                        self.loop.call_soon_threadsafe(self._um, d)
            except Exception as e:
                log.warning("Home Assistant fora: %s", e)
            finally:
                if c: c.close()
            self.loop.call_soon_threadsafe(self._caiu)
            time.sleep(3)


def le(metodo, rota, corpo=None):
    c, r = ha(metodo, rota, corpo)
    try:
        if r.status != 200: raise OSError(f"{rota} {r.status}")
        return json.loads(r.read())
    finally:
        c.close()


def estados():
    return le("GET", "/api/states")


def tvs(lista):
    """As TVs da casa. A mesma TV costuma aparecer duas vezes: o controle remoto dela liga e muda de app, e o Cast
    sabe o que esta passando. As duas se reconhecem pelo nome que a propria TV da."""
    grupos = {}
    for ent, classe, cast, aparelho, nome in lista:
        g = grupos.setdefault(aparelho, {"nome": None, "tv": None, "toca": None, "remoto": None})
        if classe == "remoto": g["remoto"] = ent
        if classe == "tv" and (g["tv"] is None or not cast): g["tv"], g["nome"] = ent, nome
        if cast: g["toca"] = ent
    achadas = sorted((g for g in grupos.values() if g["tv"]), key=lambda g: g["tv"])
    return [{"ref": "tv" if n == 1 else f"tv{n}", "tipo": "tv", "nome": g["nome"],
             "ents": {k: g[k] for k in ("tv", "toca", "remoto") if g[k]}} for n, g in enumerate(achadas, 1)]


def termometros(lista):
    """Os aparelhos que so medem temperatura, com umidade e pilha se tiverem."""
    donos = {}
    for ent, dono, nome, classe in lista:
        g = donos.setdefault(dono, {"nome": nome or "Termômetro", "doms": set(), "ents": {}})
        dom = ent.split(".", 1)[0]
        g["doms"].add(dom)
        papel = MEDIDAS.get(classe) if dom == "sensor" else None
        if dom == "sensor" and classe == "enum" and any(p in ent for p in PILHA): papel = "bateria"
        if papel: g["ents"].setdefault(papel, ent)
    bons = [g for _, g in sorted(donos.items()) if "temperatura" in g["ents"] and not g["doms"] & NAO_TERMOMETRO]
    return [{"ref": "termometro" if n == 1 else f"termometro{n}", "tipo": "termometro", "nome": g["nome"], "ents": g["ents"]}
            for n, g in enumerate(bons, 1)]


def descobre():
    """Em que comodo do HA fica cada entidade que o dash mostra, os aparelhos que so mostram estado e as TVs."""
    try: lg = le("POST", "/api/template", {"template": LG})
    except (OSError, ValueError) as e:
        log.warning("sem aparelhos LG: %s", e); lg = []
    aparelhos = []
    for tipo, (modelo, papeis) in APARELHOS.items():
        donos = {}
        for ent, dono, nome, mod in lg:
            if modelo not in mod: continue
            a = donos.setdefault(dono, {"nome": nome, "ents": {}})
            dom, obj = re.sub(r"_\d+$", "", ent).split(".", 1)
            for papel, (d, finais) in papeis.items():
                if dom == d and obj.endswith(finais): a["ents"][papel] = ent
        for n, a in enumerate((a for _, a in sorted(donos.items()) if a["ents"]), 1):
            aparelhos.append({"ref": tipo if n == 1 else f"{tipo}{n}", "tipo": tipo, **a})
    try: aparelhos += tvs(le("POST", "/api/template", {"template": TOCADORES}))
    except (OSError, ValueError) as e: log.warning("sem TVs: %s", e)
    try: aparelhos += termometros(le("POST", "/api/template", {"template": MEDEM}))
    except (OSError, ValueError) as e: log.warning("sem termometros: %s", e)
    olhar = {e for a in aparelhos for e in a["ents"].values()}
    areas = {e: a for e, a in le("POST", "/api/template", {"template": AREAS}) if e.startswith(PUBLICOS) or e in olhar}
    return areas, aparelhos


def valida(m):
    dom, srv, ent, dados = m["dominio"], m["servico"], m["id"], m.get("dados") or {}
    if srv not in COMANDOS.get(dom, {}) or ent not in central.estados or not ent.startswith(dom + "."):
        raise ValueError("comando fora da lista")
    if not set(dados) <= COMANDOS[dom][srv]:
        raise ValueError("dado fora da lista")
    if srv == "play_media":
        tipo, abre = dados.get("media_content_type"), str(dados.get("media_content_id"))
        if not (tipo == "url" and re.fullmatch(ABRE, abre, re.A) or tipo == "app" and abre in APPS):
            raise ValueError("so abre video do YouTube, entrada da TV ou app conhecido")
    if srv == "send_command" and not re.fullmatch(TECLAS, str(dados.get("command"))):
        raise ValueError("tecla fora da lista")
    for v in dados.values():
        if not isinstance(v, (int, float, str)) and not (isinstance(v, list) and len(v) == 2 and all(isinstance(x, (int, float)) for x in v)):
            raise ValueError("dado invalido")
    return f"/api/services/{dom}/{srv}", {"entity_id": ent, **dados}


def comanda(rota, corpo):
    c, r = ha("POST", rota, corpo)
    try:
        txt = r.read(4000).decode("utf-8", "replace")
    finally:
        c.close()
    if r.status == 200: return 200, {"ok": True}
    try: msg = json.loads(txt).get("message")
    except Exception: msg = None
    log.warning("comando %s recusado: %s %s", rota, r.status, txt[:200])
    return 502, {"erro": msg or f"Home Assistant respondeu {r.status}"}


# ---------- capa do YouTube ----------
# A TV so conta o titulo, o canal e a duracao: o video sai da busca do YouTube, a mesma do site. Na duvida nao devolve nada,
# para nunca mostrar a capa de outro video. Copia de custom_components/homelauncher/capas.py.
BUSCA = "https://www.youtube.com/youtubei/v1/search?prettyPrint=false"
CERTO = 3


def so_canal(canal):
    """Video em parceria vem como "Canal e mais 2", e com isso a busca volta vazia."""
    return re.sub(r" (?:e mais|and) \d+(?: more)?$", "", canal.strip())


def perguntas(titulo, canal):
    """Do mais certeiro ao mais largo. O YouTube traduz titulos, por isso as duas linguas; emoji e pontuacao atrapalham a busca."""
    t = " ".join(re.findall(r"[\w']+", titulo))
    for lingua, texto in (("en", f"{t} {so_canal(canal)}"), ("pt", f"{t} {so_canal(canal)}"), ("pt", t)):
        yield {"context": {"client": {"clientName": "WEB", "clientVersion": "2.20261201.00.00", "hl": lingua}},
               "query": texto.strip(), "params": "EgIQAQ=="}     # params: so videos


def palavras(t):
    t = "".join(c for c in unicodedata.normalize("NFKD", t.casefold()) if not unicodedata.combining(c))
    return re.findall(r"\w+", t)


def videos(resposta):
    """(id, titulo, canal, segundos) de cada video da resposta, na ordem."""
    if isinstance(resposta, list):
        for x in resposta: yield from videos(x)
    elif isinstance(resposta, dict):
        if v := resposta.get("videoRenderer"):
            junta = lambda p: "".join(r.get("text", "") for r in (v.get(p) or {}).get("runs", []))
            seg = 0
            for n in re.findall(r"\d+", (v.get("lengthText") or {}).get("simpleText", "")): seg = seg * 60 + int(n)
            yield v.get("videoId", ""), junta("title"), junta("ownerText"), seg
        else:
            for x in resposta.values(): yield from videos(x)


def escolhe(resposta, titulo, canal, dura):
    """(certeza, id) do video do mesmo canal que tem o mesmo titulo ou, se o canal trocou o titulo depois, a mesma duracao.
    Com CERTO ou mais nao precisa perguntar de novo; com menos, outra pergunta pode achar melhor.
    Musica vem com o nome dela so, que precisa estar inteiro no titulo do video."""
    canal = so_canal(canal)
    quer = palavras(re.sub(r"\((?:part|feat|ft)\.[^)]*\)", "", titulo, flags=re.I))
    donos = [d for d in ("".join(palavras(p)) for p in [canal, *re.split(r",| e | & | and ", canal)]) if len(d) > 2]
    if not quer or not donos: return 0, None
    # "(Ao Vivo)" costuma faltar no titulo do video. So vale sem ele se o resto for longo o bastante para nao confundir.
    curto = palavras(re.sub(r"[(\[](?:ao vivo|live)[)\]]", "", titulo, flags=re.I))
    inteiros = [f" {' '.join(q)} " for q in (quer, curto if len(curto) > 3 else quer)]
    num = lambda ps: sorted(p for p in ps if p.isdigit())
    melhor, nota = None, 0
    for vid, t, dono, seg in videos(resposta):
        tem, dono = palavras(t), "".join(palavras(dono))
        if not re.fullmatch(r"[\w-]{11}", vid, re.A) or not any(d in dono for d in donos): continue
        mesma = bool(dura) and abs(seg - dura) <= 1.5
        if tem == quer: n = 4
        # Numero diferente e outro episodio, mesmo com o resto igual.
        elif num(tem) == num(quer) and difflib.SequenceMatcher(None, " ".join(quer), " ".join(tem)).ratio() >= .9: n = 2
        elif any(q in f" {' '.join(tem)} " for q in inteiros): n = 2
        # Duas musicas do mesmo artista podem durar igual: sem o titulo, so vale para video longo ou com metade das palavras.
        elif mesma and (dura >= 600 or len(set(curto) & set(tem)) * 2 >= len(set(curto)) > 0): n = 1
        else: continue
        if n + mesma > nota: melhor, nota = vid, n + mesma
    return nota, melhor


def tocando(s):
    """(titulo, canal, duracao) do video do YouTube nessa TV. None se nao for YouTube ou se ela ja mandou a imagem."""
    a = s["attributes"] if s and s["entity_id"].startswith("media_player.") else {}
    if a.get("entity_picture") or not a.get("media_title") or "youtube" not in str(a.get("app_name")).lower(): return None
    return str(a["media_title"])[:200], str(a.get("media_artist") or "")[:200], round(a.get("media_duration") or 0)


capas, uma_capa = {}, threading.Lock()     # (titulo, canal, duracao) -> id do video


def capa(*k):
    with uma_capa:                          # varias telas perguntam ao mesmo tempo: a busca e uma so
        if k not in capas:
            melhor = 0, None
            for corpo in perguntas(*k[:2]):
                p = urllib.request.Request(BUSCA, json.dumps(corpo).encode(), {"Content-Type": "application/json"})
                with urllib.request.urlopen(p, timeout=10) as r: achado = escolhe(json.loads(r.read(16_000_000)), *k)
                melhor = max(melhor, achado, key=lambda m: m[0])
                if melhor[0] >= CERTO: break
            if len(capas) >= 200: capas.pop(next(iter(capas)))
            if not melhor[1]: return None       # nao guarda: a busca varia, e a proxima pergunta pode achar
            capas[k] = melhor[1]
        return capas[k]


# ---------- HTTP ----------
def resposta(w, status, corpo=b"", tipo="text/plain; charset=utf-8", **extra):
    if isinstance(corpo, dict): corpo, tipo = json.dumps(corpo).encode(), "application/json"
    h = {"Content-Type": tipo, "Content-Length": len(corpo), "Connection": "close", "Cache-Control": "no-cache",
         "X-Content-Type-Options": "nosniff", "X-Frame-Options": "DENY", "Referrer-Policy": "no-referrer",
         **{k.replace("_", "-"): v for k, v in extra.items()}}
    w.write(f"HTTP/1.1 {status} {http.client.responses[status]}\r\n".encode()
            + "".join(f"{k}: {v}\r\n" for k, v in h.items()).encode() + b"\r\n" + corpo)


async def dash(r, w, metodo, rota, cab):
    if metodo == "GET" and rota == "/api/eventos":
        fila = asyncio.Queue(200)
        w.write(b"HTTP/1.1 200 OK\r\nContent-Type: text/event-stream\r\nCache-Control: no-store\r\nConnection: close\r\n\r\nretry: 2000\n\n")
        msg = central.retrato()
        central.filas.add(fila)
        try:
            while msg is not None:
                w.write(f"data: {json.dumps(msg, separators=(',', ':'))}\n\n".encode())
                await asyncio.wait_for(w.drain(), 20)
                try: msg = await asyncio.wait_for(fila.get(), 15)
                except asyncio.TimeoutError: msg = {"t": "vivo"}
        finally:
            central.filas.discard(fila)
        return
    if metodo == "POST" and rota == "/api/comando":
        # JSON obrigatorio + mesma origem: site de fora nao consegue mandar comando pelo navegador da casa.
        origem = cab.get("origin")
        if cab.get("content-type", "").split(";")[0] != "application/json" or (origem and urlsplit(origem).netloc.lower() != cab.get("host", "").lower()):
            return resposta(w, 403, {"erro": "origem recusada"})
        try:
            n = int(cab.get("content-length", ""))
            if not 0 < n <= 4096: raise ValueError("tamanho")
            pedido = valida(json.loads(await asyncio.wait_for(r.readexactly(n), 10)))
        except (ValueError, KeyError, TypeError, AttributeError) as e:
            return resposta(w, 400, {"erro": str(e)})
        if not central.online: return resposta(w, 503, {"erro": "Home Assistant fora do ar"})
        try: st, corpo = await asyncio.to_thread(comanda, *pedido)
        except OSError: st, corpo = 504, {"erro": "Home Assistant demorou demais"}
        return resposta(w, st, corpo)
    if metodo == "GET" and rota.startswith("/api/capa/"):
        # So o que esta passando numa TV da casa: ninguem usa o servidor para buscar outra coisa.
        o_que = tocando(central.estados.get(rota[10:]))
        if not o_que: return resposta(w, 404, {"erro": "nada do YouTube nessa TV"})
        try: return resposta(w, 200, {"titulo": o_que[0], "id": await asyncio.to_thread(capa, *o_que)})
        except (OSError, ValueError, http.client.HTTPException) as e:
            log.warning("sem capa: %s", e)
            return resposta(w, 502, {"erro": "YouTube fora do ar"})
    if metodo not in ("GET", "HEAD"): return resposta(w, 405)
    nome = "index.html" if rota == "/" else rota.lstrip("/")
    arq = (WEB / nome).resolve()
    if not arq.is_relative_to(WEB.resolve()) or not arq.is_file() or arq.suffix not in TIPOS: return resposta(w, 404, b"nao achei")
    extra = {"Cache_Control": "max-age=2592000"} if arq.suffix in (".ttf", ".woff2", ".webp") else {}
    resposta(w, 200, arq.read_bytes(), TIPOS[arq.suffix], **extra)


async def cano(r, w):
    try:
        while b := await r.read(65536):
            w.write(b); await w.drain()
        if w.can_write_eof(): w.write_eof()
    except (OSError, RuntimeError):
        w.close()


async def repassa(r, w, linhas, cab, destino, nome, encaminha=None, tls=False):
    """Um pedido por conexao (Connection: close); WebSocket passa direto.

    encaminha: IP do cliente para X-Forwarded-For. Sem ele nao vai nenhum X-Forwarded-* (o Home Assistant
    responde 400 a X-Forwarded-For quando nao tem trusted_proxies)."""
    sobe = "upgrade" in cab.get("connection", "").lower() and "upgrade" in cab
    fora = {"x-forwarded-for", "x-forwarded-proto", "x-forwarded-host", "x-forwarded-port", "x-forwarded-server",
            "x-real-ip", "forwarded"} | (set() if sobe else {"connection", "keep-alive"})
    cabeca = [linhas[0]] + [l for l in linhas[1:] if l.split(b":", 1)[0].strip().lower().decode("latin-1") not in fora]
    if encaminha: cabeca += [b"X-Forwarded-For: " + encaminha.encode(), b"X-Forwarded-Proto: " + (b"https" if w.get_extra_info("ssl_object") else b"http")]
    if not sobe: cabeca.append(b"Connection: close")
    try: lr, lw = await asyncio.open_connection(*destino, **({"ssl": True, "server_hostname": destino[0]} if tls else {}))
    except OSError: return resposta(w, 502, f"{nome} fora do ar".encode())
    try:
        lw.write(b"\r\n".join(cabeca) + b"\r\n\r\n")
        ida = asyncio.create_task(cano(r, lw))
        await cano(lr, w)          # o destino fecha quando termina
        ida.cancel()
    finally:
        lw.close()


def laros(r, w, linhas, cab, cliente):
    return repassa(r, w, linhas, cab, LAROS, "LarOS", encaminha=cliente)


def homeassistant(r, w, linhas, cab):
    tls = HA.scheme == "https"
    return repassa(r, w, linhas, cab, (HA.hostname, HA.port or (443 if tls else 80)), "Home Assistant", tls=tls)


async def atende(r, w):
    try:
        cliente = w.get_extra_info("peername")[0]
        if not any(ipaddress.ip_address(cliente) in n for n in REDE): return
        try: bruto = await asyncio.wait_for(r.readuntil(b"\r\n\r\n"), 60)
        except asyncio.LimitOverrunError: return resposta(w, 431)
        linhas = bruto[:-4].split(b"\r\n")
        metodo, alvo, _ = linhas[0].decode("latin-1").split(" ", 2)
        cab = {}
        for l in linhas[1:]:
            k, _, v = l.decode("latin-1").partition(":")
            cab[k.strip().lower()] = v.strip()
        host = cab.get("host", "").lower().rsplit(":", 1)[0].rstrip(".")
        rota = alvo.split("?", 1)[0]
        if tls_no_ar and host in TLS_NOMES and not w.get_extra_info("ssl_object"):
            return resposta(w, 302, Location=f"https://{host}{alvo if alvo.startswith('/') else '/'}")
        if host in HA_NOMES:
            await homeassistant(r, w, linhas, cab)
        elif not LAROS[1] or host in NOMES or ((host in DONOS or host == w.get_extra_info("sockname")[0]) and (rota == "/casa" or rota.startswith("/casa/"))):
            if rota == "/casa": return resposta(w, 302, Location="/casa/")
            if rota.startswith("/casa/"): rota = rota[5:]
            await dash(r, w, metodo, rota, cab)
        else:
            await laros(r, w, linhas, cab, cliente)
        await w.drain()
    except (OSError, ValueError, asyncio.IncompleteReadError, asyncio.TimeoutError):
        pass
    finally:
        w.close()


async def liga_tls():
    """Certificado com problema nao derruba o painel: ele segue so em HTTP."""
    global tls_no_ar
    try:
        ctx = ssl.create_default_context(ssl.Purpose.CLIENT_AUTH)
        ctx.load_cert_chain(TLS_CERT, TLS_CHAVE or None)
        s = await asyncio.start_server(atende, "0.0.0.0", TLS_PORTA, limit=65536, ssl=ctx, ssl_handshake_timeout=10)
    except (OSError, ValueError) as e:   # ssl.SSLError e um OSError
        return log.error("HTTPS desligado: %s", e)
    tls_no_ar = True
    log.info("HTTPS na porta %s", TLS_PORTA)
    return s


async def main():
    global central
    central = Central(asyncio.get_running_loop())
    threading.Thread(target=central.segue, daemon=True).start()
    s = await asyncio.start_server(atende, "0.0.0.0", PORTA, limit=65536)
    log.info("na porta %s, versao %s", PORTA, VERSAO)
    seguro = await liga_tls() if TLS_PORTA else None   # guarda a referencia enquanto o servidor roda
    async with s: await s.serve_forever()


logging.basicConfig(level=logging.INFO, format="%(message)s")
try: _cfg = CONFIG.read_bytes()
except FileNotFoundError: _cfg = b"{}"
except OSError as e: log.warning("sem acesso a %s, sigo sem planta e apelidos: %s", CONFIG, e); _cfg = b"{}"
try: CFG = json.loads(_cfg)
except ValueError as e: log.warning("%s ignorado: %s", CONFIG, e); CFG = {}
VERSAO = hashlib.sha256((WEB / "index.html").read_bytes() + _cfg).hexdigest()[:12]
asyncio.run(main())
