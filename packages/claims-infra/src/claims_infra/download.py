"""Download claim files from URLs sent to the eval hook, without opening an SSRF hole.

- http or https on the standard ports only, no credentials in the URL. Plain http is accepted
  because the brief does not promise https links and the danger of SSRF is the destination, which
  the next rule closes; the workbench's own uploads never use this path;
- the host must resolve only to public addresses: no loopback, private, link-local, carrier-grade
  NAT, multicast or reserved ranges, IPv4 or IPv6 (cloud metadata at 169.254.169.254 included);
- the address that was really connected to is checked once more, before anything is sent: DNS may
  have changed its answer since the first check;
- redirects are followed by hand, at most three, and every hop is checked the same way;
- the body is streamed and cut off at the size limit; it must sniff as PDF, JPEG or PNG;
- a file has two minutes in all, so a server that sends it byte by byte cannot hold a worker;
- the client must be built with trust_env=False, so no .netrc credentials or proxy settings from
  the environment are ever sent to a host a request named.

In production an egress proxy enforces the same rule for the whole server; these checks are the
first line, not the only one.
"""

import asyncio
import ipaddress
import socket
from collections.abc import Awaitable, Callable
from typing import Any
from urllib.parse import urljoin, urlsplit

import httpx2

from claims_infra.documents.render import sniff_media_type
from claims_infra.errors import FileError, FileProblem

MAX_REDIRECTS = 3
LIMIT_S = 120.0  # for one file, its redirects included
_SHARED = ipaddress.ip_network("100.64.0.0/10")  # carrier-grade NAT, not "private" to ipaddress
_NAT64 = ipaddress.ip_network("64:ff9b::/96")  # IPv6 addresses that carry an IPv4 address

type Resolver = Callable[[str, int], Awaitable[list[str]]]


class DownloadError(FileError):
    def __init__(
        self, message: str, problem: FileProblem = FileProblem.NOT_FETCHED, *, retryable: bool
    ) -> None:
        super().__init__(message, problem, retryable=retryable)


async def resolve(host: str, port: int) -> list[str]:
    infos = await asyncio.get_running_loop().getaddrinfo(host, port, type=socket.SOCK_STREAM)
    return sorted({str(info[4][0]) for info in infos})


def is_public(address: str) -> bool:
    ip = ipaddress.ip_address(address)
    if isinstance(ip, ipaddress.IPv6Address):
        embedded = _embedded_ipv4(ip)
        if embedded is not None:
            return _public(embedded)
    return _public(ip)


def _public(ip: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    return ip.is_global and not ip.is_multicast and ip not in _SHARED


def _embedded_ipv4(ip: ipaddress.IPv6Address) -> ipaddress.IPv4Address | None:
    """The IPv4 address inside an IPv4-mapped, 6to4, Teredo or NAT64 address, which would
    otherwise let '::ffff:127.0.0.1' or '64:ff9b::a9fe:a9fe' slip past the IPv4 checks."""
    if ip.ipv4_mapped is not None:
        return ip.ipv4_mapped
    if ip.sixtofour is not None:
        return ip.sixtofour
    if ip.teredo is not None:
        return ip.teredo[1]
    if ip in _NAT64:
        return ipaddress.IPv4Address(int(ip) & 0xFFFFFFFF)
    return None


def check_url(url: str) -> tuple[str, int]:
    """The host and port, if the URL is acceptable; raises otherwise."""
    parts = urlsplit(url)
    if parts.scheme not in ("https", "http"):
        raise DownloadError("only http and https URLs are accepted", retryable=False)
    if parts.username or parts.password or not parts.hostname:
        raise DownloadError("URL must name a host and carry no credentials", retryable=False)
    try:
        port = parts.port
    except ValueError as exc:
        raise DownloadError("URL has an invalid port", retryable=False) from exc
    if port not in (None, 80, 443):
        raise DownloadError("only the standard web ports are accepted", retryable=False)
    return parts.hostname, port or (443 if parts.scheme == "https" else 80)


async def check_host(host: str, port: int, resolver: Resolver) -> None:
    try:
        addresses = await resolver(host, port)
    except OSError as exc:
        raise DownloadError(f"cannot resolve host: {exc}", retryable=True) from exc
    if not addresses or not all(is_public(address) for address in addresses):
        raise DownloadError("host resolves to a non-public address", retryable=False)


async def download(
    url: str,
    client: httpx2.AsyncClient,
    *,
    max_bytes: int,
    resolver: Resolver = resolve,
    limit_s: float = LIMIT_S,
) -> bytes:
    try:
        async with asyncio.timeout(limit_s):
            return await _download(url, client, max_bytes, resolver)
    except TimeoutError as exc:
        raise DownloadError(f"not complete after {limit_s:g} s", retryable=True) from exc


async def _download(
    url: str, client: httpx2.AsyncClient, max_bytes: int, resolver: Resolver
) -> bytes:
    for _ in range(MAX_REDIRECTS + 1):
        await check_host(*check_url(url), resolver)
        try:
            async with client.stream(
                "GET", url, follow_redirects=False, extensions={"trace": _check_connected}
            ) as response:
                if response.is_redirect and "location" in response.headers:
                    url = urljoin(url, response.headers["location"])
                    continue
                _check_status(response.status_code)
                data = await _read_limited(response, max_bytes)
        except httpx2.TransportError as exc:
            raise DownloadError(f"network error: {type(exc).__name__}", retryable=True) from exc
        if sniff_media_type(data) is None:
            problem = FileProblem.WRONG_TYPE
            raise DownloadError("not a PDF, JPEG or PNG file", problem, retryable=False)
        return data
    raise DownloadError("too many redirects", retryable=False)


async def _check_connected(event: str, info: dict[str, Any]) -> None:
    """The HTTP client reports each step. A connection is refused as soon as it stands, before the
    request goes out. One that is used again was checked when it was made."""
    if event != "connection.connect_tcp.complete":
        return
    connection = info["return_value"]
    if not is_public(connection.get_extra_info("server_addr")[0]):
        await connection.aclose()
        raise DownloadError("host connects to a non-public address", retryable=False)


def _check_status(status: int) -> None:
    if status >= 400:
        retryable = status in (408, 425, 429) or status >= 500
        raise DownloadError(f"HTTP {status}", retryable=retryable)


async def _read_limited(response: httpx2.Response, max_bytes: int) -> bytes:
    message = f"file larger than {max_bytes} bytes"
    declared = response.headers.get("content-length")
    if declared and declared.isdigit() and int(declared) > max_bytes:
        raise DownloadError(message, FileProblem.TOO_LARGE, retryable=False)
    chunks: list[bytes] = []
    size = 0
    async for chunk in response.aiter_bytes():
        size += len(chunk)
        if size > max_bytes:
            raise DownloadError(message, FileProblem.TOO_LARGE, retryable=False)
        chunks.append(chunk)
    return b"".join(chunks)
