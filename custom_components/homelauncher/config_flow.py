"""Instalacao pela tela do Home Assistant: so confirmar, nao ha nada para preencher."""
from homeassistant.config_entries import ConfigFlow

from .const import DOMINIO


class Fluxo(ConfigFlow, domain=DOMINIO):
    VERSION = 1

    async def async_step_user(self, user_input=None):
        if user_input is None:
            return self.async_show_form(step_id="user")
        return self.async_create_entry(title="HomeLauncher", data={})
