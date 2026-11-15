"""Write the fictional sample resumes in data/samples/ (for demos, tuning and tests).

Three different backgrounds, so matching is checked beyond tech. Contact details
are fake (555 numbers, example.com) and exist to prove they get removed.

Usage: python scripts/make_samples.py
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from jobmatcher.pdfmaker import make_pdf  # noqa: E402

SAMPLES = {
    "cs_new_grad.pdf": [
        "Jordan Rivera",
        "jordan.rivera@example.com | (314) 555-0142 | github.com/jrivera-example",
        "EDUCATION",
        "B.S. in Computer Science, Saint Louis University, expected May 2027",
        "Relevant coursework: Data Structures, Algorithms, Databases, Software Engineering",
        "EXPERIENCE",
        "Software Engineering Intern, Midwest Logistics Co., Summer 2026",
        "- Built a React dashboard that shows delivery times for the operations team",
        "- Wrote REST APIs in Python with Flask and tested them with pytest",
        "- Wrote SQL queries in PostgreSQL to speed up weekly reports",
        "PROJECTS",
        "- Campus Events app: a full-stack web app with JavaScript, Node.js and MongoDB",
        "- Built a machine learning model in Python with scikit-learn to predict bike rentals",
        "SKILLS",
        "Languages: Python, Java, JavaScript, SQL, HTML, CSS",
        "Tools: Git, Docker, Linux, AWS, React",
        "Strong teamwork and written communication from leading a four-person class project",
    ],
    "retail_associate.pdf": [
        "Taylor Brooks",
        "taylor.brooks@example.com | (502) 555-0187 | 1420 Maple St, Louisville, KY 40205",
        "SUMMARY",
        "Dependable retail and warehouse worker with two years of customer-facing experience",
        "EXPERIENCE",
        "Sales Associate, Corner Market, Louisville, KY, 2024 to present",
        "- Ran the cash register and handled cash and card payments accurately",
        "- Helped customers find products and answered questions about prices and stock",
        "- Restocked shelves, rotated stock and counted inventory every week",
        "- Opened and closed the store and trained two new cashiers",
        "Warehouse Helper, River City Distribution, Summer 2023",
        "- Picked and packed customer orders and loaded delivery trucks",
        "- Operated a pallet jack and kept the loading dock clean and safe",
        "EDUCATION",
        "High school diploma, Central High School, 2023",
        "SKILLS",
        "Customer service, cash handling, inventory, teamwork, reliable attendance",
        "Valid driver's license and able to lift 50 pounds",
    ],
    "data_analyst.pdf": [
        "Sam Okafor",
        "sam.okafor@example.com | (617) 555-0119 | linkedin.com/in/sam-okafor-example",
        "EDUCATION",
        "B.A. in Economics with a minor in Statistics, University of Massachusetts, May 2026",
        "EXPERIENCE",
        "Data Analyst Intern, Bay State Health Plan, Summer 2025",
        "- Cleaned and analyzed claims data in Excel and SQL to find cost trends",
        "- Built Tableau dashboards for the finance team and presented findings to managers",
        "- Automated a monthly report with Python and pandas, saving four hours each month",
        "Research Assistant, Economics Department, 2024 to 2026",
        "- Ran regression analysis in R and wrote summaries of the results",
        "SKILLS",
        "SQL, Excel, Tableau, Python, pandas, R, statistics, data visualization",
        "Clear written and spoken communication; comfortable presenting to non-technical audiences",
    ],
}


def main():
    out = ROOT / "data" / "samples"
    out.mkdir(parents=True, exist_ok=True)
    for name, lines in SAMPLES.items():
        (out / name).write_bytes(make_pdf(lines))
        print(f"wrote {out / name}")


if __name__ == "__main__":
    main()
