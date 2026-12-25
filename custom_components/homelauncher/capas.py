"""A capa do video do YouTube que esta na TV. A TV so conta o titulo e o canal: o video sai da busca do YouTube, a mesma do site.
Na duvida nao devolve nada, para nunca mostrar a capa de outro video. servidor/casa.py tem uma copia desta parte."""
import difflib
import re
import unicodedata

BUSCA = "https://www.youtube.com/youtubei/v1/search?prettyPrint=false"
LINGUAS = ("en", "pt")     # o YouTube traduz titulos: se um nao bate, tenta no outro


def so_canal(canal):
    """Video em parceria vem como "Canal e mais 2", e com isso a busca volta vazia."""
    return re.sub(r" (?:e mais|and) \d+(?: more)?$", "", canal.strip())


def pergunta(titulo, canal, lingua):
    return {"context": {"client": {"clientName": "WEB", "clientVersion": "2.20261201.00.00", "hl": lingua}},
            "query": f"{titulo} {so_canal(canal)}".strip(), "params": "EgIQAQ=="}     # params: so videos


def palavras(t):
    t = "".join(c for c in unicodedata.normalize("NFKD", t.casefold()) if not unicodedata.combining(c))
    return re.findall(r"\w+", t)


def videos(resposta):
    """(id, titulo, canal) de cada video da resposta, na ordem."""
    if isinstance(resposta, list):
        for x in resposta: yield from videos(x)
    elif isinstance(resposta, dict):
        if v := resposta.get("videoRenderer"):
            junta = lambda p: "".join(r.get("text", "") for r in (v.get(p) or {}).get("runs", []))
            yield v.get("videoId", ""), junta("title"), junta("ownerText")
        else:
            for x in resposta.values(): yield from videos(x)


def escolhe(resposta, titulo, canal):
    """O video com o mesmo canal e o mesmo titulo. Musica vem com o nome dela so, que precisa estar inteiro no titulo do video."""
    canal = so_canal(canal)
    quer = palavras(re.sub(r"\((?:part|feat|ft)\.[^)]*\)", "", titulo, flags=re.I))
    donos = [d for d in ("".join(palavras(p)) for p in [canal, *re.split(r",| e | & | and ", canal)]) if len(d) > 2]
    if not quer or not donos: return None
    # "(Ao Vivo)" costuma faltar no titulo do video. So vale sem ele se o resto for longo o bastante para nao confundir.
    curto = palavras(re.sub(r"[(\[](?:ao vivo|live)[)\]]", "", titulo, flags=re.I))
    inteiros = [f" {' '.join(q)} " for q in (quer, curto if len(curto) > 3 else quer)]
    num = lambda ps: sorted(p for p in ps if p.isdigit())
    parecido = None
    for vid, t, dono in videos(resposta):
        tem, dono = palavras(t), "".join(palavras(dono))
        if not re.fullmatch(r"[\w-]{11}", vid, re.A) or not any(d in dono for d in donos): continue
        if tem == quer: return vid
        if parecido: continue
        # Numero diferente e outro episodio, mesmo com o resto igual.
        if num(tem) == num(quer) and difflib.SequenceMatcher(None, " ".join(quer), " ".join(tem)).ratio() >= .9: parecido = vid
        elif any(q in f" {' '.join(tem)} " for q in inteiros): parecido = vid
    return parecido


def tocando(s):
    """(titulo, canal) do video do YouTube nessa TV. None se nao for YouTube ou se ela ja mandou a imagem."""
    a = s["attributes"] if s and s["entity_id"].startswith("media_player.") else {}
    if a.get("entity_picture") or not a.get("media_title") or "youtube" not in str(a.get("app_name")).lower(): return None
    return str(a["media_title"])[:200], str(a.get("media_artist") or "")[:200]
