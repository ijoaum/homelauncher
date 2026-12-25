"""A capa do video do YouTube que esta na TV. A TV so conta o titulo, o canal e a duracao: o video sai da busca do YouTube,
a mesma do site. Na duvida nao devolve nada, para nunca mostrar a capa de outro video. servidor/casa.py tem uma copia desta parte."""
import difflib
import re
import unicodedata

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
