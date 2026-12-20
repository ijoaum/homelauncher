"""O que a pagina recebe e o que ela pode mandar, pelo WebSocket do Home Assistant."""
import logging
import re

from homeassistant.auth.permissions.const import POLICY_READ
from homeassistant.components import websocket_api
from homeassistant.const import EVENT_STATE_CHANGED
from homeassistant.core import callback
from homeassistant.exceptions import HomeAssistantError, Unauthorized
from homeassistant.helpers import area_registry as ar, device_registry as dr, entity_registry as er
from homeassistant.helpers.debounce import Debouncer
from homeassistant.helpers.dispatcher import async_dispatcher_connect
import voluptuous as vol

from .const import APARELHOS, COMANDOS, DOMINIO, PUBLICOS, RECARREGOU

log = logging.getLogger(__name__)


def descobre(hass):
    """Em que comodo fica cada entidade que o dash mostra, e os aparelhos que so mostram estado."""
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


@websocket_api.websocket_command({
    vol.Required("type"): f"{DOMINIO}/comando",
    vol.Required("dominio"): str, vol.Required("servico"): str, vol.Required("entidade"): str,
    vol.Optional("dados", default=dict): dict})
@websocket_api.async_response
async def comando(hass, connection, msg):
    """So luz e ar. Quem decide se a pessoa pode mexer naquela entidade e o Home Assistant, pelo contexto dela."""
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
