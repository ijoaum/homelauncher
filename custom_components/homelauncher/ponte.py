"""O que a pagina recebe e o que ela pode mandar, pelo WebSocket do Home Assistant."""
import asyncio
import json
import logging
import re

from aiohttp import ClientError
from homeassistant.auth.permissions.const import POLICY_READ
from homeassistant.components import websocket_api
from homeassistant.const import EVENT_STATE_CHANGED
from homeassistant.core import callback
from homeassistant.exceptions import HomeAssistantError, Unauthorized
from homeassistant.helpers import area_registry as ar, device_registry as dr, entity_registry as er
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.debounce import Debouncer
from homeassistant.helpers.dispatcher import async_dispatcher_connect
import voluptuous as vol

from . import capas
from .const import ABRE, APARELHOS, APPS, COMANDOS, DOMINIO, MEDIDAS, NAO_TERMOMETRO, PILHA, PUBLICOS, RECARREGOU, TECLAS, TERMOMETROS

log = logging.getLogger(__name__)


def tvs(ents, devs):
    """As TVs da casa. A mesma TV costuma aparecer duas vezes: o controle remoto dela liga e muda de app, e o Cast
    sabe o que esta passando. As duas se reconhecem pelo nome que a propria TV da."""
    grupos = {}
    for e in ents.entities.values():
        remoto = e.domain == "remote" and e.platform == "androidtv_remote"
        if not (e.domain == "media_player" or remoto) or e.disabled_by: continue
        d = devs.async_get(e.device_id) if e.device_id else None
        g = grupos.setdefault((d and d.name) or e.entity_id, {"nome": None, "tv": None, "toca": None, "remoto": None})
        if remoto:
            g["remoto"] = e.entity_id
            continue
        if (e.device_class or e.original_device_class) == "tv" and (g["tv"] is None or e.platform != "cast"):
            g["tv"], g["nome"] = e.entity_id, (d and (d.name_by_user or d.name)) or e.name or e.original_name or "TV"
        if e.platform == "cast": g["toca"] = e.entity_id
    achadas = sorted((g for g in grupos.values() if g["tv"]), key=lambda g: g["tv"])
    return [{"ref": "tv" if n == 1 else f"tv{n}", "tipo": "tv", "nome": g["nome"],
             "ents": {k: g[k] for k in ("tv", "toca", "remoto") if g[k]}} for n, g in enumerate(achadas, 1)]


def termometros(ents, devs):
    """Os aparelhos que so medem temperatura, com umidade e pilha se tiverem."""
    donos = {}
    for e in ents.entities.values():
        if e.platform not in TERMOMETROS or e.disabled_by or not e.device_id: continue
        g = donos.setdefault(e.device_id, {"doms": set(), "ents": {}})
        g["doms"].add(e.domain)
        classe = e.device_class or e.original_device_class
        papel = MEDIDAS.get(classe) if e.domain == "sensor" else None
        if e.domain == "sensor" and classe == "enum" and any(p in e.entity_id for p in PILHA): papel = "bateria"
        if papel: g["ents"].setdefault(papel, e.entity_id)
    bons = sorted((i, g["ents"]) for i, g in donos.items() if "temperatura" in g["ents"] and not g["doms"] & NAO_TERMOMETRO)
    saida = []
    for n, (i, achados) in enumerate(bons, 1):
        d = devs.async_get(i)
        saida.append({"ref": "termometro" if n == 1 else f"termometro{n}", "tipo": "termometro",
                      "nome": (d and (d.name_by_user or d.name)) or "Termômetro", "ents": achados})
    return saida


def descobre(hass):
    """Em que comodo fica cada entidade que o dash mostra, os aparelhos que so mostram estado e as TVs."""
    ents, devs, comodos = er.async_get(hass), dr.async_get(hass), ar.async_get(hass)
    aparelhos = []
    for tipo, (modelo, papeis) in APARELHOS.items():
        donos = {}
        for e in ents.entities.values():
            if e.platform != "lg_thinq" or e.disabled_by or not e.device_id: continue
            d = devs.async_get(e.device_id)
            if not d or modelo not in (d.model or ""): continue
            a = donos.setdefault(d.id, {"nome": d.name_by_user or d.name, "ents": {}})
            dom, obj = re.sub(r"_\d+$", "", e.entity_id).split(".", 1)
            for papel, (dp, finais) in papeis.items():
                if dom == dp and obj.endswith(finais): a["ents"][papel] = e.entity_id
        for n, a in enumerate((a for _, a in sorted(donos.items()) if a["ents"]), 1):
            aparelhos.append({"ref": tipo if n == 1 else f"{tipo}{n}", "tipo": tipo, **a})
    aparelhos += tvs(ents, devs) + termometros(ents, devs)
    olhar = {e for a in aparelhos for e in a["ents"].values()}
    areas = {}
    for e in ents.entities.values():
        if not (e.entity_id.startswith(PUBLICOS) or e.entity_id in olhar): continue
        d = devs.async_get(e.device_id) if e.device_id else None
        a = comodos.async_get_area(e.area_id or (d and d.area_id) or "")
        if a: areas[e.entity_id] = a.name
    return areas, aparelhos, olhar


@websocket_api.websocket_command({vol.Required("type"): f"{DOMINIO}/assina"})
@callback
def assina(hass, connection, msg):
    """Manda o retrato da casa e depois cada mudanca, no mesmo formato do servidor avulso."""
    pode = connection.user.permissions.check_entity
    visto = {}

    def publica(ent):
        return (ent.startswith(PUBLICOS) or ent in visto["olhar"]) and pode(ent, POLICY_READ)

    def manda(corpo):
        connection.send_message(websocket_api.event_message(msg["id"], corpo))

    @callback
    def retrato():
        if (pagina := hass.data.get(DOMINIO)) is None: return
        areas, aparelhos, visto["olhar"] = descobre(hass)
        estados = [s.as_dict() for s in hass.states.async_all() if publica(s.entity_id)]
        vistos = {s["entity_id"] for s in estados}
        visto["casa"] = {"areas": {e: a for e, a in areas.items() if e in vistos},
                         "aparelhos": [a for a in aparelhos if vistos & set(a["ents"].values())]}
        manda({"t": "tudo", "v": pagina.versao, "online": True, "cfg": pagina.cfg, "estados": estados, **visto["casa"]})

    @callback
    def mudou(ev):
        ent, s = ev.data["entity_id"], ev.data["new_state"]
        if publica(ent): manda({"t": "um", "id": ent, "s": s and s.as_dict()})

    # Uma integracao que carrega mexe no registro dezenas de vezes seguidas: junta tudo num retrato so.
    junta = Debouncer(hass, log, cooldown=1, immediate=False, function=retrato)

    @callback
    def registro(_):
        junta.async_schedule_call()

    if hass.data.get(DOMINIO) is None:
        return connection.send_error(msg["id"], websocket_api.ERR_NOT_FOUND, "HomeLauncher desligado")
    soltar = [hass.bus.async_listen(EVENT_STATE_CHANGED, mudou), async_dispatcher_connect(hass, RECARREGOU, retrato)] + [
        hass.bus.async_listen(e, registro) for e in
        (er.EVENT_ENTITY_REGISTRY_UPDATED, dr.EVENT_DEVICE_REGISTRY_UPDATED, ar.EVENT_AREA_REGISTRY_UPDATED)]

    @callback
    def fim():
        for f in soltar: f()
        junta.async_shutdown()

    connection.subscriptions[msg["id"]] = fim
    connection.send_result(msg["id"])
    retrato()


def valida(dom, srv, ent, dados):
    if srv not in COMANDOS.get(dom, {}) or not ent.startswith(dom + "."):
        raise ValueError("comando fora da lista")
    if not set(dados) <= COMANDOS[dom][srv]:
        raise ValueError("dado fora da lista")
    if srv == "play_media":
        tipo, abre = dados.get("media_content_type"), str(dados.get("media_content_id"))
        if not (tipo == "url" and re.fullmatch(ABRE, abre, re.A) or tipo == "app" and abre in APPS):
            raise ValueError("so abre video do YouTube, entrada da TV ou app conhecido")
    if srv == "send_command" and not re.fullmatch(TECLAS, str(dados.get("command"))):
        raise ValueError("tecla fora da lista")


@websocket_api.websocket_command({
    vol.Required("type"): f"{DOMINIO}/comando",
    vol.Required("dominio"): str, vol.Required("servico"): str, vol.Required("entidade"): str,
    vol.Optional("dados", default=dict): dict})
@websocket_api.async_response
async def comando(hass, connection, msg):
    """So luz, ar e TV. Quem decide se a pessoa pode mexer naquela entidade e o Home Assistant, pelo contexto dela."""
    dom, srv, ent, dados = msg["dominio"], msg["servico"], msg["entidade"], msg["dados"]
    if hass.data.get(DOMINIO) is None:
        return connection.send_error(msg["id"], websocket_api.ERR_NOT_FOUND, "HomeLauncher desligado")
    try:
        valida(dom, srv, ent, dados)
        await hass.services.async_call(dom, srv, {**dados, "entity_id": ent}, blocking=True, context=connection.context(msg))
    except Unauthorized:
        connection.send_error(msg["id"], websocket_api.ERR_UNAUTHORIZED, "Sua conta não pode mexer nisso")
    except (ValueError, vol.Invalid) as e:
        connection.send_error(msg["id"], websocket_api.ERR_INVALID_FORMAT, str(e))
    except HomeAssistantError as e:
        connection.send_error(msg["id"], websocket_api.ERR_HOME_ASSISTANT_ERROR, str(e))
    else:
        connection.send_result(msg["id"])


achadas = {}                # (titulo, canal, duracao) -> id do video
uma_capa = asyncio.Lock()   # varias telas perguntam ao mesmo tempo: a busca e uma so


async def _capa(hass, *k):
    async with uma_capa:
        if k not in achadas:
            melhor = 0, None
            for pergunta in capas.perguntas(*k[:2]):
                async with asyncio.timeout(10), async_get_clientsession(hass).post(capas.BUSCA, json=pergunta) as r:
                    r.raise_for_status()
                    corpo = await r.read()
                achado = await hass.async_add_executor_job(lambda: capas.escolhe(json.loads(corpo), *k))   # a resposta e grande
                melhor = max(melhor, achado, key=lambda m: m[0])
                if melhor[0] >= capas.CERTO: break
            if len(achadas) >= 200: achadas.pop(next(iter(achadas)))
            if not melhor[1]: return None       # nao guarda: a busca varia, e a proxima pergunta pode achar
            achadas[k] = melhor[1]
        return achadas[k]


@websocket_api.websocket_command({vol.Required("type"): f"{DOMINIO}/capa", vol.Required("entidade"): str})
@websocket_api.async_response
async def capa(hass, connection, msg):
    """O video do YouTube que esta passando numa TV que a pessoa pode ver."""
    ent = msg["entidade"]
    s = hass.states.get(ent) if connection.user.permissions.check_entity(ent, POLICY_READ) else None
    o_que = capas.tocando(s and {"entity_id": ent, "attributes": s.attributes})
    if not o_que:
        return connection.send_error(msg["id"], websocket_api.ERR_NOT_FOUND, "nada do YouTube nessa TV")
    try: achado = await _capa(hass, *o_que)
    except (ClientError, TimeoutError, ValueError) as e:
        log.debug("sem capa: %s", e)
        return connection.send_error(msg["id"], websocket_api.ERR_UNKNOWN_ERROR, "YouTube fora do ar")
    connection.send_result(msg["id"], {"titulo": o_que[0], "id": achado})
