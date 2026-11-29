# Evaluation results: gemini:gemini-3.6-flash+gemini-3.5-flash-lite

Run 2026-11-29 10:12 UTC on `northwind_annual_report_fy2025.pdf`, 25 cases, tables via tabledig (direct).

| Metric | Value |
|---|---|
| Answer accuracy | 40.0% |
| Citation precision | 77.8% |
| Citation recall | 60.0% |
| Hallucination rate (final answers) | 0.0% |
| Refusal accuracy | 80.0% |
| Self-corrected after verification | 1 |
| Median latency | 14.84 s |

| Category | Accuracy |
|---|---|
| change | 40.0% |
| lookup | 100.0% |
| mixed | 0.0% |
| narrative | 20.0% |
| period | 66.7% |
| ratio | 0.0% |
| refusal | 0.0% |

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
| C2 | FAIL | ERROR: 429 RESOURCE_EXHAUSTED. {'error': {'code': 429, 'message': 'You exceeded your current quota, please check your plan and billing details. For more informa… | error |
| C3 | pass | The attrition rate fell from 14.5% in FY2024 to 11.8% in FY2025 [p.1, p.5]. This represents an attrition rate change from FY2024 to FY2025 of -18.6% [p.5]. |  |
| C4 | FAIL | Total borrowings decreased from 14,000 USD thousands in FY2024 to 9,500 USD thousands in FY2025 [p.5]. This represents a change of -32.1% from FY2024 to FY2025 … | number -4500 |
| C5 | pass | Cloud services revenue was USD 70,900 thousand in FY2024 and increased to USD 78,200 thousand in FY2025 [p.3]. This corresponds to a percentage growth in Cloud … |  |
| R1 | FAIL | ERROR: 429 RESOURCE_EXHAUSTED. {'error': {'code': 429, 'message': 'You exceeded your current quota, please check your plan and billing details. For more informa… | error |
| R2 | FAIL | ERROR: 429 RESOURCE_EXHAUSTED. {'error': {'code': 429, 'message': 'You exceeded your current quota, please check your plan and billing details. For more informa… | error |
| N1 | pass | Cloud services revenue increased because of higher consumption by existing customers and three enterprise migrations [p.2]. The three large enterprise migration… |  |
| N2 | FAIL | ERROR: 429 RESOURCE_EXHAUSTED. {'error': {'code': 429, 'message': 'You exceeded your current quota, please check your plan and billing details. For more informa… | error |
| N3 | FAIL | ERROR: 429 RESOURCE_EXHAUSTED. {'error': {'code': 429, 'message': 'You exceeded your current quota, please check your plan and billing details. For more informa… | error |
| N4 | FAIL | ERROR: 429 RESOURCE_EXHAUSTED. {'error': {'code': 429, 'message': 'You exceeded your current quota, please check your plan and billing details. For more informa… | error |
| N5 | FAIL | not run | error |
| M1 | FAIL | not run | error |
| X1 | FAIL | not run | error |
| X2 | FAIL | not run | error |
| X3 | FAIL | not run | error |
| X4 | FAIL | not run | error |
