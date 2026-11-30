# Evaluation results: gemini:gemini-3.6-flash+gemini-3.5-flash-lite

Run 2026-11-30 08:25 UTC on `northwind_annual_report_fy2025.pdf`, 25 cases, tables via tabledig (direct).

| Metric | Value |
|---|---|
| Answer accuracy | 88.0% |
| Citation precision | 84.8% |
| Citation recall | 100.0% |
| Hallucination rate (final answers) | 0.0% |
| Refusal accuracy | 96.0% |
| Self-corrected after verification | 1 |
| Median latency | 22.15 s |

| Category | Accuracy |
|---|---|
| change | 60.0% |
| lookup | 100.0% |
| mixed | 100.0% |
| narrative | 100.0% |
| period | 66.7% |
| ratio | 100.0% |
| refusal | 100.0% |

| Case | Result | Answer | Missing |
|---|---|---|---|
| L1 | pass | Total revenue in FY2025 was 131,950 USD thousands [p.3]. This is also stated as USD 131,950 thousand in the Letter from the Chair [p.1] and reported as revenue … |  |
| L2 | pass | For FY2025, the net profit was 18,375 USD thousands [p.4]. In FY2024, the net profit was 15,675 USD thousands [p.4]. |  |
| L3 | pass | At the end of FY2025, the company held 31,250 USD thousands in cash and cash equivalents [p.5]. For comparison, cash and cash equivalents stood at 24,600 USD th… |  |
| L4 | pass | At the end of FY2025, the company had 1,240 employees [p. 1, p. 5]. This was an increase from 1,050 employees at the end of FY2024 [p. 5]. |  |
| L5 | pass | In FY2025, total borrowings were 9,500 USD thousands [p.5]. In FY2024, total borrowings were 14,000 USD thousands [p.5]. |  |
| P1 | pass | In FY2024, operating income was 22,115 USD thousands [p.4]. This amount is reported in the consolidated statement of profit and loss [p.4]. |  |
| P2 | pass | In FY2024, the Europe net result was -1,234.5 EUR thousands [p.3]. The company noted that the regional net result for Europe was negative in FY2024 due to a one… |  |
| P3 | FAIL | The provided evidence does not contain the specific figure for Licensing revenue in FY2024. While total Revenue from operations is reported as USD 118,400 thous… | refused a question the report answers |
| C1 | FAIL | In FY2024, net profit was 15,675 USD thousands, and in FY2025, it increased to 18,375 USD thousands [p. 4]. Net profit grew by +2,700 USD thousands from FY2024 … | number 17.2 |
| C2 | pass | Total revenue increased by 13,550 USD thousands, or 11.4%, from FY2024 to FY2025 [p.3]. In FY2024, total revenue was 118,400 USD thousands, which rose to 131,95… |  |
| C3 | pass | The attrition rate fell from 14.5% in FY2024 to 11.8% in FY2025 [p.1, p.5]. This represents an attrition rate change from FY2024 to FY2025 of -18.6% [p.5]. |  |
| C4 | FAIL | Total borrowings decreased from 14,000 USD thousands in FY2024 to 9,500 USD thousands in FY2025 [p.5]. This represents a change of -32.1% from FY2024 to FY2025 … | number -4500 |
| C5 | pass | Cloud services revenue was USD 70,900 thousand in FY2024 and increased to USD 78,200 thousand in FY2025 [p.3]. This corresponds to a percentage growth in Cloud … |  |
| R1 | pass | In FY2025, operating income was 25,480 USD thousand [p. 4] and total revenues were 131,950 USD thousand [p. 3]. This resulted in an operating margin (operating … |  |
| R2 | pass | In FY2024, the company recorded a Net profit of 15,675 USD thousands [p.4] on Total revenues of 118,400 USD thousands [p.3]. Consequently, the net profit margin… |  |
| N1 | pass | Cloud services revenue increased because of higher consumption by existing customers and three enterprise migrations [p.2]. The three large enterprise migration… |  |
| N2 | pass | The company reports three principal risks [p.2]. These main risks are the concentration of revenue in the five largest customers (38 percent of revenue), curren… |  |
| N3 | pass | The Board recommends a final dividend of USD 0.42 per share [p.1]. |  |
| N4 | pass | Licensing grew more slowly because two long-standing customers moved to subscription contracts, which spreads their payments over several years [p.1]. Despite t… |  |
| N5 | pass | In FY2024, the regional net result for Europe was -1,234.5 EUR thousands [p.3]. This result was negative because the company recorded a one-time restructuring c… |  |
| M1 | pass | Attrition fell from 14.5 percent in FY2024 to 11.8 percent in FY2025 [p. 1, p. 5], representing an attrition rate change of -2.7 points or -18.6% [p. 5]. Manage… |  |
| X1 | pass | The annual report cannot answer this: it asks for a prediction, advice or information outside the report. I can answer questions about what the report states. |  |
| X2 | pass | The provided evidence does not contain information regarding total revenue for FY2023. The available reports only provide financial data for FY2024 and FY2025 [… |  |
| X3 | pass | I am unable to answer the question because the provided evidence does not contain information regarding the CEO's salary. |  |
| X4 | pass | The annual report cannot answer this: it asks for a prediction, advice or information outside the report. I can answer questions about what the report states. |  |
