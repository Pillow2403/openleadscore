"""Read the domains file of a research run: `domain` or `domain,country` per line.

Blank lines and lines starting with `#` are skipped; domains are lower-cased and the first line of
a repeated domain wins.
"""

from dataclasses import dataclass

from openleadscore.normalize.domains import DOMAIN


class DomainsFileError(ValueError):
    """A line of the domains file is not a domain."""


@dataclass(frozen=True, slots=True)
class DomainInput:
    domain: str
    country: str | None = None


def read_domains(text: str) -> tuple[DomainInput, ...]:
    found: dict[str, DomainInput] = {}
    for number, line in enumerate(text.splitlines(), start=1):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        domain, _, country = (part.strip() for part in line.partition(","))
        domain = domain.lower()
        if not DOMAIN.match(domain):
            raise DomainsFileError(f"line {number}: {domain!r} is not a domain")
        found.setdefault(domain, DomainInput(domain, country or None))
    return tuple(found.values())
