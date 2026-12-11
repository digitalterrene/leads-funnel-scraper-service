import time
from urllib.parse import urlparse
from urllib.robotparser import RobotFileParser

import httpx

_ROBOTS_TTL_SEC = 1800  # 30 minutes


class RobotsChecker:
    """Async cached robots.txt checker that honors Disallow directives."""

    def __init__(self, user_agent: str) -> None:
        self._user_agent = user_agent
        self._cache: dict[str, tuple[float, RobotFileParser]] = {}

    async def is_allowed(self, url: str) -> bool:
        parsed = urlparse(url)
        origin = f"{parsed.scheme}://{parsed.netloc}"
        now = time.monotonic()

        cached = self._cache.get(origin)
        if cached and now - cached[0] < _ROBOTS_TTL_SEC:
            return cached[1].can_fetch(self._user_agent, url)

        parser = RobotFileParser()
        robots_url = f"{origin}/robots.txt"
        try:
            async with httpx.AsyncClient(
                timeout=5.0,
                follow_redirects=True,
                headers={"User-Agent": self._user_agent},
            ) as client:
                resp = await client.get(robots_url)
                if resp.status_code == 200 and resp.text:
                    parser.parse(resp.text.splitlines())
                else:
                    # Standard RFC 9309: missing/404 robots.txt means allow
                    parser.parse([])
        except Exception:
            parser.parse([])

        self._cache[origin] = (now, parser)
        return parser.can_fetch(self._user_agent, url)
