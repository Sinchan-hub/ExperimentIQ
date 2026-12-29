"""ExperimentIQ: interactive statistical decision support, local-first."""
from pathlib import Path
import json
import math
import pandas as pd
import streamlit as st
from core import (validate, analyze, sample_size, decide, revenue_impact,
                  segment_analysis, revenue_test)
from database import save_experiment, history, get_experiment

ROOT = Path(__file__).parent
st.set_page_config(page_title="ExperimentIQ", page_icon="📊", layout="wide")

def p_text(p):
    return f"{p:.4g}"

def report(payload):
    r, a, impact = payload["result"], payload["audit"], payload["impact"]
    relative = ("Undefined (zero baseline)" if r["relative_uplift"] is None
                else f'{r["relative_uplift"]*100:+.2f}%')
    return f"""# ExperimentIQ experiment report
Experiment: {payload['name']}
Data source: {payload['source']}
Hypothesis: {payload['hypothesis']}

## Verdict: {payload['decision']}
{payload['reason']}

## Conversion analysis
- Control: {r['conversions_a']:,}/{r['n_a']:,} ({r['rate_a']:.2%})
- Treatment: {r['conversions_b']:,}/{r['n_b']:,} ({r['rate_b']:.2%})
- Absolute change: {r['uplift']*100:+.2f} percentage points
- Relative change: {relative}
- Test: {r['test']}; p = {p_text(r['p_value'])}
- {(1-r['alpha'])*100:.0f}% confidence interval: {r['ci_low']*100:+.2f} to {r['ci_high']*100:+.2f} pp
- Sample ratio mismatch p-value: {p_text(r['srm_p'])} (threshold .01, on analyzed rows)
- Rows received: {a['input_rows']:,}; retained: {a['clean_rows']:,}; excluded: {a['excluded_rows']:,}
- Audit: {json.dumps(a)}
- Required users per group: {payload['required_per_arm']:,}
- Minimum useful absolute effect: {payload['min_effect']*100:.2f} pp
- Fixed horizon/random assignment confirmed: {payload['planned']}
- Guardrail review confirmed: {payload['guardrails']}

## Business impact (scenario, not observed profit)
- Monthly traffic: {payload['traffic']:,}; order value: INR {payload['order_value']:,.2f}
- Incremental monthly revenue: INR {impact['monthly']:,.2f}
- Interval from conversion uncertainty: INR {impact['low']:,.2f} to {impact['high']:,.2f}
- Assumes constant traffic and identical average order value; does not include costs.

## Limitations
One row per independent randomized user. Fixed-horizon two-sided inference.
Data cleaning may bias estimates; investigate all exclusions. Guardrails are attested by the analyst,
not independently measured by the app. Segment analysis is exploratory.
Synthetic data is fictitious. No claim about actual business performance.
"""

st.title("ExperimentIQ")
st.caption("STATISTICAL EXPERIMENTATION  /  BUSINESS DECISION SUPPORT")
st.sidebar.header("Experiment settings")
source = st.sidebar.radio("Dataset", ["Synthetic demo", "Upload CSV"])
name = st.sidebar.text_input("Experiment name", "Checkout redesign")
hypothesis = st.sidebar.text_input("Hypothesis", "The new checkout changes conversion probability.")
alpha = st.sidebar.selectbox("Significance level", [.05, .01, .10], format_func=lambda x: f"{x:.0%}")
expected = st.sidebar.slider("Planned control allocation (%)", 10, 90, 50)/100
min_effect = st.sidebar.number_input("Minimum useful absolute improvement (pp)", 0., 100., .5, .1)/100
planned = st.sidebar.checkbox("Preplanned horizon reached and independent random assignment verified")
guardrails = st.sidebar.checkbox("Business guardrails reviewed and acceptable")
st.sidebar.caption("For the synthetic demo, check these only to simulate the conditions. For real experiments, verify them externally.")

overview, planner, segments, impact_tab, archive = st.tabs(
    ["Overview", "Experiment planner", "Segment analysis", "Business impact", "History & reports"])

with planner:
    st.header("Plan the next experiment")
    st.write("Estimate the minimum sample needed for a two-sided fixed-horizon test with equal allocation.")
    c1, c2, c3 = st.columns(3)
    baseline = c1.number_input("Baseline conversion (%)", .1, 99., 10., .1)/100
    lift = c2.number_input("Minimum detectable relative lift (%)", .1, 100., 20., .1)/100
    power = c3.selectbox("Target power", [.8, .9], format_func=lambda x: f"{x:.0%}")
    try:
        n_plan = sample_size(baseline, lift, alpha, power)
        st.metric("Users per group", f"{n_plan:,}")
        st.metric("Total users", f"{2*n_plan:,}")
        st.caption(f"Target conversion: {baseline*(1+lift):.2%}. Approximate normal formula, 50:50 split. "
                   "The MDE is a planning input, not the business improvement threshold.")
    except ValueError as exc:
        n_plan = None
        st.error(str(exc))
    st.info("Use the sample-size estimate before launching; never choose the plan after observing significance.")
    required = st.number_input("Previously planned minimum users per arm", min_value=2,
                               value=4000, step=100)
    st.caption("Enter the actual prespecified target for this completed experiment; the demo uses 4,000. "
               "For unequal splits, use an externally calculated target for the smaller arm.")

with impact_tab:
    st.header("Revenue scenario")
    col_a, col_b = st.columns(2)
    traffic = col_a.number_input("Monthly visitors", min_value=0, value=100000, step=1000)
    order_value = col_b.number_input("Average revenue per conversion (INR)", min_value=0., value=1000., step=100.)
    st.caption("Scenario assumes stable conversion rates, traffic and identical order values. Revenue is not profit.")

with overview:
    if source == "Synthetic demo":
        st.info("Synthetic demonstration • 20,000 fictitious users, generated with seed 42. Not real business data.")
        raw = pd.read_csv(ROOT/"data"/"synthetic_demo.csv", dtype={"user_id": "string"})
        source_label = "Synthetic demo (seed 42)"
    else:
        upload = st.file_uploader("Upload experiment CSV", type=["csv"])
        st.caption("Required: user_id, group (control/treatment or A/B), converted (0/1). "
                   "Optional: landing_page (old_page/new_page), device, segment, revenue.")
        raw = None
        source_label = "User-uploaded CSV"
        if upload:
            try:
                raw = pd.read_csv(upload, dtype={"user_id": "string"})
                source_label += ": " + upload.name
            except Exception as exc:
                st.error(f"Could not read CSV: {exc}")
    result = None
    if raw is not None:
        try:
            clean, audit = validate(raw)
            st.subheader("Data quality")
            q = st.columns(4)
            q[0].metric("Input rows", f"{audit['input_rows']:,}")
            q[1].metric("Valid users", f"{audit['clean_rows']:,}")
            q[2].metric("Excluded rows", f"{audit['excluded_rows']:,}")
            q[3].metric("Duplicates / conflicts", f"{audit['exact_duplicates']+audit['conflicting_rows']:,}")
            with st.expander("Inspect validation audit"):
                st.json(audit)
            result = analyze(clean, alpha, expected)
            decision, reason = decide(result, audit, min_effect, planned, guardrails, int(required))
            if decision == "CONSIDER ROLLOUT":
                st.success(decision + " — " + reason)
            elif decision in ["INVESTIGATE", "RETAIN CONTROL"]:
                st.error(decision + " — " + reason)
            else:
                st.warning(decision + " — " + reason)
            st.subheader("Conversion performance")
            r = result
            k = st.columns(4)
            k[0].metric("Control", f"{r['rate_a']:.2%}")
            k[1].metric("Treatment", f"{r['rate_b']:.2%}")
            k[2].metric("Absolute uplift", f"{r['uplift']*100:+.2f} pp")
            k[3].metric("P-value", p_text(r["p_value"]))
            rates = pd.DataFrame({"group": ["Control A", "Treatment B"],
                                  "conversion (%)": [r["rate_a"]*100,r["rate_b"]*100]})
            left, right = st.columns([3, 2])
            with left:
                st.bar_chart(rates, x="group", y="conversion (%)", color="#087F8C")
            with right:
                st.markdown("**Statistical evidence**")
                st.write(r["test"])
                st.write(f"{(1-alpha)*100:.0f}% interval for absolute uplift: "
                         f"{r['ci_low']*100:+.2f} to {r['ci_high']*100:+.2f} pp")
                st.write("Relative lift: " + ("Undefined" if r["relative_uplift"] is None
                    else f"{r['relative_uplift']:+.2%}"))
                st.write(f"Allocation check p = {p_text(r['srm_p'])} (flag below .01; cleaned users)")
                st.caption("H₀: equal conversion probabilities. H₁: different conversion probabilities.")
            st.dataframe(pd.DataFrame({"Group":["Control","Treatment"],
                "Users":[r["n_a"],r["n_b"]], "Conversions":[r["conversions_a"],r["conversions_b"]]}),
                hide_index=True, width="stretch")
            rv = revenue_test(clean)
            if rv:
                st.subheader("Secondary metric: revenue per user")
                st.write(f"Control: ₹{rv['mean_a']:,.2f} | Treatment: ₹{rv['mean_b']:,.2f} | "
                         f"Welch t-test p = {p_text(rv['p_value'])}")
                st.caption("Exploratory; includes zero-revenue users and assumes revenue column is INR. "
                           "Not the primary decision metric.")
        except ValueError as exc:
            st.error(str(exc))
            result = None

with segments:
    st.header("Explore customer segments")
    st.caption("Holm-adjusted p-values control multiple comparisons within the displayed segment variable. "
               "Subgroup differences in significance do not prove different treatment effects.")
    if result is not None:
        choices = [c for c in ["device","segment","traffic_source"] if c in clean.columns]
        if choices:
            col = st.selectbox("Segment variable", choices)
            try:
                detail = segment_analysis(clean,col,alpha)
                if not detail.empty:
                    st.dataframe(detail, hide_index=True, width="stretch")
                    st.bar_chart(detail, x="segment", y="uplift_pp", color="#087F8C")
                    st.download_button("Download segment CSV", detail.to_csv(index=False), "segments.csv", "text/csv")
                else:
                    st.info("No segments have two users per group.")
            except ValueError as exc:
                st.error(str(exc))
        else:
            st.info("This data has no supported segment column. Try the synthetic demo.")
    else:
        st.info("Load a valid experiment first.")

with impact_tab:
    if result is not None:
        impact = revenue_impact(result, traffic, order_value)
        st.metric("Projected additional orders / month", f"{impact['extra_orders']:+,.0f}")
        st.metric("Projected incremental revenue / month", f"₹{impact['monthly']:+,.0f}")
        st.write(f"Conversion uncertainty range: ₹{impact['low']:+,.0f} to ₹{impact['high']:+,.0f}")
    else:
        st.info("Load a valid experiment to model revenue.")

with archive:
    st.header("Save and export")
    if result is not None:
        payload = dict(name=name, source=source_label, hypothesis=hypothesis, result=result,
            audit=audit, decision=decision, reason=reason, impact=impact, traffic=int(traffic),
            order_value=float(order_value), required_per_arm=int(required), min_effect=min_effect,
            planned=planned, guardrails=guardrails)
        c1,c2,c3 = st.columns(3)
        c1.download_button("Download report (.md)", report(payload), "experiment_report.md", "text/markdown")
        c2.download_button("Download results (.json)", json.dumps(payload, indent=2, allow_nan=False),
                           "experiment_results.json", "application/json")
        if c3.button("Save experiment to SQLite"):
            if not name.strip():
                st.error("Enter an experiment name.")
            else:
                eid = save_experiment(name, source_label, hypothesis, payload)
                st.success(f"Saved experiment #{eid}.")
    st.subheader("Experiment history")
    records = history()
    if records:
        table = pd.DataFrame(records, columns=["ID","Name","Source","Saved UTC","P-value",
                                               "Uplift (fraction)","Decision","Users"])
        st.dataframe(table, hide_index=True, width="stretch")
        selected = st.selectbox("Select saved experiment", table.ID.tolist())
        saved = get_experiment(int(selected))
        st.download_button("Download saved report", report(saved),
                           f"experiment_{selected}.md","text/markdown")
    else:
        st.info("No saved experiments yet.")
