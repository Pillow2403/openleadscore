"""robots.txt rules of one host (RFC 9309)."""

from dataclasses import dataclass
from urllib.robotparser import RobotFileParser


@dataclass(frozen=True, slots=True)
class Robots:
    """What robots.txt allows.

    `problem` None: the file was read, or answered 4xx (no robots.txt: everything is allowed).
    "robots_unreachable": 5xx or a network error. RFC 9309 says to treat that as "disallow all";
    it is kept apart from an explicit disallow. `responded` is False when there was no HTTP answer
    at all (a network error), so the next home page variant may be tried.
    """

    parser: RobotFileParser | None = None
    problem: str | None = None
    detail: str | None = None
    responded: bool = True

    def problem_for(self, url: str, agent: str) -> str | None:
        """None when `agent` may fetch `url`; otherwise a problem code."""
        if self.problem:
            return self.problem
        if self.parser and not self.parser.can_fetch(agent, url):
            return "robots_disallow"
        return None


def parse_robots(text: str, robots_url: str) -> Robots:
    parser = RobotFileParser()
    parser.parse(text.splitlines())
    return Robots(parser, detail=robots_url)
