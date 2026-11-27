import pytest

from openleadscore.enrich.fit.research.domains import DomainInput, DomainsFileError, read_domains


def test_domains_and_optional_countries() -> None:
    text = "# leads\nAlpha.example, United States\n\nbeta.example\nalpha.example,Germany\n"
    assert read_domains(text) == (
        DomainInput("alpha.example", "United States"),
        DomainInput("beta.example", None),
    )


@pytest.mark.parametrize("line", ["not a domain", "https://alpha.example/", "alpha", "-a.example"])
def test_a_line_that_is_not_a_domain_is_refused(line: str) -> None:
    with pytest.raises(DomainsFileError, match="line 2"):
        read_domains(f"alpha.example\n{line}\n")
