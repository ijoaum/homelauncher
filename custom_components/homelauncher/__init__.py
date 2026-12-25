"""HomeLauncher dentro do Home Assistant: item na barra lateral e pagina em tela cheia em /homelauncher.

A pagina e a mesma do servidor avulso (servidor/casa.py). Aqui ela conversa pelo WebSocket do Home Assistant,
com o login de quem abriu, e cada pessoa so ve e controla o que a conta dela permite.
"""
from dataclasses import dataclass
import hashlib
import json
import logging
from pathlib import Path

from aiohttp import web
from homeassistant.components import frontend, panel_custom, websocket_api
from homeassistant.components.http import HomeAssistantView, StaticPathConfig
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.dispatcher import async_dispatcher_send

from . import ponte, titulos
from .const import CONFIG, DOMINIO, ENDERECO, PAINEL, RECARREGOU

log = logging.getLogger(__name__)
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMINIO)
AQUI = Path(__file__).parent
WEB = AQUI / "web"           # index.html, fonts/, icones/ e fundos/, so no tema LarOS
MARCA = "<script>"


@dataclass
class Pagina:
    html: str
    versao: str
    cfg: dict


def _monta(arquivo: Path) -> Pagina:
    html = (WEB / "index.html").read_text("utf-8")
    js = b"".join((AQUI / "pagina" / n).read_bytes() for n in ("ponte.js", "painel.js"))
    try:
        bruto = arquivo.read_bytes()
        cfg = json.loads(bruto)
    except FileNotFoundError:
        bruto, cfg = b"", {}
    except (OSError, ValueError) as e:
        log.warning("%s ignorado: %s", arquivo, e)
        bruto, cfg = b"", {}
    versao = hashlib.sha256(html.encode() + js + bruto).hexdigest()[:12]
    html = html.replace(MARCA, f'<script src="pagina/ponte.js?v={versao}"></script>\n{MARCA}', 1)
    return Pagina(html, versao, cfg)


class Tela(HomeAssistantView):
    """So a casca da pagina, sem dado nenhum da casa: por isso abre antes do login."""
    url = ENDERECO + "/"
    extra_urls = [ENDERECO]
    name = "homelauncher"
    requires_auth = False

    async def get(self, request):
        if request.path == ENDERECO:          # a barra final faz fonts/ e pagina/ cairem no lugar certo
            raise web.HTTPFound(ENDERECO + "/")
        pagina = request.app["hass"].data.get(DOMINIO)
        if pagina is None:
            raise web.HTTPNotFound
        return web.Response(text=pagina.html, content_type="text/html", headers={
            "Cache-Control": "no-cache", "Referrer-Policy": "no-referrer", "X-Content-Type-Options": "nosniff"})


async def async_setup(hass, config):
    # Rotas e comandos nao tem como ser retirados: registra uma vez so, mesmo que a integracao seja recarregada.
    await hass.http.async_register_static_paths([
        StaticPathConfig(f"{ENDERECO}/{p.name}", str(p), True)
        for p in (AQUI / "pagina", WEB / "fonts", WEB / "icones", WEB / "fundos") if await hass.async_add_executor_job(p.is_dir)])
    hass.http.register_view(Tela())
    websocket_api.async_register_command(hass, ponte.assina)
    websocket_api.async_register_command(hass, ponte.comando)
    websocket_api.async_register_command(hass, ponte.capa)
    return True


async def async_setup_entry(hass, entry):
    pagina = await hass.async_add_executor_job(_monta, Path(hass.config.path(CONFIG)))
    hass.data[DOMINIO] = pagina
    await panel_custom.async_register_panel(
        hass, frontend_url_path=PAINEL, webcomponent_name="homelauncher-painel",
        module_url=f"{ENDERECO}/pagina/painel.js?v={pagina.versao}",
        sidebar_title="HomeLauncher", sidebar_icon="mdi:home-lightbulb", require_admin=False)
    entry.async_on_unload(titulos.vigia(hass))
    async_dispatcher_send(hass, RECARREGOU)      # telas abertas recebem a pagina e o casa.json novos
    return True


async def async_unload_entry(hass, entry):
    frontend.async_remove_panel(hass, PAINEL)
    hass.data.pop(DOMINIO, None)
    return True
