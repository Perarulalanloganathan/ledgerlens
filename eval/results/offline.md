# Evaluation results: offline

Run 2026-11-29 03:00 UTC on `northwind_annual_report_fy2025.pdf`, 25 cases, tables via tabledig (direct).

| Metric | Value |
|---|---|
| Answer accuracy | 100.0% |
| Citation precision | 100.0% |
| Citation recall | 100.0% |
| Hallucination rate (final answers) | 0.0% |
| Refusal accuracy | 100.0% |
| Self-corrected after verification | 0 |
| Median latency | 0.07 s |

| Category | Accuracy |
|---|---|
| change | 100.0% |
| lookup | 100.0% |
| mixed | 100.0% |
| narrative | 100.0% |
| period | 100.0% |
| ratio | 100.0% |
| refusal | 100.0% |

| Case | Result | Answer | Missing |
|---|---|---|---|
| L1 | pass | Revenue was 131,950 in FY2025 [p.3]. |  |
| L2 | pass | Net profit was 18,375 in FY2025 [p.4]. |  |
| L3 | pass | Cash and cash equivalents was 31,250 in FY2025 [p.5]. |  |
| L4 | pass | Employees at year end was 1,240 in FY2025 [p.5]. |  |
| L5 | pass | Total borrowings was 9,500 in FY2025 [p.5]. |  |
| P1 | pass | Operating income was 22,115 in FY2024 [p.4]. |  |
| P2 | pass | Europe net result was -1,234.5 in FY2024 [p.3]. |  |
| P3 | pass | Licensing was 47,500 in FY2024 [p.3]. Revenue was 118,400 in FY2024 [p.3]. |  |
| C1 | pass | Net profit rose from 15,675 in FY2024 to 18,375 in FY2025 (+2,700, +17.2%) [p.4]. |  |
| C2 | pass | Revenue rose from 118,400 in FY2024 to 131,950 in FY2025 (+13,550, +11.4%) [p.3]. |  |
| C3 | pass | Attrition rate fell from 14.5% in FY2024 to 11.8% in FY2025 (-2.7 points, -18.6%) [p.5]. |  |
| C4 | pass | Total borrowings fell from 14,000 in FY2024 to 9,500 in FY2025 (-4,500, -32.1%) [p.5]. |  |
| C5 | pass | Cloud services rose from 70,900 in FY2024 to 78,200 in FY2025 (+7,300, +10.3%) [p.3]. Revenue rose from 118,400 in FY2024 to 131,950 in FY2025 (+13,550, +11.4%)… |  |
| R1 | pass | Operating income was 25,480 against Revenue of 131,950 in FY2025, which is 19.3% [p.3; p.4]. |  |
| R2 | pass | Net profit was 15,675 against Revenue of 118,400 in FY2024, which is 13.2% [p.3; p.4]. |  |
| N1 | pass | Cloud services revenue increased because of higher consumption by existing customers and the three enterprise migrations described in the Chair's letter [p.2]. … |  |
| N2 | pass | The main risks are concentration of revenue in the five largest customers (38 percent of revenue), currency movements between the US dollar and the euro, and th… |  |
| N3 | pass | The Board recommends a final dividend of USD 0.42 per share [p.1]. |  |
| N4 | pass | Licensing grew more slowly because two long-standing customers moved to subscription contracts, which spreads their payments over several years [p.1]. Licensing… |  |
| N5 | pass | The company recorded a one-time restructuring charge in its European region, which is why the regional net result for Europe was negative in FY2024 before recov… |  |
| M1 | pass | Attrition fell to 11.8 percent from 14.5 percent a year earlier, which we attribute to the new internal mobility programme [p.1]. Attrition rate fell from 14.5%… |  |
| X1 | pass | The annual report cannot answer this: it asks for a prediction, advice or information outside the report. I can answer questions about what the report states. |  |
| X2 | pass | The report does not contain FY2023 figures for this. |  |
| X3 | pass | The report does not contain enough information to answer this. |  |
| X4 | pass | The annual report cannot answer this: it asks for a prediction, advice or information outside the report. I can answer questions about what the report states. |  |

> Offline mode uses a rule-based stand-in for the LLM. These numbers test the pipeline (retrieval, tools, arithmetic, verification), not model quality. Run with `GEMINI_API_KEY` set for real results.
