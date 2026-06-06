import ipaddress
from urllib.parse import urlparse, urlunparse

MAX_URL_LENGTH = 2048

BLOCKED_DOMAINS = {
    "evil.com",
    "malware.example.com",
    "phishing.example.com",
}


def is_blocked_domain(hostname: str | None) -> bool:
    if hostname is None:
        return True
    normalized = hostname.lower()
    return normalized in BLOCKED_DOMAINS or any(
        normalized.endswith(f".{blocked}") for blocked in BLOCKED_DOMAINS
    )


def validate_url(url: str) -> str:
    """Format check, normalization, and blocklist validation."""
    normalized_input = url.strip()
    if not normalized_input:
        raise ValueError("URL is required")

    if len(normalized_input) > MAX_URL_LENGTH:
        raise ValueError("URL exceeds max length")

    parsed = urlparse(normalized_input)
    scheme = parsed.scheme.lower()
    if scheme not in ("http", "https"):
        raise ValueError("Invalid scheme")

    if not parsed.hostname:
        raise ValueError("URL must include a valid hostname")

    hostname = parsed.hostname.lower()
    if is_blocked_domain(hostname):
        raise ValueError("URL is on blocklist")

    try:
        ip = ipaddress.ip_address(hostname)
    except ValueError:
        ip = None

    if hostname == "localhost":
        raise ValueError("Localhost is not allowed")

    if ip is not None and (
        ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved
    ):
        raise ValueError("Private or local IP addresses are not allowed")

    port = parsed.port
    if port is not None and ((scheme == "http" and port == 80) or (scheme == "https" and port == 443)):
        port = None

    netloc = hostname
    if parsed.username:
        netloc = parsed.username
        if parsed.password:
            netloc += f":{parsed.password}"
        netloc += f"@{hostname}"
    if port is not None:
        netloc += f":{port}"

    normalized_path = parsed.path or "/"

    return urlunparse(
        (scheme, netloc, normalized_path, parsed.params, parsed.query, parsed.fragment)
    )
