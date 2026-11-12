import pytest

from jobmatcher.sources.http import SourceError, get_json
from tests.fakes import FakeResponse, FakeSession, timeout


def test_success_returns_json_without_waiting():
    waits = []
    session = FakeSession(FakeResponse(200, {"jobs": []}))
    assert get_json("https://x", session=session, sleep=waits.append) == {"jobs": []}
    assert waits == []


def test_server_error_is_retried_with_growing_waits():
    waits = []
    session = FakeSession(FakeResponse(503), timeout(), FakeResponse(200, {"ok": True}))
    assert get_json("https://x", session=session, sleep=waits.append) == {"ok": True}
    assert waits == [5, 10]


def test_gives_up_after_three_retries():
    waits = []
    session = FakeSession(*[FakeResponse(503)] * 4)
    with pytest.raises(SourceError) as error:
        get_json("https://x", session=session, sleep=waits.append)
    assert error.value.status == 503
    assert waits == [5, 10, 20]
    assert len(session.calls) == 4


@pytest.mark.parametrize("status", [403, 404])
def test_errors_that_retrying_cannot_fix_fail_at_once(status):
    waits = []
    session = FakeSession(FakeResponse(status))
    with pytest.raises(SourceError) as error:
        get_json("https://x", session=session, sleep=waits.append)
    assert error.value.status == status
    assert waits == []
