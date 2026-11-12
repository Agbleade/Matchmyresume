"""Shared HTTP helper for all source adapters: GET JSON with retries and backoff.

Failure rules from the design:
- 500/502/503/504 or no reply (timeout, connection error): wait, then retry.
  Wait longer each time (exponential backoff) so we don't hammer a struggling server.
- Any other error status (403, 404, ...): retrying won't help, so fail at once.
"""

import time

import requests

RETRY_STATUSES = {500, 502, 503, 504}
BACKOFF_SECONDS = (5, 10, 20)  # wait before retry 1, 2 and 3


class SourceError(Exception):
    """A source could not be read. The adapter logs it and moves on to the next company."""

    def __init__(self, message, status=None):
        super().__init__(message)
        self.status = status  # HTTP status code, or None if there was no reply


def get_json(url, params=None, headers=None, session=None, sleep=time.sleep):
    """GET a URL and return its JSON, retrying temporary failures.

    `session` and `sleep` can be swapped out in tests, so tests never touch
    the internet or actually wait.
    """
    session = session or requests.Session()
    attempts = len(BACKOFF_SECONDS) + 1

    for attempt in range(attempts):
        try:
            response = session.get(url, params=params, headers=headers, timeout=30)
        except (requests.ConnectionError, requests.Timeout) as error:
            problem, status = f"no reply ({type(error).__name__})", None
        else:
            if response.status_code == 200:
                return response.json()
            problem, status = f"HTTP {response.status_code}", response.status_code
            if status not in RETRY_STATUSES:
                raise SourceError(f"{url}: {problem}", status)

        if attempt < attempts - 1:
            sleep(BACKOFF_SECONDS[attempt])

    raise SourceError(f"{url}: {problem} after {attempts} attempts", status)
