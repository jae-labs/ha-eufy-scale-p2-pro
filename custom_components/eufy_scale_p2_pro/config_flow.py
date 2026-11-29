"""EufyLife account setup."""
import voluptuous as vol
from homeassistant.config_entries import ConfigFlow
from homeassistant.const import CONF_EMAIL, CONF_PASSWORD
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import TextSelector, TextSelectorConfig, TextSelectorType
from .api.client import AuthenticationError, Client, CloudError
from .const import DOMAIN


class ScaleFlow(ConfigFlow, domain=DOMAIN):
    VERSION = 1

    async def async_step_user(self, user_input=None):
        errors = {}
        if user_input is not None:
            email = user_input[CONF_EMAIL].strip()
            country = user_input["country"].strip().upper()
            if len(country) != 2 or not country.isalpha():
                errors["base"] = "invalid_country"
            else:
                client = Client(async_get_clientsession(self.hass), email, user_input[CONF_PASSWORD], country)
                try:
                    await client.login()
                except AuthenticationError:
                    errors["base"] = "invalid_auth"
                except CloudError:
                    errors["base"] = "cannot_connect"
                else:
                    await self.async_set_unique_id(client.user_id)
                    self._abort_if_unique_id_configured()
                    return self.async_create_entry(title="Eufy Smart Scale P2 Pro", data={CONF_EMAIL: email, CONF_PASSWORD: user_input[CONF_PASSWORD], "country": country})
        return self.async_show_form(step_id="user", data_schema=vol.Schema({vol.Required(CONF_EMAIL): str, vol.Required(CONF_PASSWORD): TextSelector(TextSelectorConfig(type=TextSelectorType.PASSWORD)), vol.Required("country", default=self.hass.config.country or "IE"): str}), errors=errors)

    async def async_step_reauth(self, entry_data):
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(self, user_input=None):
        errors = {}
        entry = self._get_reauth_entry()
        if user_input is not None:
            client = Client(async_get_clientsession(self.hass), entry.data[CONF_EMAIL], user_input[CONF_PASSWORD], entry.data["country"])
            try:
                await client.login()
                await self.async_set_unique_id(client.user_id)
                self._abort_if_unique_id_mismatch()
                return self.async_update_reload_and_abort(entry, data_updates={CONF_PASSWORD: user_input[CONF_PASSWORD]})
            except AuthenticationError:
                errors["base"] = "invalid_auth"
            except CloudError:
                errors["base"] = "cannot_connect"
        return self.async_show_form(step_id="reauth_confirm", data_schema=vol.Schema({vol.Required(CONF_PASSWORD): TextSelector(TextSelectorConfig(type=TextSelectorType.PASSWORD))}), errors=errors)
