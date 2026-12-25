"""O YouTube avisa que o video comecou antes de saber o titulo, e nao avisa de novo: o Home Assistant so descobre o titulo
quando o video acaba. Aqui, quando um Cast toca sem titulo, a gente pergunta outra vez. A resposta chega pelo caminho de sempre."""
import logging

from homeassistant.components.media_player.const import DATA_COMPONENT
from homeassistant.const import EVENT_STATE_CHANGED
from homeassistant.core import callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.event import async_call_later

log = logging.getLogger(__name__)
ESPERAS = (3, 7, 20)      # segundos ate cada nova pergunta; depois desiste ate o proximo video


def falta(s):
    return s is not None and s.state == "playing" and "youtube" in str(s.attributes.get("app_name")).lower() and not s.attributes.get("media_title")


def vigia(hass):
    """Comeca a vigiar e devolve a funcao que para."""
    marcadas = {}      # entidade -> cancela a proxima pergunta

    def marca(ent, vez):
        async def pergunta(_):
            marcadas.pop(ent, None)
            if not falta(hass.states.get(ent)): return
            # A integracao do Cast nao tem servico para isso: usa a conexao que ela ja mantem com a TV.
            try:
                tv = hass.data[DATA_COMPONENT].get_entity(ent)
                await hass.async_add_executor_job(tv._chromecast.media_controller.update_status)
            except Exception as e:      # TV caiu, ou o Cast mudou por dentro: segue sem titulo, como antes
                log.debug("%s nao respondeu: %s", ent, e)
            if vez + 1 < len(ESPERAS) and ent not in marcadas: marca(ent, vez + 1)
        marcadas[ent] = async_call_later(hass, ESPERAS[vez], pergunta)

    @callback
    def olha(ent, s):
        if not falta(s):
            if para := marcadas.pop(ent, None): para()
        elif ent not in marcadas:
            e = er.async_get(hass).async_get(ent)
            if e and e.platform == "cast": marca(ent, 0)

    @callback
    def mudou(ev):
        ent, s, antes = ev.data["entity_id"], ev.data["new_state"], ev.data["old_state"]
        # Mudanca so de volume, por exemplo, nao comeca tudo de novo: vale o momento em que o titulo passou a faltar.
        if ent.startswith("media_player.") and not (falta(s) and falta(antes) and ent not in marcadas and _mesmo(s, antes)): olha(ent, s)

    parar = hass.bus.async_listen(EVENT_STATE_CHANGED, mudou)
    for s in hass.states.async_all("media_player"): olha(s.entity_id, s)

    @callback
    def fim():
        parar()
        for p in marcadas.values(): p()
        marcadas.clear()
    return fim


def _mesmo(a, b):
    return a.attributes.get("media_duration") == b.attributes.get("media_duration")
