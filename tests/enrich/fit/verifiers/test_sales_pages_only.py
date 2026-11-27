import pytest

from fit_support import claim, ev, run, wig_verifier
from openleadscore.enrich.fit.verifiers import Claim


@pytest.mark.parametrize(
    "path", ["/blog/new-arrivals", "/News/2030", "/article/1", "/post/x", "/press"]
)
def test_evidence_only_from_blog_or_news_is_rejected(path: str) -> None:
    step = run(
        wig_verifier("competitor_brands", "sales_pages_only"), claim("Aderans", "q", path=path)
    )
    assert step is not None
    assert (step.claim.value, step.reason) == ("unknown", "non_sales_page")


def test_no_evidence_at_all_is_rejected_the_same_way() -> None:
    step = run(wig_verifier("competitor_brands", "sales_pages_only"), claim("Aderans"))
    assert step is not None and step.reason == "non_sales_page"


def test_blog_evidence_is_dropped_and_shop_evidence_kept() -> None:
    mixed = Claim("Aderans", 0.9, (ev("blog quote", "/blog/a"), ev("shop quote", "/shop/wigs")))
    step = run(wig_verifier("competitor_brands", "sales_pages_only"), mixed)
    assert step is not None
    assert step.reason is None
    assert [e.quote for e in step.claim.evidence] == ["shop quote"]


def test_unknown_is_left_alone() -> None:
    assert run(wig_verifier("competitor_brands", "sales_pages_only"), claim("unknown")) is None
