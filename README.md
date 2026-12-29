# ExperimentIQ | Statistical A/B Testing & Business Decision Platform

A local-first experimentation analytics application that helps a product or marketing analyst answer:
**Did a change improve conversion enough to justify considering rollout?**

Built for a Data Analyst / Data Scientist portfolio, with Python, Pandas, NumPy, SciPy, SQL (SQLite), and Streamlit. No Docker, API keys, external servers, or machine learning required.

## Highlights

- CSV ingestion and user-level validation, with a visible exclusion audit
- Two-sided two-proportion Z-test (Fisher exact fallback for sparse counts), confidence intervals, absolute and relative uplift
- Sample ratio mismatch detection using chi-square or exact binomial testing
- Prospective equal-allocation sample-size planner
- Transparent rules requiring data quality, statistical evidence, practical effect, sample target, fixed horizon, and guardrail review
- Optional Welch t-test for revenue per user and exploratory segment analysis with Holm correction
- Projected revenue scenario and uncertainty range
- SQLite experiment history, downloadable Markdown reports, JSON results and segment CSV
- Reproducible, clearly labeled synthetic checkout dataset and automated tests

## Quick start (Windows / Anaconda Prompt)

```bat
conda create -n experimentiq python=3.12 -y
conda activate experimentiq
cd /d "C:\Projects\ExperimentIQ"
python -m pip install -r requirements.txt
python -m unittest discover -s tests -v
python -m streamlit run app.py
```

Open http://localhost:8501 if the browser does not open automatically. Replace the path with your actual extracted project folder. See **BUILD_GUIDE.md** for every installation, operation, code walkthrough, testing, dataset and GitHub step.

## Demonstration results

The included synthetic dataset has 20,000 fictitious users, 10,000 per group. With two-sided alpha = .05:
- Control: 974/10,000 = 9.74%
- Treatment: 1,278/10,000 = 12.78%
- Absolute uplift: +3.04 percentage points; relative uplift: +31.21%
- p-value ≈ 1.04e-11; 95% Newcombe interval ≈ +2.16 to +3.92 pp
- Allocation SRM p = 1.00
- At a hypothetical 100,000 monthly visitors and ₹1,000/order, projected incremental revenue is ₹30.4 lakh/month, with conversion-uncertainty interval about ₹21.65–39.16 lakh. This is a synthetic scenario, not an actual revenue gain or profit.

Default verdict is HOLD because the analyst must confirm the planning conditions and guardrail review. Checking those boxes simulates review for the demo only. Do not attest to them without evidence on a real experiment.

## Data

`data/synthetic_demo.csv` is generated using seed 42 by `generate_demo.py`. It is entirely artificial.
Optional real-world practice: [Kaggle A/B Testing](https://www.kaggle.com/datasets/zhangluyuan/ab-testing). Download the CSV yourself, inspect the dataset's license and definitions, and upload it. Kaggle data is not included and was not retrieved or tested in this build.

Required schema: `user_id,group,converted`. Group is control/treatment or A/B; converted must be 0/1. Optional `landing_page` uses old_page/new_page mapping, `device`, `segment`, `traffic_source`, and per-user `revenue` (INR including zeros). Use one row per independent randomized user.

## Architecture

CSV → Pandas validation → SciPy statistical engine → Streamlit dashboard → SQLite aggregate results → reports.

```text
ExperimentIQ/
  app.py                 Streamlit dashboard and report rendering
  core.py                Validation, statistical tests, planner, decision rules
  database.py            SQLite schema, inserts, joins and reads
  generate_demo.py       Reproducible synthetic data
  data/synthetic_demo.csv
  tests/test_core.py
  tests/test_dashboard.py
  .streamlit/config.toml
  requirements.txt
  README.md
  BUILD_GUIDE.md
  test_results.txt
  .gitignore
```

SQLite creates `data/experiments.db` automatically. The schema uses experiments, group_metrics, and results tables. Only aggregate experiment results are persisted; no individual visitor IDs are saved in SQLite.

## Validation and limitations

13 automated tests cover known conversion examples, sparse outcomes, zero baseline, cleaning, allocation mismatch, sample planning, decision rules, segments, revenue projections, SQLite round trip and Streamlit demo interactions. Tested using Python 3.12 on Linux with the pinned dependencies. See `test_results.txt`.

The application is an educational portfolio project, not a production experimentation service. It assumes independent randomized users and a fixed analysis horizon. The app does not verify randomization, duration, sample planning or guardrails independently; analysts must supply those checks. The sample-size planner assumes a 50:50 split and uses a normal approximation. Segment findings are exploratory; Holm adjustment applies within the selected variable, not across all investigations. Data exclusions can introduce bias; the decision engine flags them rather than issuing a positive verdict. Actual Kaggle data, Windows installation, file upload via a real browser, and visual browser rendering were not verified in this environment.

## Portfolio presentation

Show the demo and a real case study separately, explain H0/H1, alpha, absolute vs relative lift, confidence intervals and sample-size planning, and demonstrate a withheld decision when data quality fails. Document your own findings rather than claiming fabricated business impact. Add your own dashboard screenshots after running locally.
