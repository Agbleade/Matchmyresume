import pytest

from jobmatcher.postings import InvalidPosting, RawPosting


def make(**overrides):
    """A valid posting, with any field replaced for the test at hand."""
    fields = dict(
        source="greenhouse",
        source_id="7241193",
        title="Junior Data Analyst",
        company="Acme",
        url="https://boards.greenhouse.io/acme/jobs/7241193",
        description_html="<ul><li>Experience with SQL</li></ul>",
    )
    fields.update(overrides)
    return RawPosting(**fields)


def test_valid_posting_gets_defaults():
    posting = make()
    assert posting.locations == []
    assert posting.remote is None
    assert posting.requirement_lines == []
    assert posting.posted_at is None
    assert posting.key == ("greenhouse", "7241193")


@pytest.mark.parametrize(
    "missing", ["source_id", "title", "company", "url", "description_html"]
)
def test_missing_required_field_is_rejected(missing):
    with pytest.raises(InvalidPosting, match=missing):
        make(**{missing: ""})


def test_whitespace_only_counts_as_missing():
    with pytest.raises(InvalidPosting, match="title"):
        make(title="   ")


def test_none_counts_as_missing():
    with pytest.raises(InvalidPosting, match="description_html"):
        make(description_html=None)


def test_missing_source_is_rejected():
    with pytest.raises(InvalidPosting, match="no source"):
        make(source="  ")


def test_a_new_source_name_is_accepted():  # Open/Closed: no fixed list of sources
    assert make(source="ashby").source == "ashby"


def test_round_trip_through_a_dict():
    from datetime import datetime, timezone

    posting = make(locations=["Chicago, IL"], remote=True, requirement_lines=["SQL"],
                   posted_at=datetime(2026, 11, 10, 9, 30, tzinfo=timezone.utc))
    data = posting.to_dict()
    assert data["posted_at"] == "2026-11-10T09:30:00+00:00"
    assert RawPosting.from_dict(data) == posting


def test_text_is_trimmed_and_empty_list_entries_dropped():
    posting = make(
        title="  Junior Data Analyst ",
        locations=["Chicago, IL", "", "  "],
        requirement_lines=[" Experience with SQL ", ""],
    )
    assert posting.title == "Junior Data Analyst"
    assert posting.locations == ["Chicago, IL"]
    assert posting.requirement_lines == ["Experience with SQL"]
