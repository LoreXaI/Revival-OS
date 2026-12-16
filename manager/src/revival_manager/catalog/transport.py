"""Fixed GitHub release locations. No arbitrary URLs, headers or credentials."""

import time
from pathlib import Path
from urllib.parse import urljoin

import httpx
from tuf.api.exceptions import DownloadError, DownloadHTTPError
from tuf.ngclient.fetcher import FetcherInterface

DOWNLOADS = "https://github.com/LoreXaI/Revival-OS/releases/download/"
METADATA = DOWNLOADS + "manager-catalog-v1/"
_HOSTS = {"api.github.com", "codeload.github.com", "github.com", "release-assets.githubusercontent.com", "objects.githubusercontent.com"}


def github(url: str):
    # A cached GitHub redirect may still point at the previous timestamp asset.
    if url == METADATA + "timestamp.json":
        url += f"?check={time.time_ns()}"
    with httpx.Client(timeout=30, trust_env=False) as client:
        for _ in range(4):
            parsed = httpx.URL(url)
            if (parsed.scheme != "https" or parsed.host not in _HOSTS or parsed.port is not None
                    or parsed.userinfo):
                raise DownloadError("unsafe-redirect")
            with client.stream("GET", parsed, headers={"Accept-Encoding": "identity"}) as response:
                if response.has_redirect_location:
                    url = urljoin(url, response.headers["Location"])
                    continue
                status = response.status_code
                if status in (403, 429):
                    # Updater generally treats 403 on a root as "no newer root".
                    raise DownloadError("rate-limit-or-denied")
                if status != 200:
                    raise DownloadHTTPError("github", status)
                yield from response.iter_raw()
                return
        raise DownloadError("redirect-limit")


class Repository(FetcherInterface):
    def __init__(self, fixture: Path | None, offline_metadata: Path | None):
        self.fixture = fixture
        self.offline = offline_metadata

    def _fetch(self, url: str):
        if not url.startswith(DOWNLOADS):
            raise DownloadError("unexpected-source")
        if self.offline:
            # TUF always requests the next root and timestamp. Everything
            # else must be verified from its own cache in offline mode.
            if url != METADATA + "timestamp.json":
                raise DownloadHTTPError("offline", 404)
            path = self.offline / "timestamp.json"
        elif self.fixture:
            path = self.fixture / url.rsplit("/", 1)[-1]
        else:
            yield from github(url)
            return
        if not path.is_file():
            raise DownloadHTTPError("unavailable", 404)
        with path.open("rb") as stream:
            while chunk := stream.read(1024 * 1024):
                yield chunk
