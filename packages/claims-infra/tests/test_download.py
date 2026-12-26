"""The eval hook's downloader: shape checks, address checks on every hop, limits and errors."""

import asyncio
from collections.abc import Callable

import httpx2
import pytest

from claims_infra.download import DownloadError, check_url, download

PDF = b"%PDF-1.4\n%test\n"
PUBLIC = ["93.184.216.34"]


def resolver(table: dict[str, list[str]]) -> Callable[[str, int], object]:
    async def resolve(host: str, port: int) -> list[str]:
        if host not in table:
            raise OSError("unknown host")
        return table[host]

    return resolve


def fetch(handler: Callable[[httpx2.Request], httpx2.Response], url: str, *,
          table: dict[str, list[str]] | None = None, max_bytes: int = 1000) -> bytes:  # fmt: skip
    async def go() -> bytes:
        async with httpx2.AsyncClient(transport=httpx2.MockTransport(handler)) as client:
            return await download(
                url, client, max_bytes=max_bytes,
                resolver=resolver(table or {"files.test": PUBLIC}),  # type: ignore[arg-type]
            )  # fmt: skip

    return asyncio.run(go())


@pytest.mark.parametrize(
    ("url", "expected"),
    [
        ("https://files.test/a.pdf", ("files.test", 443)),
        ("http://files.test/a", ("files.test", 80)),
    ],
)
def test_web_urls_on_standard_ports_are_accepted(url: str, expected: tuple[str, int]) -> None:
    assert check_url(url) == expected


@pytest.mark.parametrize(
    "url",
    [
        "ftp://files.test/a.pdf",
        "file:///etc/passwd",
        "https://user:secret@files.test/a.pdf",
        "https://files.test:8443/a.pdf",
        "http://files.test:22/",
        "https:///a.pdf",
    ],
)
def test_other_urls_are_refused(url: str) -> None:
    with pytest.raises(DownloadError) as error:
        check_url(url)
    assert not error.value.retryable


def test_a_public_pdf_downloads() -> None:
    assert (
        fetch(lambda request: httpx2.Response(200, content=PDF), "https://files.test/a.pdf") == PDF
    )


@pytest.mark.parametrize("address", ["127.0.0.1", "10.1.2.3", "169.254.169.254", "::1", "fd00::1"])
def test_hosts_resolving_to_internal_addresses_are_refused(address: str) -> None:
    with pytest.raises(DownloadError, match="non-public") as error:
        fetch(lambda r: httpx2.Response(200, content=PDF), "https://evil.test/a.pdf",
              table={"evil.test": [address]})  # fmt: skip
    assert not error.value.retryable


def test_one_internal_address_among_public_ones_is_enough_to_refuse() -> None:
    with pytest.raises(DownloadError, match="non-public"):
        fetch(lambda r: httpx2.Response(200, content=PDF), "https://mixed.test/a.pdf",
              table={"mixed.test": [*PUBLIC, "192.168.0.10"]})  # fmt: skip


def test_every_redirect_hop_is_checked() -> None:
    def handler(request: httpx2.Request) -> httpx2.Response:
        if request.url.host == "files.test":
            return httpx2.Response(302, headers={"location": "https://metadata.test/latest"})
        return httpx2.Response(200, content=PDF)

    with pytest.raises(DownloadError, match="non-public"):
        fetch(handler, "https://files.test/a.pdf",
              table={"files.test": PUBLIC, "metadata.test": ["169.254.169.254"]})  # fmt: skip


def test_redirects_to_public_hosts_are_followed_a_few_times_only() -> None:
    hops: list[str] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        hops.append(request.url.path)
        n = int(request.url.path.strip("/") or 0)
        return httpx2.Response(302, headers={"location": f"/{n + 1}"})

    with pytest.raises(DownloadError, match="too many redirects"):
        fetch(handler, "https://files.test/0")
    assert hops == ["/0", "/1", "/2", "/3"]


def test_declared_size_over_the_limit_is_refused_before_reading() -> None:
    big = httpx2.Response(200, content=PDF + b"x" * 2000)
    with pytest.raises(DownloadError, match="larger than"):
        fetch(lambda r: big, "https://files.test/a.pdf")


def test_streamed_size_over_the_limit_is_cut_off() -> None:
    def handler(request: httpx2.Request) -> httpx2.Response:
        return httpx2.Response(200, stream=httpx2.ByteStream(PDF + b"x" * 2000))

    with pytest.raises(DownloadError, match="larger than"):
        fetch(handler, "https://files.test/a.pdf")


def test_files_that_are_not_pdf_jpeg_or_png_are_refused() -> None:
    with pytest.raises(DownloadError, match="not a PDF"):
        fetch(lambda r: httpx2.Response(200, content=b"<html>"), "https://files.test/a.pdf")


@pytest.mark.parametrize(
    ("status", "retryable"), [(404, False), (403, False), (429, True), (503, True)]
)
def test_http_errors_say_whether_a_retry_can_help(status: int, retryable: bool) -> None:
    with pytest.raises(DownloadError, match=f"HTTP {status}") as error:
        fetch(lambda r: httpx2.Response(status), "https://files.test/a.pdf")
    assert error.value.retryable is retryable


def test_network_and_dns_failures_are_retryable() -> None:
    def broken(request: httpx2.Request) -> httpx2.Response:
        raise httpx2.ConnectError("connection refused", request=request)

    with pytest.raises(DownloadError, match="network error") as error:
        fetch(broken, "https://files.test/a.pdf")
    assert error.value.retryable
    with pytest.raises(DownloadError, match="cannot resolve") as error:
        fetch(broken, "https://unknown.test/a.pdf")
    assert error.value.retryable


def test_a_server_that_never_finishes_is_given_up_and_tried_later() -> None:
    class Drip(httpx2.AsyncByteStream):
        async def __aiter__(self):  # type: ignore[no-untyped-def]
            while True:
                yield b"%"
                await asyncio.sleep(0.005)

    async def go() -> bytes:
        transport = httpx2.MockTransport(lambda request: httpx2.Response(200, stream=Drip()))
        async with httpx2.AsyncClient(transport=transport) as client:
            return await download(
                "https://files.test/a.pdf", client, max_bytes=1000,
                resolver=resolver({"files.test": PUBLIC}), limit_s=0.05,  # type: ignore[arg-type]
            )  # fmt: skip

    with pytest.raises(DownloadError, match="not complete") as error:
        asyncio.run(go())
    assert error.value.retryable


def test_an_address_that_changed_after_the_check_gets_no_request(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """DNS rebinding: the first answer is a public address, the second one leads inside."""
    received: list[bytes] = []

    async def inside(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        received.append(await reader.read(100))
        writer.close()

    async def go() -> None:
        server = await asyncio.start_server(inside, "127.0.0.1", 0)
        port = server.sockets[0].getsockname()[1]
        monkeypatch.setattr("claims_infra.download.check_url", lambda url: ("localhost", port))
        async with server, httpx2.AsyncClient(trust_env=False) as client:
            await download(f"http://localhost:{port}/a.pdf", client, max_bytes=1000,
                           resolver=resolver({"localhost": PUBLIC}))  # type: ignore[arg-type]  # fmt: skip

    with pytest.raises(DownloadError, match="connects to a non-public") as error:
        asyncio.run(go())
    assert not error.value.retryable
    assert received in ([], [b""])  # connected, and hung up without a word
