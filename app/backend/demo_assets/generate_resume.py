"""
One-off script to generate demo_assets/resume.pdf -- a realistic resume for
the Ananya Rao persona, consistent with seed_data.py's company/role/timeline
facts. Deliberately written in standard accomplishment/metric resume voice
rather than "chose X over Y" decision-narrative voice, so ingesting it adds
authentic texture without re-extracting near-duplicates of d1/d2/d4/d6/d7.
Not part of the app's runtime -- run manually, fpdf2 is not in requirements.txt.
"""

from fpdf import FPDF

PDF_PATH = "demo_assets/resume.pdf"

pdf = FPDF()
pdf.add_page()
pdf.set_margins(18, 16, 18)

pdf.set_font("Helvetica", "B", 17)
pdf.cell(0, 8, "Ananya Rao", new_x="LMARGIN", new_y="NEXT")

pdf.set_font("Helvetica", "", 11)
pdf.set_text_color(80, 80, 80)
pdf.cell(0, 6, "Senior Backend Engineer -- AI Products", new_x="LMARGIN", new_y="NEXT")
pdf.set_font("Helvetica", "", 9)
pdf.cell(
    0, 6,
    "Bengaluru, India | ananya.rao@finstra.dev | github.com/ananya-rao | linkedin.com/in/ananya-rao",
    new_x="LMARGIN", new_y="NEXT",
)
pdf.ln(3)
pdf.set_text_color(0, 0, 0)


def section(title):
    pdf.ln(2)
    pdf.set_font("Helvetica", "B", 12)
    pdf.set_text_color(20, 60, 110)
    pdf.cell(0, 7, title.upper(), new_x="LMARGIN", new_y="NEXT")
    pdf.set_draw_color(20, 60, 110)
    pdf.line(pdf.l_margin, pdf.get_y(), pdf.w - pdf.r_margin, pdf.get_y())
    pdf.ln(2)
    pdf.set_text_color(0, 0, 0)


def role(title, dates):
    pdf.set_font("Helvetica", "B", 10.5)
    pdf.cell(140, 6, title)
    pdf.set_font("Helvetica", "", 10)
    pdf.cell(0, 6, dates, align="R", new_x="LMARGIN", new_y="NEXT")


def bullets(items):
    pdf.set_font("Helvetica", "", 10)
    for item in items:
        pdf.cell(6, 5.5, chr(149))
        pdf.multi_cell(0, 5.5, item, new_x="LMARGIN", new_y="NEXT")
    pdf.ln(1)


section("Summary")
pdf.set_font("Helvetica", "", 10)
pdf.multi_cell(
    0, 5.5,
    "Engineer with 6+ years building production systems end-to-end at a Bengaluru-based "
    "fintech-to-AI platform, from early-stage payments infrastructure through ML "
    "recommendation systems to founding-stage AI agent products. Comfortable owning "
    "ambiguous, high-scope problems from day one.",
)

section("Experience")
pdf.set_font("Helvetica", "B", 11)
pdf.cell(0, 6, "Finstra Technologies -- Bengaluru, India", new_x="LMARGIN", new_y="NEXT")
pdf.ln(1)

role("Founding Engineer, AI Products", "2025 -- Present")
bullets([
    "One of the first four engineers on a new internal AI agent product line serving enterprise customers.",
    "Own the core orchestration architecture end-to-end, from initial design through first customer deployments.",
    "First engineer on the team with direct, ongoing customer contact.",
])

role("Tech Lead, ML Infrastructure", "2023 -- 2025")
bullets([
    "Primary technical owner for the company's ML serving and feature-store infrastructure, supporting 40+ production models.",
    "Go-to escalation point for cross-team ML infra incidents; cut P1 incident resolution time by roughly half over two years.",
    "Mentored 3 engineers who moved into ML-focused roles.",
])

role("Senior ML Engineer, Recommendations", "2021 -- 2023")
bullets([
    "Built and shipped the company's first customer-facing ML-powered recommendation feature to production.",
    "Grew the recommendations team's model coverage from a single heuristic-based system to 6 production ML models.",
    "Became the most senior engineer on a newly formed team within a year of joining it.",
])

role("Backend Engineer, Payments Infrastructure", "2019 -- 2021")
bullets([
    "Employee #12; joined at seed stage and helped scale engineering as the company grew past 120 employees.",
    "Designed and owned payments infrastructure end-to-end, from ledger design through reconciliation and settlement.",
    "Led the India-market backend rollout as the company's primary market focus.",
])

section("Education")
pdf.set_font("Helvetica", "B", 10.5)
pdf.cell(140, 6, "B.Tech, Computer Science -- R.V. College of Engineering, Bengaluru")
pdf.set_font("Helvetica", "", 10)
pdf.cell(0, 6, "2015 -- 2019", align="R", new_x="LMARGIN", new_y="NEXT")

section("Skills")
pdf.set_font("Helvetica", "", 10)
pdf.multi_cell(
    0, 5.5,
    "Python, Go, distributed systems, ML infrastructure & serving, recommendation systems, "
    "payments & ledger systems, technical mentorship",
)

pdf.output(PDF_PATH)
print(f"Wrote {PDF_PATH}")
