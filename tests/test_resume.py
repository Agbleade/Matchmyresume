import pytest

from jobmatcher.pdfmaker import make_pdf
from jobmatcher.resume import MAX_BYTES, ResumeError, read_resume, split_lines

FILLER = "Worked with a team on many projects using careful planning and good communication every day"


def resume_pdf(*lines):
    return make_pdf(list(lines) + [f"- {FILLER}"] * 5)


def test_lines_come_back_without_contact_details():
    pdf = resume_pdf(
        "Jordan Rivera",
        "jordan.rivera@example.com | (314) 555-0142 | github.com/jrivera",
        "1420 Maple St, Louisville, KY 40205",
        "EXPERIENCE",
        "- Built a React dashboard for the operations team",
    )
    lines = read_resume(pdf)
    text = " ".join(lines)
    assert "Built a React dashboard for the operations team" in lines
    for private in ("Jordan", "example.com", "555", "github", "Maple"):
        assert private not in text
    assert "EXPERIENCE" not in lines


def test_skill_lists_become_single_skills_plus_the_whole_list():
    lines = split_lines("Languages: Python, Java, SQL, JavaScript\nTools: Git, Docker, Linux")
    assert lines == ["Python", "Java", "SQL", "JavaScript", "Python, Java, SQL, JavaScript",
                     "Git", "Docker", "Linux", "Git, Docker, Linux"]


def test_lists_in_the_skills_section_are_split_and_r_is_kept():
    lines = split_lines("SKILLS\nSQL, Excel, Tableau, R, statistics")
    assert lines == ["SQL", "Excel", "Tableau", "R", "statistics", "SQL, Excel, Tableau, R, statistics"]


def test_a_sentence_with_commas_is_not_a_skill_list():
    line = "Cleaned and analyzed claims data in Excel and SQL, then built dashboards, and presented findings to managers"
    assert split_lines(line) == [line]


def test_job_and_school_lines_stay_whole():
    text = ("EXPERIENCE\nSales Associate, Corner Market, Louisville, KY, 2024 to present\n"
            "EDUCATION\nB.S. in Computer Science, Saint Louis University, expected May 2027")
    assert split_lines(text) == [
        "Sales Associate, Corner Market, Louisville, KY, 2024 to present",
        "B.S. in Computer Science, Saint Louis University, expected May 2027",
    ]


def test_wrapped_lines_are_joined():
    lines = split_lines("- Wrote REST APIs in Python with Flask\nand tested them with pytest\n- Wrote SQL queries")
    assert lines == ["Wrote REST APIs in Python with Flask and tested them with pytest", "Wrote SQL queries"]


def test_repeated_lines_are_kept_once():
    assert split_lines("- Customer service\n- customer service\n- Inventory counts") == ["Customer service", "Inventory counts"]


@pytest.mark.parametrize("data", [b"", b"hello, I am a Word file", b"PK\x03\x04 zip"])
def test_not_a_pdf(data):
    with pytest.raises(ResumeError) as error:
        read_resume(data)
    assert error.value.kind == "not_pdf"


def test_too_big():
    with pytest.raises(ResumeError) as error:
        read_resume(b"%PDF" + b"0" * MAX_BYTES)
    assert error.value.kind == "too_big"


def test_damaged_pdf():
    with pytest.raises(ResumeError) as error:
        read_resume(b"%PDF-1.4\n this is not really a pdf")
    assert error.value.kind == "unreadable"


def test_scanned_resume_has_no_text():
    with pytest.raises(ResumeError) as error:
        read_resume(make_pdf([]))  # a page with no text, like a scan
    assert error.value.kind == "no_text"
    assert "scanned" in str(error.value)


def test_very_short_resume_counts_as_no_text():
    with pytest.raises(ResumeError) as error:
        read_resume(make_pdf(["Jordan Rivera", "Python and SQL"]))
    assert error.value.kind == "no_text"
