import pytest

from jobmatcher.level import MAX_ENTRY_YEARS, classify_education, classify_level, min_years_required


@pytest.mark.parametrize(
    "text, years",
    [
        ("4+ years of either administrative or executive assistant experience", 4),
        ("At least three years of previous administrative experience", 3),
        ("You have 1+ years of experience in a data analyst role", 1),
        ("2-4 years of professional experience", 2),
        ("Minimum of 5 yrs experience in sales", 5),
        ("Experience: 3+ years building web apps", 3),
        ("0-2 years of experience preferred", 0),
    ],
)
def test_years_of_experience(text, years):
    assert min_years_required([text]) == years


@pytest.mark.parametrize(
    "text",
    [
        "Must be 18 years or older",
        "Applicants must be at least 21 years of age; experience helps",
        "Graduated within the past 2 years with relevant experience",
        "We have been in business for 10 years",
        "Experience with SQL",
    ],
)
def test_years_that_are_not_experience(text):
    assert min_years_required([text]) is None


def test_smallest_number_wins():
    lines = ["2+ years of experience required", "5+ years of experience preferred"]
    assert min_years_required(lines) == 2


@pytest.mark.parametrize(
    "title",
    ["Senior Software Engineer", "Staff Data Scientist", "Engineering Manager, Platform",
     "Director of Sales", "Associate Counsel, Employment", "Principal Product Manager",
     "Tech Lead", "Senior Associate", "Software Engineer III", "Data Scientist IV"],
)
def test_senior_titles_are_excluded(title):
    assert classify_level(title, [], "")[0] == "excluded"


@pytest.mark.parametrize(
    "title",
    ["Software Engineer, New Grad (2027)", "Associate Product Manager", "Junior Data Analyst",
     "Analyst, Early Career (Full Stack)", "Software Dev Engineer I - Security Platform",
     "Implementation Specialist I", "Forklift Operations Associate, Cherry Hill",
     "Assistant Store Manager", "Brex Rotational Program", "Software Engineering Intern"],
)
def test_entry_titles(title):
    assert classify_level(title, [], "")[0] == "entry"


def test_three_plus_years_excludes_an_otherwise_plain_title():
    assert MAX_ENTRY_YEARS == 3
    level, years, _ = classify_level("Data Analyst", ["3+ years of experience with SQL"], "")
    assert (level, years) == ("excluded", 3)


def test_one_or_two_years_counts_as_entry():
    assert classify_level("Data Analyst", ["1-2 years of experience with SQL"], "")[:2] == ("entry", 1)


def test_entry_wording_in_the_text():
    assert classify_level("Software Engineer", [], "This is an entry-level role for recent graduates.")[0] == "entry"


def test_no_signal_means_not_stated():
    assert classify_level("Software Engineer", ["Experience with Python"], "Join our team.")[0] == "not_stated"
    assert classify_level("Software Engineer II - Flows", [], "")[0] == "not_stated"


def test_internships_are_flagged():
    assert classify_level("Summer Intern, Finance", [], "")[2] is True
    assert classify_level("Internal Tools Engineer", [], "")[2] is False


@pytest.mark.parametrize(
    "lines, verdict",
    [
        (["Bachelor's degree in Computer Science"], "required"),
        (["BS/MS in Computer Science or related field"], "required"),
        (["Bachelor's degree preferred"], "preferred"),
        (["BS in a related field or equivalent practical experience"], "preferred"),
        (["Master's degree is a plus"], "preferred"),
        (["Valid driver's license required"], "required"),
        (["Proficiency in MS Excel and PowerPoint"], None),
        (["AWS certification is nice to have"], None),
        (["Experience with Python"], None),
        (["Bachelor's degree preferred", "Active RN license required"], "required"),
    ],
)
def test_education(lines, verdict):
    assert classify_education(lines) == verdict
