"""Config flow: sign in with the My In&box account."""

from __future__ import annotations

import logging
from collections.abc import Mapping
from typing import Any

import probatio
from homeassistant.components.bluetooth import BluetoothServiceInfoBleak
from homeassistant.config_entries import (
    SOURCE_REAUTH,
    SOURCE_RECONFIGURE,
    ConfigFlow,
    ConfigFlowResult,
)
from homeassistant.const import CONF_EMAIL, CONF_PASSWORD
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import (
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)

from . import token_to_data
from .api import InemotionAuthError, InemotionClient, InemotionError
from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)


def _schema(email: str | None = None) -> probatio.Schema:
    email_key = (
        probatio.Required(CONF_EMAIL, default=email)
        if email
        else probatio.Required(CONF_EMAIL)
    )
    return probatio.Schema(
        {
            email_key: TextSelector(
                TextSelectorConfig(type=TextSelectorType.EMAIL, autocomplete="email")
            ),
            probatio.Required(probatio.Secret(CONF_PASSWORD)): TextSelector(
                TextSelectorConfig(
                    type=TextSelectorType.PASSWORD, autocomplete="current-password"
                )
            ),
        }
    )


class InemotionConfigFlow(ConfigFlow, domain=DOMAIN):
    """Sign in; the password is only used to get tokens and is never stored."""

    VERSION = 1

    async def async_step_bluetooth(
        self, discovery_info: BluetoothServiceInfoBleak
    ) -> ConfigFlowResult:
        """Offer to sign in when an In&box wakes up near Home Assistant."""
        if self._async_current_entries():
            return self.async_abort(reason="already_configured")
        await self.async_set_unique_id(DOMAIN)  # one discovery prompt, whatever the box
        self._abort_if_unique_id_configured()
        return await self.async_step_user()

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask for the account credentials."""
        errors: dict[str, str] = {}
        if user_input is not None:
            client = InemotionClient(async_get_clientsession(self.hass))
            try:
                account_id = await client.login(
                    user_input[CONF_EMAIL], user_input[CONF_PASSWORD]
                )
            except InemotionAuthError:
                errors["base"] = "invalid_auth"
            except InemotionError:
                errors["base"] = "cannot_connect"
            except Exception:
                _LOGGER.exception("Unexpected error during sign-in")
                errors["base"] = "unknown"
            else:
                assert client.token is not None  # noqa: S101 (set by login)
                data = {
                    CONF_EMAIL: user_input[CONF_EMAIL],
                    **token_to_data(client.token),
                }
                await self.async_set_unique_id(str(account_id), raise_on_progress=False)
                if self.source in (SOURCE_REAUTH, SOURCE_RECONFIGURE):
                    entry = (
                        self._get_reauth_entry()
                        if self.source == SOURCE_REAUTH
                        else self._get_reconfigure_entry()
                    )
                    self._abort_if_unique_id_mismatch(reason="wrong_account")
                    return self.async_update_reload_and_abort(entry, data=data)
                self._abort_if_unique_id_configured()
                return self.async_create_entry(title=user_input[CONF_EMAIL], data=data)
        email = user_input[CONF_EMAIL] if user_input else None
        if self.source in (SOURCE_REAUTH, SOURCE_RECONFIGURE) and email is None:
            entry = (
                self._get_reauth_entry()
                if self.source == SOURCE_REAUTH
                else self._get_reconfigure_entry()
            )
            email = entry.data.get(CONF_EMAIL)
        return self.async_show_form(
            step_id="reauth_confirm"
            if self.source == SOURCE_REAUTH
            else "reconfigure"
            if self.source == SOURCE_RECONFIGURE
            else "user",
            data_schema=_schema(email),
            errors=errors,
        )

    async def async_step_reauth(
        self, entry_data: Mapping[str, Any]
    ) -> ConfigFlowResult:
        """Tokens expired or revoked."""
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Sign in again."""
        return await self.async_step_user(user_input)

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Sign in again, e.g. after a password change."""
        return await self.async_step_user(user_input)
