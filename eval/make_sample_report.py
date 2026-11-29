"""Generate the fictional sample annual report used by the tests, the evaluation set and the demo.

Northwind Labs Ltd does not exist. Every figure is invented, but the numbers are internally
consistent (segments add up to totals, the income statement adds up), so the agent's arithmetic
checks have something real to verify.

    python eval/make_sample_report.py            # writes eval/northwind_annual_report_fy2025.pdf
"""
from __future__ import annotations

import sys
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

OUT = Path(__file__).with_name("northwind_annual_report_fy2025.pdf")

ss = getSampleStyleSheet()
H1 = ParagraphStyle("h1", parent=ss["Heading1"], fontSize=18, spaceAfter=10)
H2 = ParagraphStyle("h2", parent=ss["Heading2"], fontSize=13, spaceBefore=8, spaceAfter=6)
P = ParagraphStyle("p", parent=ss["BodyText"], fontSize=10, leading=14, spaceAfter=6)


def table(rows: list[list[str]], widths: list[float]) -> Table:
    t = Table(rows, colWidths=[w * mm for w in widths])
    t.setStyle(TableStyle([
        ("GRID", (0, 0), (-1, -1), 0.5, colors.black),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 9),
        ("ALIGN", (1, 0), (-1, -1), "RIGHT"),
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#E8ECF0")),
    ]))
    return t


def build(out: Path = OUT) -> Path:
    s: list = []
    # Page 1: cover and letter
    s += [Paragraph("Northwind Labs Ltd", H1),
          Paragraph("Annual Report FY2025 (fictional company, for demonstration only)", P),
          Paragraph("Letter from the Chair", H2),
          Paragraph("FY2025 was a year of disciplined growth. Total revenues rose to USD 131,950 thousand, "
                    "driven mainly by Cloud services, where three large enterprise migrations went live in the "
                    "second half of the year. Licensing grew more slowly because two long-standing customers "
                    "moved to subscription contracts, which spreads their payments over several years.", P),
          Paragraph("We opened a second engineering centre in Pune in March 2025 and ended the year with "
                    "1,240 employees. Attrition fell to 11.8 percent from 14.5 percent a year earlier, which "
                    "we attribute to the new internal mobility programme.", P),
          Paragraph("The Board recommends a final dividend of USD 0.42 per share.", P),
          PageBreak()]
    # Page 2: MD&A narrative
    s += [Paragraph("Management Discussion and Analysis", H2),
          Paragraph("Cloud services revenue increased because of higher consumption by existing customers and "
                    "the three enterprise migrations described in the Chair's letter. Average revenue per cloud "
                    "customer rose, while the number of cloud customers stayed broadly flat.", P),
          Paragraph("Cost of revenue grew more slowly than revenue as data-centre contracts were renegotiated in "
                    "the first quarter. As a result gross margin improved. Operating expenses rose mainly due to "
                    "hiring for the Pune centre and higher marketing spend in Europe.", P),
          Paragraph("The company recorded a one-time restructuring charge in its European region, which is why "
                    "the regional net result for Europe was negative in FY2024 before recovering in FY2025.", P),
          Paragraph("Principal risks", H2),
          Paragraph("The main risks are concentration of revenue in the five largest customers (38 percent of "
                    "revenue), currency movements between the US dollar and the euro, and the availability of "
                    "senior cloud engineers. The company does not provide guidance on future share prices.", P),
          PageBreak()]
    # Page 3: segment information
    s += [Paragraph("Segment information", H2),
          Paragraph("All amounts in USD thousands.", P),
          table([["Segment", "FY2024", "FY2025"],
                 ["Cloud services", "70,900", "78,200"],
                 ["Licensing", "47,500", "53,750"],
                 ["Total revenues", "118,400", "131,950"]], [80, 35, 35]),
          Spacer(1, 10),
          Paragraph("Regional net result (EUR thousands)", H2),
          table([["Region", "FY2024", "FY2025"],
                 ["Europe net result", "(1.234,50)", "2.310,00"]], [80, 35, 35]),
          PageBreak()]
    # Page 4: income statement
    s += [Paragraph("Consolidated statement of profit and loss", H2),
          Paragraph("All amounts in USD thousands.", P),
          table([["Line item", "FY2024", "FY2025"],
                 ["Revenue from operations", "118,400", "131,950"],
                 ["Cost of revenue", "(47,360)", "(50,140)"],
                 ["Gross profit", "71,040", "81,810"],
                 ["Operating expenses", "(48,925)", "(56,330)"],
                 ["Operating income", "22,115", "25,480"],
                 ["Finance costs", "(1,215)", "(980)"],
                 ["Profit before tax", "20,900", "24,500"],
                 ["Income tax expense", "(5,225)", "(6,125)"],
                 ["Net profit", "15,675", "18,375"]], [80, 35, 35]),
          PageBreak()]
    # Page 5: balance sheet and people
    s += [Paragraph("Consolidated balance sheet (extract)", H2),
          Paragraph("All amounts in USD thousands.", P),
          table([["Item", "FY2024", "FY2025"],
                 ["Cash and cash equivalents", "24,600", "31,250"],
                 ["Total assets", "162,300", "178,900"],
                 ["Total borrowings", "14,000", "9,500"],
                 ["Total equity", "101,750", "114,600"]], [80, 35, 35]),
          Spacer(1, 10),
          Paragraph("People", H2),
          table([["Metric", "FY2024", "FY2025"],
                 ["Employees at year end", "1,050", "1,240"],
                 ["Attrition rate", "14.5%", "11.8%"]], [80, 35, 35])]

    SimpleDocTemplate(str(out), pagesize=A4, title="Northwind Labs Ltd Annual Report FY2025",
                      leftMargin=18 * mm, rightMargin=18 * mm).build(s)
    return out


if __name__ == "__main__":
    print(build(Path(sys.argv[1]) if len(sys.argv) > 1 else OUT))
