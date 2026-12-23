"""Connects to the core the settings choose: the insurer's, or the local mock (CORE_USE_MOCK)."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from urllib.parse import urljoin

import httpx2
from pydantic import SecretStr

from claims_infra.core_system.client import Credentials, SoapCore
from claims_infra.errors import CoreConfigError
from claims_infra.settings import Settings

MOCK = Credentials("mock", SecretStr("mock"))  # the insurer's password is never sent to the mock


def endpoint(settings: Settings) -> tuple[str, Credentials]:
    if settings.core_use_mock:
        return urljoin(settings.core_mock_url, "core"), MOCK
    if not settings.core_soap_url.strip():
        raise CoreConfigError("CORE_SOAP_URL is needed when CORE_USE_MOCK is false")
    password = settings.core_soap_password
    if password is None or not password.get_secret_value().strip():
        raise CoreConfigError("CORE_SOAP_PASSWORD is needed when CORE_USE_MOCK is false")
    return settings.core_soap_url, Credentials(settings.core_soap_username, password)


@asynccontextmanager
async def connect_core(settings: Settings) -> AsyncIterator[SoapCore]:
    """Nothing is sent until the first call, so a core that is down never stops a process from
    starting."""
    url, credentials = endpoint(settings)
    timeout = settings.core_timeout_seconds
    async with httpx2.AsyncClient(timeout=timeout, trust_env=False) as http:
        yield SoapCore(http, url, credentials)
