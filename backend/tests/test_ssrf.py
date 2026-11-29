import socket

import pytest

from app.utils import ssrf


def resolver_for(*addresses: str):
    return lambda host, port: list(addresses)


@pytest.mark.parametrize(
    "url",
    [
        "http://localhost/",
        "http://LOCALHOST:8080/x",
        "http://foo.localhost/",
        "http://127.0.0.1/",
        "http://127.1.2.3:9000/",
        "http://[::1]/",
        "http://10.0.0.1/",
        "http://172.16.5.4/",
        "http://192.168.0.10/",
        "http://169.254.169.254/latest/meta-data/",
        "http://100.64.0.1/",
        "http://0.0.0.0/",
        "http://[::ffff:127.0.0.1]/",
        "http://[::ffff:10.0.0.1]/",
        "http://[fe80::1]/",
        "http://[fd00:ec2::254]/",
        "http://[fc00::1]/",
        "http://metadata.google.internal/computeMetadata/v1/",
        "http://service.internal/",
        "http://printer.local/",
        "http://224.0.0.1/",
        "http://[64:ff9b::7f00:1]/",
    ],
)
def test_dangerous_urls_are_blocked_by_syntax(url: str) -> None:
    with pytest.raises(ssrf.TargetBlockedError):
        ssrf.parse_url(url, allow_private=False)


@pytest.mark.parametrize(
    "url",
    [
        "ftp://example.com/",
        "file:///etc/passwd",
        "gopher://example.com/",
        "javascript:alert(1)",
        "http://",
        "http://user:pass@example.com/",
        "http://example.com:0/",
        "http://example.com:99999/",
        "http://exa mple.com/",
        "",
        "   ",
        "http://example.com/" + "a" * 2100,
    ],
)
def test_malformed_urls_rejected(url: str) -> None:
    with pytest.raises(ssrf.TargetBlockedError):
        ssrf.parse_url(url, allow_private=False)


@pytest.mark.parametrize(
    "url", ["https://example.com", "http://8.8.8.8/health", "https://api.example.com:8443/v1?x=1"]
)
def test_public_urls_pass_syntax_check(url: str) -> None:
    parsed = ssrf.parse_url(url, allow_private=False)
    assert parsed.hostname


def test_ports_and_defaults() -> None:
    assert ssrf.parse_url("https://example.com/a?b=1").port == 443
    assert ssrf.parse_url("http://example.com").port == 80
    assert ssrf.parse_url("https://example.com/a?b=1").path_query == "/a?b=1"
    assert ssrf.parse_url("https://example.com:8443/").port == 8443


def test_dns_resolving_to_private_ip_is_blocked() -> None:
    with pytest.raises(ssrf.TargetBlockedError):
        ssrf.validate_target(
            "https://evil.example.com", resolver=resolver_for("10.1.2.3"), allow_private=False
        )


def test_one_private_record_among_public_ones_blocks_target() -> None:
    with pytest.raises(ssrf.TargetBlockedError):
        ssrf.validate_target(
            "https://mixed.example.com",
            resolver=resolver_for("93.184.216.34", "192.168.1.1"),
            allow_private=False,
        )


def test_numeric_hostname_tricks_blocked_after_resolution() -> None:
    # getaddrinfo() turns "2130706433" (decimal) into 127.0.0.1
    with pytest.raises(ssrf.TargetBlockedError):
        ssrf.validate_target("http://2130706433/", resolver=resolver_for("127.0.0.1"), allow_private=False)


def test_dns_failure_raises_resolution_error() -> None:
    def failing(host: str, port: int) -> list[str]:
        raise socket.gaierror("nope")

    with pytest.raises(ssrf.TargetResolutionError):
        ssrf.validate_target("https://nonexistent.example.com", resolver=failing, allow_private=False)


def test_public_resolution_returns_addresses() -> None:
    target = ssrf.validate_target(
        "https://api.example.com/x", resolver=resolver_for("93.184.216.34"), allow_private=False
    )
    assert target.addresses == ("93.184.216.34",)
    assert target.hostname == "api.example.com"
    assert target.is_default_port


def test_storage_validation_allows_unresolvable_hosts_but_not_private() -> None:
    def failing(host: str, port: int) -> list[str]:
        raise socket.gaierror("nope")

    assert ssrf.validate_url_for_storage(
        "https://not-live-yet.example.com", resolver=failing, allow_private=False
    )
    with pytest.raises(ssrf.TargetBlockedError):
        ssrf.validate_url_for_storage(
            "https://x.example.com", resolver=resolver_for("10.0.0.1"), allow_private=False
        )


def test_allow_private_flag_disables_checks() -> None:
    assert ssrf.parse_url("http://localhost:8000/health", allow_private=True).hostname == "localhost"
    target = ssrf.validate_target("http://10.0.0.5/", resolver=resolver_for("10.0.0.5"), allow_private=True)
    assert target.addresses == ("10.0.0.5",)


@pytest.mark.parametrize("ip", ["8.8.8.8", "1.1.1.1", "93.184.216.34", "2606:4700:4700::1111"])
def test_public_ips_not_blocked(ip: str) -> None:
    import ipaddress

    assert not ssrf.is_blocked_ip(ipaddress.ip_address(ip))
