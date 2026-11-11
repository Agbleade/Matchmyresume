"""Step 0: check our riskiest assumption before building anything.

Fetches ONE page of entry-level jobs from The Muse and reports what really
comes back, so we can compare it with what the design expects.
"""

import requests

URL = "https://www.themuse.com/api/public/jobs"
params = {"page": 0, "level": "Entry Level"}

response = requests.get(URL, params=params, timeout=30)

# 1. The status code: did The Muse accept our request?
print("Status code:", response.status_code)
print("Rate limit remaining:", response.headers.get("X-RateLimit-Remaining"))
if response.status_code != 200:
    print(response.text[:500])
    raise SystemExit(1)

# 2. The page information: how many pages exist in total?
data = response.json()
print("Top-level fields:", list(data.keys()))
print("Page:", data.get("page"), "of", data.get("page_count"))
print("Total jobs:", data.get("total"))

jobs = data.get("results", [])
print("Jobs on this page:", len(jobs))

# 3. One job in detail: do the field names match the design?
if jobs:
    job = jobs[0]
    print("\nFields on one job:", list(job.keys()))
    print("Title:", job.get("name"))
    print("Company:", job.get("company", {}).get("name"))
    print("Locations:", [loc.get("name") for loc in job.get("locations", [])])
    print("Levels:", [lvl.get("name") for lvl in job.get("levels", [])])
    print("Link:", job.get("refs", {}).get("landing_page"))
    print("Description starts with:", (job.get("contents") or "")[:300])

# 4. Across the page: how many jobs are in the US, and how many have bullets?
us_like = [
    j for j in jobs
    if any(
        ", " in loc.get("name", "") or "Remote" in loc.get("name", "")
        for loc in j.get("locations", [])
    )
]
with_bullets = [j for j in jobs if "<li>" in (j.get("contents") or "")]
print("\nJobs with a 'City, ST' or remote location:", len(us_like), "of", len(jobs))
print("Jobs whose description has bullet points:", len(with_bullets), "of", len(jobs))
