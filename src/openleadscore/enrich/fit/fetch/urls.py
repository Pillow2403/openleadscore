"""Host and same-site checks for shop domains."""

from urllib.parse import urlsplit


def registrable(host: str) -> str:
    """The host in lower case without a leading "www." (enough to compare shop domains)."""
    return (host or "").lower().removeprefix("www.")


def same_site(url: str, domain: str) -> bool:
    """`url` is on `domain` or one of its subdomains."""
    host = registrable(urlsplit(url).hostname or "")
    return host == domain or host.endswith(f".{domain}")
