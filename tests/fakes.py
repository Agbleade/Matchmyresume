"""Stand-ins for the internet, so tests are fast and never depend on a real API."""

import requests


class FakeResponse:
    def __init__(self, status_code, data=None):
        self.status_code = status_code
        self._data = data

    def json(self):
        return self._data


class FakeSession:
    """Returns the queued answers in order; an exception in the queue is raised instead."""

    def __init__(self, *answers):
        self.answers = list(answers)
        self.calls = []

    def get(self, url, params=None, headers=None, timeout=None):
        self.calls.append((url, params))
        answer = self.answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer


def timeout():
    return requests.Timeout("timed out")
