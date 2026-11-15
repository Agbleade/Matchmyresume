import pytest

from jobmatcher.text import extract_requirement_lines, html_to_text, is_requirement_heading

# Every heading below was seen above a bullet list in real postings.


@pytest.mark.parametrize(
    "heading",
    ["Minimum Requirements", "Preferred Qualifications", "You have:", "What we look for:",
     "Who you are:", "We prefer:", "Bonus points", "You should apply if:", "About you",
     "What you bring", "What we’re looking for:", "Required skills and experience:",
     "An ideal candidate also has:", "Experience:", "Your expertise:", "Nice to have",
     "What will help you stand out (nonessential skills/nice to have)",
     "What you'll need to thrive (requirements)", "Desirable skills, knowledge, and experience"],
)
def test_requirement_headings(heading):
    assert is_requirement_heading(heading)


@pytest.mark.parametrize(
    "heading",
    ["Responsibilities", "What you’ll do:", "You will:", "In this role, you will:",
     "The impact you will have:", "Benefits and growth:", "A day in the life (responsibilities)",
     "What we offer", "Time off", "In-office requirement statement:", "Application limits:",
     "Examples of accommodations include but are not limited to:", "The Okta experience",
     "Compensation may be adjusted depending on work location.", "Relocation statement:", ""],
)
def test_headings_that_are_not_requirements(heading):
    assert not is_requirement_heading(heading)


POSTING = """
<p>About Acme. We build tools.</p>
<p><strong>What you'll do</strong></p>
<ul><li>Build dashboards for the sales team</li></ul>
<p><strong>Minimum Requirements</strong></p>
<ul><li>Experience with SQL and Python</li><li>SQL</li><li>Bachelor's degree in a related field</li></ul>
<h3>Bonus points</h3>
<ul><li>Familiarity with Tableau dashboards</li><li>Experience with SQL and Python</li></ul>
<p><strong>Benefits</strong></p>
<ul><li>Free lunch every single day</li></ul>
"""


def test_bullets_under_requirement_headings_only():
    lines, method = extract_requirement_lines(POSTING)
    assert method == "heading"
    # "SQL" is under 3 words; the repeated SQL/Python line is kept once.
    assert lines == [
        "Experience with SQL and Python",
        "Bachelor's degree in a related field",
        "Familiarity with Tableau dashboards",
    ]


def test_falls_back_to_bullets_without_a_clear_heading():
    html = """<p>Join us!</p><ul><li>Two years of retail experience</li></ul>
              <p><strong>Perks</strong></p><ul><li>Discounts on all products</li></ul>"""
    assert extract_requirement_lines(html) == (["Two years of retail experience"], "bullets")


def test_falls_back_to_sentences_without_usable_bullets():
    html = "<p>We need a driver. You must hold a valid license. Apply today!</p>"
    # "Apply today!" is under 3 words, so it's dropped.
    assert extract_requirement_lines(html) == (
        ["We need a driver.", "You must hold a valid license."], "sentences"
    )


def test_long_paragraph_before_a_list_is_not_a_heading():
    html = "<p>" + "We are a fast growing company with requirements. " * 5 + "</p><ul><li>Experience with SQL daily</li></ul>"
    assert extract_requirement_lines(html) == (["Experience with SQL daily"], "bullets")


def test_nested_lists_are_read_once():
    html = "<p><strong>Requirements</strong></p><ul><li>Programming in one of:<ul><li>Python or Java code</li></ul></li></ul>"
    lines, method = extract_requirement_lines(html)
    assert method == "heading"
    assert lines == ["Programming in one of: Python or Java code", "Python or Java code"]


def test_empty_description():
    assert extract_requirement_lines("") == ([], "none")


def test_html_to_text():
    assert html_to_text("<p>Hello <b>world</b></p>\n<p>again</p>") == "Hello world again"
