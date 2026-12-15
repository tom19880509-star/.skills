"""Project adapter for three public NZ data CLIs. Read-only, no tokens or retries."""
import json
import urllib.error
import urllib.request


class FetchError(Exception):
    pass


class Blocked(FetchError):
    pass


def fetch_bytes(url, *, timeout=20, accept="*/*", headers=None, expect_json=False):
    req = urllib.request.Request(url, headers={"User-Agent": "NZPublicDataReview/1.0",
                                               "Accept": accept, **(headers or {})})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            body = r.read(32 * 1024 * 1024 + 1)
            kind = r.headers.get_content_type()
            final = r.geturl()
    except urllib.error.HTTPError as exc:
        error = Blocked if exc.code in (401, 403, 429) else FetchError
        raise error(f"HTTP {exc.code} at {url}") from exc
    except (OSError, ValueError) as exc:
        raise FetchError(str(exc)) from exc
    if len(body) > 32 * 1024 * 1024:
        raise FetchError("Response exceeds 32 MiB. Use an official bulk download.")
    if not body or (kind == "text/html" and
                    (expect_json or b"incident_id=" in body[:4096] or b"Checking your browser" in body[:4096])):
        raise Blocked(f"No usable public data at {url}")
    return body, kind, final


def fetch_text(url, **kwargs):
    return fetch_bytes(url, **kwargs)[0].decode("utf-8-sig", "replace")


def fetch_json(url, **kwargs):
    try:
        return json.loads(fetch_text(url, expect_json=True, **kwargs))
    except ValueError as exc:
        raise FetchError(f"Invalid JSON from {url}") from exc
