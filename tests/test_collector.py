from jobmatcher.collector import Company, collect, load_companies
from tests.mocks import MockJobSource
from jobmatcher.postings import RawPosting
from jobmatcher.sources.http import SourceError


def posting(company, n):
    return RawPosting(
        source=company.source,
        source_id=f"{company.token}-{n}",
        title="Junior Data Analyst",
        company=company.name,
        url=f"https://example.com/{company.token}/{n}",
        description_html="<ul><li>Experience with SQL</li></ul>",
    )


def write_csv(tmp_path, text):
    path = tmp_path / "companies.csv"
    path.write_text(text, encoding="utf-8")
    return path


def test_companies_are_loaded(tmp_path):
    path = write_csv(tmp_path, "source,token,name,industry\ngreenhouse,acme,Acme Corp,tech\nlever,ro,Ro,healthcare\n")
    assert load_companies(path) == [
        Company("greenhouse", "acme", "Acme Corp", "tech"),
        Company("lever", "ro", "Ro", "healthcare"),
    ]


def test_bad_and_repeated_rows_are_skipped(tmp_path, caplog):
    path = write_csv(
        tmp_path,
        "source,token,name,industry\n"
        "workday,acme,Acme,tech\n"  # unknown source
        "greenhouse,,Nameless,tech\n"  # no token
        "Greenhouse, beta ,,\n"  # messy but usable: name falls back to the token
        "greenhouse,beta,Beta again,\n",  # listed twice
    )
    assert load_companies(path) == [Company("greenhouse", "beta", "beta", "")]
    assert "line 2" in caplog.text and "line 3" in caplog.text and "listed twice" in caplog.text


def test_postings_from_every_company_are_gathered():
    companies = [Company("greenhouse", "a", "A"), Company("lever", "b", "B")]
    sources = [
        MockJobSource("greenhouse", lambda c: [posting(c, 1), posting(c, 2)]),
        MockJobSource("lever", lambda c: [posting(c, 1)]),
    ]
    report = collect(companies, sources)
    assert [p.source_id for p in report.postings] == ["a-1", "a-2", "b-1"]
    assert report.counts == {"greenhouse/a": 2, "lever/b": 1}
    assert report.failed == {}


def test_a_failing_company_is_recorded_and_the_rest_still_collected():
    companies = [Company("greenhouse", "down", "Down"), Company("greenhouse", "broken", "Broken"), Company("greenhouse", "ok", "OK")]

    def adapter(company):
        if company.token == "down":
            raise SourceError("HTTP 503 after 4 attempts", 503)
        if company.token == "broken":
            raise KeyError("title")  # a bug or surprise in the data, not just the network
        return [posting(company, 1)]

    report = collect(companies, [MockJobSource("greenhouse", adapter)])
    assert [p.source_id for p in report.postings] == ["ok-1"]
    assert set(report.failed) == {"greenhouse/down", "greenhouse/broken"}
    assert "503" in report.failed["greenhouse/down"]
    assert report.summary().startswith("3 companies, 1 postings, 2 failed")


def test_zero_postings_is_not_a_failure():
    report = collect([Company("lever", "quiet", "Quiet")], [MockJobSource("lever", lambda c: [])])
    assert report.counts == {"lever/quiet": 0}
    assert report.failed == {}


def test_lever_source_gets_the_display_name(monkeypatch):
    from jobmatcher.sources import lever

    seen = {}
    monkeypatch.setattr(lever, "fetch_company", lambda token, company_name, session, sleep: seen.update(name=company_name) or [])
    collect([Company("lever", "ro", "Ro Health")])
    assert seen == {"name": "Ro Health"}
