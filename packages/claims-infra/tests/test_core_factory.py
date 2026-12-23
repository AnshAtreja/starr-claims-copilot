"""Which core system the settings choose, and with whose password."""

import pytest

from claims_infra.core_system.factory import endpoint
from claims_infra.errors import CoreConfigError
from claims_infra.settings import Settings

REAL = "https://core.example/core"


def settings(**values: object) -> Settings:
    return Settings(_env_file=None, **{"core_soap_url": REAL, **values})


@pytest.mark.parametrize("mock_url", ["http://localhost:8090/", "http://localhost:8090/core"])
def test_the_mock_never_gets_the_insurers_password(mock_url: str) -> None:
    chosen = settings(core_use_mock=True, core_soap_password="s3cret", core_mock_url=mock_url)
    url, credentials = endpoint(chosen)
    assert url == "http://localhost:8090/core"
    assert credentials.password.get_secret_value() == "mock"


def test_the_insurers_core_needs_its_password() -> None:
    url, credentials = endpoint(settings(core_use_mock=False, core_soap_password="s3cret"))
    assert (url, credentials.username) == (REAL, "sandbox")
    assert "s3cret" not in repr(credentials)
    for missing in (None, " "):
        with pytest.raises(CoreConfigError):
            endpoint(settings(core_use_mock=False, core_soap_password=missing))


def test_the_insurers_core_needs_its_address() -> None:
    chosen = settings(core_use_mock=False, core_soap_password="s3cret", core_soap_url="")
    with pytest.raises(CoreConfigError, match="CORE_SOAP_URL"):
        endpoint(chosen)
