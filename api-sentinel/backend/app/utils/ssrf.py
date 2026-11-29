"""SSRF protection helpers.

Monitoring user supplied URLs from inside our network is a classic
Server-Side Request Forgery vector. This module provides:

* syntactic URL validation (scheme, credentials, port, length),
* a hostname deny-list (``localhost``, ``*.internal`` …),
* DNS resolution with every resolved address checked against non-public
  ranges (private, loopback, link-local, CGNAT, multicast, reserved, cloud
  metadata, IPv4-mapped/6to4/Teredo/NAT64 tricks).

The health checker calls :func:`validate_target` for the initial URL *and for
every redirect hop*, then connects to the **validated IP address** (pinning),
which closes the DNS-rebinding window between "check" and "use".

Known limitations are documented in the README (e.g. a hostile authoritative
DNS server answering differently per query is handled by IP pinning, but
network-level egress filtering is still recommended defence in depth).
"""

from __future__ import annotations

import ipaddress
import socket
from collections.abc import Callable
from dataclasses import dataclass
from urllib.parse import urlsplit

from app.core.config import get_settings

MAX_URL_LENGTH = 2048
ALLOWED_SCHEMES = ("http", "https")

IPAddress = ipaddress.IPv4Address | ipaddress.IPv6Address

BLOCKED_HOSTNAMES = frozenset(
    {
        "localhost",
        "localhost.localdomain",
        "ip6-localhost",
        "ip6-loopback",
        "metadata",
        "metadata.google.internal",
        "instance-data",
        "kubernetes.default.svc",
    }
)
BLOCKED_HOST_SUFFIXES = (
    ".localhost",
    ".local",
    ".internal",
    ".intranet",
    ".lan",
    ".corp",
    ".home",
    ".svc",
    ".cluster.local",
)
METADATA_ADDRESSES = frozenset(
    ipaddress.ip_address(a) for a in ("169.254.169.254", "169.254.170.2", "100.100.100.200", "fd00:ec2::254")
)
EXTRA_BLOCKED_NETWORKS = tuple(
    ipaddress.ip_network(n)
    for n in (
        "100.64.0.0/10",  # carrier-grade NAT
        "192.0.0.0/24",  # IETF protocol assignments
        "198.18.0.0/15",  # benchmarking
        "64:ff9b::/96",  # NAT64 (can reach private IPv4)
        "64:ff9b:1::/48",
        "2002::/16",  # 6to4
    )
)


class TargetBlockedError(ValueError):
    """The URL targets a disallowed (non-public / malformed) destination."""


class TargetResolutionError(ValueError):
    """The hostname could not be resolved via DNS."""


Resolver = Callable[[str, int], list[str]]


@dataclass(frozen=True)
class ParsedUrl:
    scheme: str
    hostname: str  # ASCII (IDNA) form, lowercase, no trailing dot
    port: int
    path_query: str
    is_ip_literal: bool

    @property
    def is_default_port(self) -> bool:
        return self.port == (443 if self.scheme == "https" else 80)


@dataclass(frozen=True)
class ValidatedTarget:
    """A URL whose destination addresses were resolved and verified as public."""

    url: str
    scheme: str
    hostname: str
    port: int
    path_query: str
    addresses: tuple[str, ...]

    @property
    def is_default_port(self) -> bool:
        return self.port == (443 if self.scheme == "https" else 80)


def default_resolver(host: str, port: int) -> list[str]:
    """Resolve ``host`` to a de-duplicated list of IP address strings."""
    infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    return list(dict.fromkeys(str(info[4][0]) for info in infos))


def is_blocked_ip(ip: IPAddress) -> bool:
    """Return True if ``ip`` must never be contacted by the monitoring engine."""
    if isinstance(ip, ipaddress.IPv6Address):
        if ip.ipv4_mapped is not None:
            return is_blocked_ip(ip.ipv4_mapped)
        if ip.sixtofour is not None and is_blocked_ip(ip.sixtofour):
            return True
        if ip.teredo is not None:
            server, client = ip.teredo
            if is_blocked_ip(server) or is_blocked_ip(client):
                return True
    return (
        not ip.is_global
        or ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_multicast
        or ip.is_reserved
        or ip.is_unspecified
        or ip in METADATA_ADDRESSES
        or any(ip in network for network in EXTRA_BLOCKED_NETWORKS)
    )


def _parse_ip(value: str) -> IPAddress | None:
    try:
        return ipaddress.ip_address(value.split("%", 1)[0])
    except ValueError:
        return None


def _hostname_blocked(hostname: str) -> bool:
    return hostname in BLOCKED_HOSTNAMES or hostname.endswith(BLOCKED_HOST_SUFFIXES)


def parse_url(url: str, *, allow_private: bool | None = None) -> ParsedUrl:
    """Syntactically validate ``url`` (no DNS). Raises :class:`TargetBlockedError`."""
    if allow_private is None:
        allow_private = get_settings().allow_private_targets
    if not isinstance(url, str) or not url.strip():
        raise TargetBlockedError("URL must not be empty")
    url = url.strip()
    if len(url) > MAX_URL_LENGTH:
        raise TargetBlockedError(f"URL must not exceed {MAX_URL_LENGTH} characters")
    if any(ord(ch) < 33 or ord(ch) == 127 for ch in url):
        raise TargetBlockedError("URL must not contain spaces or control characters")

    try:
        parts = urlsplit(url)
        port = parts.port
    except ValueError as exc:
        raise TargetBlockedError("URL is malformed") from exc

    scheme = parts.scheme.lower()
    if scheme not in ALLOWED_SCHEMES:
        raise TargetBlockedError("URL scheme must be http or https")
    if parts.username is not None or parts.password is not None:
        raise TargetBlockedError("URLs with embedded credentials are not allowed")
    hostname = (parts.hostname or "").rstrip(".").lower()
    if not hostname:
        raise TargetBlockedError("URL must contain a hostname")
    if port == 0:
        raise TargetBlockedError("URL port is invalid")
    if port is None:
        port = 443 if scheme == "https" else 80

    ip = _parse_ip(hostname)
    if ip is None:
        try:
            hostname = hostname.encode("idna").decode("ascii")
        except UnicodeError as exc:
            raise TargetBlockedError("URL hostname is invalid") from exc
        if not allow_private and _hostname_blocked(hostname):
            raise TargetBlockedError("URL points to a blocked hostname")
    elif not allow_private and is_blocked_ip(ip):
        raise TargetBlockedError("URL points to a private or non-public IP address")

    path_query = parts.path or "/"
    if parts.query:
        path_query = f"{path_query}?{parts.query}"
    return ParsedUrl(
        scheme=scheme,
        hostname=str(ip) if ip is not None else hostname,
        port=port,
        path_query=path_query,
        is_ip_literal=ip is not None,
    )


def resolve_addresses(
    parsed: ParsedUrl,
    *,
    resolver: Resolver | None = None,
    allow_private: bool | None = None,
) -> tuple[str, ...]:
    """Resolve and verify ``parsed``; return only public addresses.

    Raises :class:`TargetResolutionError` when DNS fails and
    :class:`TargetBlockedError` if *any* answer is non-public (a single private
    record is enough to refuse the target, defeating split-horizon tricks).
    """
    if allow_private is None:
        allow_private = get_settings().allow_private_targets
    if parsed.is_ip_literal:
        addresses = [parsed.hostname]
    else:
        resolve = resolver or default_resolver
        try:
            addresses = resolve(parsed.hostname, parsed.port)
        except (socket.gaierror, UnicodeError, OSError) as exc:
            raise TargetResolutionError(f"DNS resolution failed for {parsed.hostname}") from exc
        if not addresses:
            raise TargetResolutionError(f"DNS resolution returned no addresses for {parsed.hostname}")

    verified: list[str] = []
    for raw in addresses:
        ip = _parse_ip(raw)
        if ip is None:
            raise TargetBlockedError("DNS returned an invalid address")
        if not allow_private and is_blocked_ip(ip):
            raise TargetBlockedError("Hostname resolves to a private or non-public IP address")
        verified.append(str(ip))
    return tuple(verified)


def validate_target(
    url: str,
    *,
    resolver: Resolver | None = None,
    allow_private: bool | None = None,
) -> ValidatedTarget:
    """Full validation: syntax + DNS + address checks."""
    parsed = parse_url(url, allow_private=allow_private)
    addresses = resolve_addresses(parsed, resolver=resolver, allow_private=allow_private)
    return ValidatedTarget(
        url=url.strip(),
        scheme=parsed.scheme,
        hostname=parsed.hostname,
        port=parsed.port,
        path_query=parsed.path_query,
        addresses=addresses,
    )


def validate_url_for_storage(
    url: str,
    *,
    resolver: Resolver | None = None,
    allow_private: bool | None = None,
) -> str:
    """Validate a URL when it is saved; returns the cleaned URL.

    Hosts that do not resolve *yet* are accepted (the user may be monitoring an
    API that is not live), but any resolvable host must be public. The URL is
    validated again, including DNS, at every check.
    """
    parsed = parse_url(url, allow_private=allow_private)
    try:
        resolve_addresses(parsed, resolver=resolver, allow_private=allow_private)
    except TargetResolutionError:
        pass
    return url.strip()
