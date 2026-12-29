# ExperimentIQ — complete step-by-step build and run guide

## 1. What you are building

A local Streamlit application that analyzes an A/B experiment. Control = old design (A), treatment = new design (B). Conversion is a 1 for a user who completed the target action, and 0 otherwise.

Your project is different from a notebook because it validates incoming data, estimates required sample sizes, checks allocation, assesses uncertainty and business impact, issues a reasoned decision, and saves reproducible reports.

## 2. Prerequisites (Windows)

1. Install Anaconda if not already installed. Use the official distribution from https://www.anaconda.com/download. You do not need Docker.
2. Install VS Code if you want to view/edit source code (https://code.visualstudio.com/). Open VS Code, select Extensions on the left, search "Python" and install the Microsoft Python extension.
3. Optional: install Git using https://git-scm.com/download/win if you want to use Git commands. Git is not required to run the application.
4. Download the supplied ZIP. In File Explorer, open Downloads, right-click the ZIP, choose Extract All, and choose a convenient location, e.g. C:\Projects.
5. Open the extracted directory. You should see an ExperimentIQ folder. Open it; confirm that app.py, requirements.txt, and data are visible. If a second ExperimentIQ folder exists inside the first, use the inner folder containing app.py.
6. In Explorer's View menu, enable file name extensions if necessary. No file should end in .py.txt.

## 3. Create a clean environment

1. Click Windows Start and search "Anaconda Prompt". Open it (not your existing crime_env).
2. Type each command individually, press Enter, and wait until it finishes:
   
   ```bat
   conda --version
   conda create -n experimentiq python=3.12 -y
   conda activate experimentiq
   python --version
   where python
   ```
   
   The prompt should begin with (experimentiq). Python version should be 3.12.x.
3. Navigate to the folder containing app.py. Example:

   ```bat
   cd /d "C:\Projects\ExperimentIQ"
   dir
   ```

   Replace the example with your real location. The /d option changes both directory and drive. To copy the correct path, open the folder in Explorer, click its address bar and copy the full path. Paste inside double quotes.
4. Check that dir lists app.py, core.py, database.py, requirements.txt, and data.
5. Install dependencies:

   ```bat
   python -m pip install --upgrade pip
   python -m pip install -r requirements.txt
   python -m pip check
   python -c "import pandas,numpy,scipy,streamlit; print('Dependencies OK')"
   ```

   Never install everything into base if you can avoid it. SQLite and unittest are built into Python; no separate database server is needed.
6. Open VS Code from this folder if desired:

   ```bat
   code .
   ```

   If code is not recognized, open VS Code manually, choose File > Open Folder, and select the folder containing app.py. Press Ctrl+Shift+P, choose Python: Select Interpreter, and select the experimentiq environment. In VS Code, use the Explorer column to open the files. Continue running the app from Anaconda Prompt.

## 4. Understand the actual files before you run

The ZIP supplies every source file. No additional code needs to be copied from chat. If you prefer to learn by typing the project yourself, make a new folder, reproduce the folder structure in README.md, and use the corresponding supplied source file verbatim for each step below.

### Step 4.1 — generate_demo.py and data/

- Open generate_demo.py.
- NumPy's seeded generator creates 10,000 control and 10,000 treatment visitors, assigning a fictional device and a Bernoulli conversion outcome.
- Revenue is generated only for converting visitors; this is explicitly fictitious, not Kaggle data.
- Run this from the project root if you need to regenerate the included data:

  ```bat
  python generate_demo.py
  dir data
  ```

- Inspect a small sample and counts:

  ```bat
  python -c "import pandas as pd; d=pd.read_csv('data/synthetic_demo.csv'); print(d.head()); print(d.shape); print(d.groupby('group').converted.agg(['count','sum','mean']))"
  ```

- Expect 20,000 rows. A sample size of 10,000 per arm is intentional.

### Step 4.2 — core.py, data validation

Read validate(). It normalizes headers/group labels, checks identifiers, validates binary outcomes, and checks landing-page assignments when present. Exact repeated rows are deduplicated; conflicting user records and identifiable users affected by invalid rows are excluded. The audit tracks input, invalid rows, assignment mismatches, related exclusions, exact duplicate rows, conflicting rows and retained rows.

Any exclusion triggers an INVESTIGATE verdict. The computed results can be seen but must not be treated as definitive. Real experiment exclusions can introduce bias; investigate assignments and use the appropriate intent-to-treat analysis rather than blindly dropping bad records.

Try it in the Python terminal:

```bat
python
```

Then enter:

```python
import pandas as pd
from core import validate
raw = pd.read_csv("data/synthetic_demo.csv", dtype={"user_id": "string"})
clean, audit = validate(raw)
print(audit)
print(clean.head())
exit()
```

Expect 20,000 retained, zero exclusions and review_required=False.

### Step 4.3 — core.py, primary statistics

Read wilson(), compare(), and analyze().

1. Conversion rate = conversions / randomized users.
2. Absolute uplift = treatment rate - control rate, reported in percentage points.
3. Relative uplift = absolute uplift / control rate. Undefined if control rate is zero.
4. Null hypothesis H0: the two conversion probabilities are equal.
5. Alternative H1: they differ.
6. Pooled Z statistic = (pB - pA) / sqrt(p_pool * (1 - p_pool) * (1/nA + 1/nB)).
7. Two-sided p-value = 2 * P(Z >= |observed z|). If expected table counts are sparse, use Fisher's exact test instead.
8. Newcombe confidence interval for the difference is built from Wilson score intervals of the two proportions. A 95% interval is a repeated-sampling uncertainty statement, not a 95% posterior probability.
9. Allocation check: compare observed group sizes against the predefined allocation using a chi-square goodness-of-fit test, or exact binomial when expected counts are small. Flag p < .01.

Run a known example:

```bat
python -c "from core import compare; print(compare(1000,10000,1150,10000))"
```

Expect a difference of .015 (1.5 pp), relative lift .15 (15%), and p about .0006. The significance level is selected before analysis. A p-value is not the probability the null hypothesis is true.

### Step 4.4 — core.py, experiment planning

Read sample_size(). It accepts baseline probability, target relative improvement, alpha, and power; the formula uses the normal approximation for two independent proportions with equal allocation. The formula is rounded up to whole users per group.

```bat
python -c "from core import sample_size; print(sample_size(.10,.20,.05,.8))"
```

Expect 3841 users per arm, approximately 7682 total, to detect a change from 10% to 12% with 80% power using the specified approximation. Do not use this as a stop rule after looking at interim results. Unequal allocation needs separate planning.

### Step 4.5 — core.py, decision and business logic

Read decide() in order:
1. Investigate allocations with SRM p < .01 or any excluded records.
2. Hold unless the actual experiment design and fixed horizon are verified.
3. Hold if either arm has not reached the previously planned minimum.
4. Inconclusive if p >= alpha (does not prove no effect).
5. Retain control if the interval is entirely below zero and the difference is significant.
6. Hold if the confidence interval's lower limit does not exceed the minimum useful absolute effect.
7. Hold if business guardrails have not been reviewed.
8. Consider rollout only if all checks pass; analyst approval is still needed.

The sample-size MDE is a planning input and the minimum useful absolute effect is a practical decision input. The two are not interchangeable.

Read revenue_impact(). Monthly revenue change = traffic × absolute conversion difference × assumed revenue per conversion. The scenario interval translates confidence bounds using the same assumptions. It is not profit, and does not model AOV uncertainty or future traffic changes.

Read segment_analysis(). It calculates separate comparisons by one available segment variable, then applies Holm adjustment to the p-values. This does not establish that treatment effects differ between segments. Read revenue_test(): optional exploratory Welch t-test of mean per-user revenues, including zero-revenue visitors.

### Step 4.6 — database.py

The file uses standard Python sqlite3. connect() creates these tables if missing:
- experiments: ID, name, source, timestamp, hypothesis
- group_metrics: experiment_id, group_name, user count and conversions
- results: experiment_id, p-value, uplift, decision, full JSON report payload

Primary and foreign keys associate results with experiments. save_experiment() uses parameterized SQL and a transaction. history() uses a join and sum; get_experiment() returns the saved result.

No raw visitor IDs are persisted. The database is not committed to GitHub. It is created automatically on launching the app.

### Step 4.7 — app.py and .streamlit/config.toml

Open app.py and identify the sidebar settings, tabs, calls to core.py, and database actions. Streamlit reruns the script after user changes; this makes the prototype easy to understand. config.toml sets the color theme.

The dashboard has five tabs: Overview, Experiment planner, Segment analysis, Business impact, History & reports.

## 5. Run tests before starting the app

In the activated Anaconda Prompt, from the app.py folder:

```bat
python -m unittest discover -s tests -v
```

The included tests cover the statistical core, validation, a database transaction, segments and the Streamlit demo. Expect 13 passing tests and OK. Streamlit's testing framework may print informational runtime warnings.

If tests fail, read the last traceback carefully, check your directory and Python environment, and compare your source with the supplied files. Do not claim passing tests until you execute them.

## 6. Launch and operate the app

1. Run:

   ```bat
   python -m streamlit run app.py
   ```

2. Wait for the server's Local URL. Usually http://localhost:8501. Open that URL in Chrome/Edge if it doesn't open automatically.
3. Leave the Anaconda Prompt running. Do not close it while you are using the app.
4. Select Synthetic demo in the sidebar. It loads automatically. Review the banner showing that the data is synthetic.
5. Overview shows total input rows, valid users, excluded rows and duplicates/conflicts. Expand the audit.
6. Observe the control=9.74%, treatment=12.78%, +3.04 pp uplift, relative lift about +31.21%, p about 1.04e-11 and 95% CI about +2.16 to +3.92 pp. Default recommendation HOLD is intentional.
7. For demonstration only, tick both sidebar checkboxes to simulate the planned horizon/randomization and guardrail review. With default settings, verdict becomes CONSIDER ROLLOUT. You have not actually verified a real business experiment.
8. In Experiment planner, set baseline=10%, relative MDE=20%, power=80%, alpha=5%. Observe 3841 users per group and 7682 total. The field "Previously planned minimum users per arm" is the actual decision target, separate from the planner estimate. Keep demo target 4000; change it to 12000 to verify HOLD, then restore 4000.
9. In Segment analysis, choose device. Compare Mobile vs Desktop; inspect counts, uplift and adjusted p-values. Download the segment CSV if desired.
10. Business impact: enter monthly traffic 100000 and average revenue per conversion 1000. Observe hypothetical +3040 orders and +₹3,040,000/month, not observed revenue. Modify traffic to see results change.
11. History & reports: click "Download report (.md)" to obtain a readable Markdown report. Click "Download results (.json)" for structured results. Your browser generally saves files to Downloads.
12. Click "Save experiment to SQLite", then verify the row appears in experiment history. Choose its ID and download the saved report.
13. Close and reopen the app. History remains, stored in data/experiments.db.
14. Stop the server using Ctrl+C in Anaconda Prompt. Next time, activate the environment, cd to the project, and rerun the Streamlit command.

## 7. Import the Kaggle A/B experiment data

1. Open https://www.kaggle.com/datasets/zhangluyuan/ab-testing in a browser.
2. Log in if Kaggle requests login. Inspect the dataset description and license. Download the archive and extract it.
3. Locate ab_data.csv (or the equivalent CSV). Open it in a text editor or use Pandas to inspect headers rather than modifying it in Excel.
4. Common expected fields: user_id, timestamp, group, landing_page, converted. Control maps to old_page; treatment maps to new_page. If your selected file has other names, adapt headers or use another user-level dataset with the required schema. Save a copy with exact headers. Do not make up missing user IDs or conversion outcomes.
5. Optionally copy the CSV into data/ab_data.csv. It is ignored by Git.
6. Start the application; choose Upload CSV in the sidebar, click Browse files and select the CSV.
7. Check the audit. Kaggle's commonly used experiment data may contain misallocated or duplicate users. Investigate those records; the tool deliberately withholds a positive decision on any exclusions.
8. Analyze conversion. Do not interpret missing segment/revenue fields as zero. The optional tabs will explain unavailable segment data.
9. Enter prespecified test settings only if documented. For retrospective datasets where randomized assignment or stopping rules cannot be verified, leave the relevant checkboxes unchecked.
10. Save a separate case report and cite the dataset source in your GitHub README. The Kaggle file is not supplied; its actual schema and results were not verified here.

## 8. Run SQL queries yourself

After saving at least one experiment through the dashboard, use Anaconda Prompt from the root:

```bat
python
```

Enter:

```python
import sqlite3
import pandas as pd
con = sqlite3.connect("data/experiments.db")
print(pd.read_sql_query("SELECT * FROM experiments", con))
print(pd.read_sql_query("SELECT group_name, users, conversions, 100.0*conversions/users AS conversion_pct FROM group_metrics", con))
print(pd.read_sql_query("SELECT e.name, r.p_value, r.uplift, r.decision FROM experiments e JOIN results r ON e.id = r.experiment_id", con))
con.close()
exit()
```

Explain the join and the relation between experiment_id and id in interviews.

## 9. Troubleshooting

- conda not recognized: use Anaconda Prompt; check Anaconda installation.
- python not recognized or wrong version: activate experimentiq and use where python.
- app.py not found: type dir, navigate to the inner directory containing app.py.
- ModuleNotFoundError: activate the correct env, run python -m pip install -r requirements.txt.
- Port in use: run python -m streamlit run app.py --server.port 8502 and open localhost:8502.
- Upload says missing columns: confirm the exact required headers in CSV; avoid Excel's .xlsx format.
- Previous experiment history missing: save the experiment, verify the same project folder and data/experiments.db.
- SQLite locked: stop extra app instances. Avoid manually editing the database during a write.
- Delete demo history only if you intentionally want to remove all saved experiments: stop the app and make a backup of experiments.db before moving or deleting it. A fresh database is recreated automatically.

## 10. GitHub portfolio

1. Create a GitHub account if needed. Create a new repository, e.g. ExperimentIQ. Choose Public only if you intend to share it. Do not initialize it with a README if pushing this complete existing folder.
2. Add real screenshots: run the app, choose synthetic demo, capture Overview, Planner, Business impact and History. Use Windows Snipping Tool and save the images in a new screenshots folder. Do not capture private visitor data.
3. Update README.md with your actual observations, screenshots and source citations. Explicitly mark simulated results.
4. In the project folder, check for an existing git repo first:

   ```bat
   git --version
   git status
   ```

5. If not a Git repo, initialize it. Set user.name and user.email if Git asks; use your preferred name and GitHub private noreply email where appropriate.

   ```bat
   git init
   git add .
   git status
   git commit -m "Build ExperimentIQ experimentation analytics platform"
   git branch -M main
   git remote add origin https://github.com/YOUR-USERNAME/ExperimentIQ.git
   git push -u origin main
   ```

   Replace YOUR-USERNAME. If Git asks for authentication, follow GitHub's sign-in workflow; never paste credentials into source files. Inspect git status before committing to ensure no actual Kaggle CSV, SQLite history, credentials or user data are included. If a remote already exists, inspect git remote -v before changing it.
6. Open the repository in your browser. Confirm README, source, tests, synthetic dataset and screenshots are visible.
7. Link the repository in your resume and describe actual completed work.

## 11. Interview preparation

- Why A/B testing? Compare a randomized change against a control while quantifying uncertainty.
- Why Fisher exact sometimes? The normal approximation is poor for sparse contingency tables.
- What is p-value? Under H0 and modeling assumptions, probability of evidence at least this extreme; not probability H0 is true.
- Why SRM? A mismatch in planned allocation may indicate tracking, assignment, filtering or enrollment problems.
- Why confidence intervals? They show compatible effect magnitudes, not just significance.
- Why not simply deploy when p < .05? Business thresholds, valid data, planning and guardrails matter.
- Why SQLite? Lightweight local storage with real SQL joins and transactions; no server required.
- Why no ML? Randomized causal comparisons and statistical inference are the appropriate tools here.
- Why Holm? Helps control family-wise error for multiple subgroup tests.
- What is a limitation? Fixed-horizon independent-user analysis; not sequential inference, clustering, or a production deployment engine.
- How would you improve it? Automated guardrail integration, separate randomization/event ingestion, audit trails and sequential methods validated by experiment specialists.

Resume wording after you personally run and understand the project:
"Developed an interactive statistical experimentation platform using Python, SciPy, SQL and Streamlit, integrating user-level validation, hypothesis testing, confidence intervals, sample-size planning, business-impact scenarios and auditable decision rules. Processed 20,000 reproducible synthetic observations in a demo, with automated statistical and dashboard tests." Update this with any accurately verified real dataset findings.
