"""`ols discover` against a fictional Overpass server: files, summary, attribution, errors."""

from pathlib import Path

import httpx
import pytest
from typer.testing import CliRunner

from discovery_support import FakeOverpass, answer, area_tags, element, store
from openleadscore.cli import app
from openleadscore.cli import discover as discover_cli
from openleadscore.discovery.osm import ATTRIBUTION, USER_AGENT

runner = CliRunner()
WIG = Path(__file__).parents[1] / "rulesets/examples/wig_wholesale/ruleset.yaml"


def ri(*elements: dict) -> dict:  # type: ignore[type-arg]
    data = answer(*elements)
    data["elements"][0] = area_tags("US-RI", "Rhode Island")
    return data


@pytest.fixture
def server(monkeypatch: pytest.MonkeyPatch) -> FakeOverpass:
    fake = FakeOverpass(
        {
            "wigs": ri(
                element("node", 11, shop="wigs", website="https://wigs-one.example",
                        email="hi@wigs-one.example", phone="+1 401 555 0111"),
                element("node", 12, shop="wigs", website="https://www.facebook.com/wigs2"),
            ),
            "hairdresser_supply": ri(element("way", 30, shop="hairdresser_supply",
                                             website="https://supply.example")),
            "hairdresser": ri(
                element("node", 21, shop="hairdresser", website="https://chain.example/one",
                        phone="+1 401 555 0121"),
                element("node", 22, shop="hairdresser", website="https://chain.example/two"),
                element("node", 23, shop="hairdresser", website="https://gmail.com"),
                element("node", 24, shop="hairdresser"),
            ),
        }
    )  # fmt: skip
    monkeypatch.setattr(discover_cli, "make_client", fake.client)
    return fake


def args(tmp: Path, *extra: str) -> list[str]:
    return ["discover", "--ruleset", str(WIG), "--area", "US-RI", "--out",
            str(tmp / "raw" / "ri.txt"), "--db", str(tmp / "ols.sqlite"), *extra]  # fmt: skip


def test_discover_writes_the_domains_file_and_the_csv(tmp_path: Path, server: FakeOverpass) -> None:
    store(tmp_path / "ols.sqlite").close()
    result = runner.invoke(app, args(tmp_path))
    assert result.exit_code == 0, result.output
    assert (tmp_path / "raw" / "ri.txt").read_text().splitlines() == [
        "chain.example,United States",
        "supply.example,United States",
        "wigs-one.example,United States",
    ]
    csv_lines = (tmp_path / "raw" / "ri.csv").read_text().splitlines()
    assert csv_lines[0] == f"# {ATTRIBUTION}"
    assert csv_lines[1].startswith("domain,is_key,location_count,skip_reason,name,website")
    assert csv_lines[2].startswith(
        "chain.example,1,2,,,https://chain.example/one,,'+1 401 555"
    )  # BL-071
    assert csv_lines[2].endswith(",Rhode Island,United States,node,21,hairdresser,shop=hairdresser")
    assert len(csv_lines) == 2 + 7  # attribution, header, every place
    lines = result.stdout.splitlines()
    assert "ODbL" in lines[0]
    assert lines[1].endswith(
        "(osm_overpass, US-RI, https://overpass-api.de/api/interpreter): succeeded"
    )
    assert "Queries: 3 sent, 0 answered from the cache" in lines
    assert "Places by type: wig_shop 2, hairdresser 4, hair_supply 1" in lines
    assert "Places: 7; with website 6, email 1, phone 2" in lines
    assert "Without a research domain: platform 1, personal_email 1, no_website 1" in lines
    assert "Domains after dedupe: 3; with 2 or more places: 1" in lines
    assert lines[-1] == ATTRIBUTION
    again = runner.invoke(app, args(tmp_path, "--types", "wig_shop, hair_supply"))
    assert again.exit_code == 0 and "Queries: 0 sent, 2 answered from the cache" in again.stdout
    assert len(server.requests) == 3
    assert not (tmp_path / "raw" / "calls.csv").exists()  # only with --call-list


def test_the_call_list_has_the_places_without_a_website_of_their_own(
    tmp_path: Path, server: FakeOverpass
) -> None:
    store(tmp_path / "ols.sqlite").close()
    calls = tmp_path / "raw" / "calls.csv"
    result = runner.invoke(app, args(tmp_path, "--call-list", str(calls)))
    assert result.exit_code == 0, result.output
    lines = calls.read_text().splitlines()
    assert lines[0] == f"# {ATTRIBUTION}"
    assert lines[1] == "name,phone,email,address,state,country,osm_type,osm_id,website,reason"
    assert lines[2:] == [
        ",,,,Rhode Island,United States,node,12,https://www.facebook.com/wigs2,platform",
        ",,,,Rhode Island,United States,node,23,https://gmail.com,personal_email",
        ",,,,Rhode Island,United States,node,24,,no_website",
    ]
    assert f"Call list (3 places without a website or with a platform page): {calls}" in (
        result.stdout.splitlines()
    )


def test_a_stop_exits_1_and_says_why(tmp_path: Path, server: FakeOverpass) -> None:
    store(tmp_path / "ols.sqlite").close()
    server.respond = lambda request: httpx.Response(504)
    result = runner.invoke(app, args(tmp_path))
    assert result.exit_code == 1
    assert "Discovery stopped after 1 queries: http_504" in result.stderr
    assert not (tmp_path / "raw").exists()


def test_an_own_endpoint_and_no_cache(tmp_path: Path, server: FakeOverpass) -> None:
    store(tmp_path / "ols.sqlite").close()
    extra = ("--endpoint", "https://own.example/api", "--own-endpoint", "--cache-days", "0")
    assert runner.invoke(app, args(tmp_path, *extra)).exit_code == 0
    assert runner.invoke(app, args(tmp_path, *extra)).exit_code == 0
    assert {str(r.url) for r in server.requests} == {"https://own.example/api"}
    assert len(server.requests) == 6


@pytest.mark.parametrize(
    ("extra", "message"),
    [
        (("--types", "wig_shop,spa"), "unknown types ['spa']"),
        (("--area", "Rhode Island"), "not an ISO 3166-2 code"),
        (("--area", "USA"), "or a country code such as US"),
        (("--cache-days", "-1"), "--cache-days must be 0 or more"),
    ],
)
def test_invalid_options(
    tmp_path: Path, server: FakeOverpass, extra: tuple[str, ...], message: str
) -> None:
    result = runner.invoke(app, args(tmp_path, *extra))
    assert result.exit_code == 2 and message in result.stderr
    assert server.requests == []


def test_a_ruleset_without_discovery_or_unreadable(tmp_path: Path, server: FakeOverpass) -> None:
    plain = tmp_path / "plain.yaml"
    text = WIG.read_text(encoding="utf-8")
    plain.write_text(text[: text.index("\n# Places `ols discover`")] + "\n", encoding="utf-8")
    result = runner.invoke(
        app, ["discover", "--ruleset", str(plain), "--area", "US-RI", "--out", "x.txt"]
    )
    assert result.exit_code == 2 and "has no discovery section" in result.stderr
    missing = runner.invoke(
        app, ["discover", "--ruleset", "nope.yaml", "--area", "US-RI", "--out", "x.txt"]
    )
    assert missing.exit_code == 2


def test_a_missing_or_old_database_asks_for_migrate(tmp_path: Path, server: FakeOverpass) -> None:
    missing = runner.invoke(app, args(tmp_path))
    assert missing.exit_code == 1 and "run `ols db migrate` first" in missing.stderr
    from openleadscore.store.sqlite import SqliteStore

    SqliteStore(tmp_path / "ols.sqlite").close()
    old = runner.invoke(app, args(tmp_path))
    assert old.exit_code == 1 and "pending migration" in old.stderr
    assert server.requests == []


def test_the_client_names_the_project() -> None:
    with discover_cli.make_client() as client:
        assert client.headers["User-Agent"] == USER_AGENT
        assert USER_AGENT.startswith("openleadscore/") and "github.com" in USER_AGENT
        assert client.timeout.read == 120.0 and client.timeout.connect == 10.0
