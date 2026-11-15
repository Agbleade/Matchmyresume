import pytest

from jobmatcher.location import classify, read_location

# Every string below was seen in real postings.


@pytest.mark.parametrize(
    "text, states",
    [
        ("New York, NY", {"NY"}),
        ("New York, New York, United States", {"NY"}),
        ("San Mateo, CA, United States", {"CA"}),
        ("Cary,North Carolina,United States", {"NC"}),
        ("Hanover MD", {"MD"}),
        ("Denver, CO - Hybrid; New York, NY - Hybrid; San Francisco, CA - Hybrid", {"CO", "NY", "CA"}),
        ("New York, NY (Hybrid)", {"NY"}),
        ("San Francisco, CA • New York, NY • United States", {"CA", "NY"}),
        ("Betterment HQ - New York City", {"NY"}),
        ("San Francisco Bay Area", {"CA"}),
        ("Mountain View, California (HQ)", {"CA"}),
        ("Washington, D.C.", {"DC"}),
        ("Seattle, Washington", {"WA"}),
        ("Remote - USA", set()),
        ("United States - Remote", set()),
        ("US-Remote", set()),
    ],
)
def test_us_locations(text, states):
    us, found, _ = read_location(text)
    assert us == "us"
    assert found == states


@pytest.mark.parametrize(
    "text",
    ["Bengaluru, India", "Singapore", "London", "Toronto, Ontario, Canada", "Remote Canada",
     "Canada - Remote (ON, AB, BC, or NS Only)", "Mexico City", "Dublin", "Gurugram",
     "São Paulo, São Paulo, Brazil", "Remote - United Kingdom", "Swansea, Wales", "Luxembourg",
     "Reykjavík", "Brussels", "Kuala Lumpur"],
)
def test_locations_outside_the_us(text):
    assert read_location(text)[0] == "non_us"


@pytest.mark.parametrize("text", ["Toronto, ON, CA", "Toronto, CA"])
def test_ca_next_to_a_canadian_place_means_canada(text):
    assert read_location(text)[0] == "non_us"


@pytest.mark.parametrize(
    "text, states",
    [("Vancouver, WA", {"WA"}), ("Bellevue, Washington; San Francisco, California; Toronto, Ontario, Canada", {"WA", "CA"})],
)
def test_california_and_vancouver_wa_still_count(text, states):
    us, found, _ = read_location(text)
    assert (us, found) == ("us", states)


@pytest.mark.parametrize(
    "text", ["Hybrid", "Remote", "Distributed", "In-Office", "N/A", "BLANK,BLANK,Multiple Locations"]
)
def test_locations_we_cannot_place(text):
    assert read_location(text)[0] == "unknown"


def test_lower_case_us_is_just_a_word():
    assert read_location("Join us in Paris")[0] == "non_us"


def test_remote_detected_in_text():
    assert read_location("Remote - US")[2] is True
    assert read_location("New York, NY (Hybrid)")[2] is False


def test_job_is_us_if_any_location_is():
    info = classify(["Remote, Canada", "Remote, United States"])
    assert info.us == "us"
    assert info.remote is True


def test_job_with_only_foreign_locations_is_non_us():
    assert classify(["London, UK", "Dublin, Ireland"]).us == "non_us"


def test_job_with_unplaceable_location_is_unknown():
    assert classify(["Hybrid"]).us == "unknown"
    assert classify([]).us == "unknown"


def test_source_remote_flag_wins_over_text():
    assert classify(["Remote - US"], remote_flag=False).remote is False
    assert classify(["Denver, CO"], remote_flag=True).remote is True
