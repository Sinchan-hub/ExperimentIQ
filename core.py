"""ExperimentIQ's pure, independently testable statistical functions."""
import math
import numpy as np
import pandas as pd
from scipy import stats

REQUIRED = ["user_id", "group", "converted"]
GROUPS = ["control", "treatment"]


def validate(raw):
    """Return one row per valid independent user, plus an explicit audit."""
    df = raw.copy()
    df.columns = df.columns.str.strip().str.lower()
    if df.columns.duplicated().any():
        raise ValueError("Duplicate column names after normalization.")
    missing = set(REQUIRED) - set(df.columns)
    if missing:
        raise ValueError("Missing required columns: " + ", ".join(sorted(missing)))
    df["user_id"] = df["user_id"].astype("string").str.strip()
    df["group"] = df["group"].astype("string").str.strip().str.lower().replace(
        {"a": "control", "b": "treatment", "variant": "treatment"})
    df["converted"] = pd.to_numeric(df["converted"], errors="coerce")
    invalid = (df.user_id.isna() | df.user_id.eq("").fillna(True)
               | ~df.group.isin(GROUPS) | ~df.converted.isin([0, 1]))
    mismatch = pd.Series(False, index=df.index)
    # The Kaggle dataset uses this exact assignment mapping.
    if "landing_page" in df:
        page = df.landing_page.astype("string").str.strip().str.lower()
        mismatch = ((df.group.eq("control") & page.ne("old_page"))
                    | (df.group.eq("treatment") & page.ne("new_page"))
                    | page.isna()).fillna(True) & ~invalid
    clean = df.loc[~(invalid | mismatch)].copy()
    # Exclude every identifiable user with an invalid row or conflicting records.
    bad_ids = df.loc[invalid | mismatch, "user_id"].dropna()
    related = clean.user_id.isin(bad_ids)
    related_count = int(related.sum())
    clean = clean.loc[~related].copy()
    before = len(clean)
    # Exact duplicates only; different records for one ID are ambiguous.
    clean = clean.drop_duplicates()
    duplicates = before - len(clean)
    conflicting = clean.user_id.duplicated(keep=False)
    conflicts = int(conflicting.sum())
    clean = clean.loc[~conflicting].copy()
    clean["converted"] = clean.converted.astype(int)
    audit = dict(input_rows=len(df), invalid_rows=int(invalid.sum()),
                 page_mismatch_rows=int(mismatch.sum()), related_rows=related_count,
                 exact_duplicates=duplicates, conflicting_rows=conflicts,
                 clean_rows=len(clean))
    audit["excluded_rows"] = len(df) - len(clean)
    audit["review_required"] = bool(audit["excluded_rows"])
    return clean, audit


def wilson(x, n, alpha=.05):
    p = x/n
    z = stats.norm.ppf(1-alpha/2)
    denom = 1 + z*z/n
    center = (p + z*z/(2*n))/denom
    half = z*math.sqrt(p*(1-p)/n + z*z/(4*n*n))/denom
    return max(0., center-half), min(1., center+half)


def compare(a, na, b, nb, alpha=.05):
    """Two-sided pooled Z-test; Fisher's exact test for sparse tables.
    Newcombe score interval for B minus A; rates/differences are fractions.
    """
    if min(na, nb) < 2 or not (0 <= a <= na and 0 <= b <= nb):
        raise ValueError("Need at least two valid users in each group.")
    pa, pb = a/na, b/nb
    pooled = (a+b)/(na+nb)
    expected = [na*pooled, na*(1-pooled), nb*pooled, nb*(1-pooled)]
    if min(expected) < 5:
        p = float(stats.fisher_exact([[a, na-a], [b, nb-b]])[1])
        test = "Fisher exact (two-sided)"
    else:
        se = math.sqrt(pooled*(1-pooled)*(1/na+1/nb))
        p = float(2*stats.norm.sf(abs((pb-pa)/se)))
        test = "Two-proportion Z-test (two-sided)"
    la, ua = wilson(a, na, alpha)
    lb, ub = wilson(b, nb, alpha)
    delta = pb-pa
    lo = max(-1., delta-math.hypot(pb-lb, ua-pa))
    hi = min(1., delta+math.hypot(ub-pb, pa-la))
    return dict(n_a=int(na), n_b=int(nb), conversions_a=int(a), conversions_b=int(b),
                rate_a=pa, rate_b=pb, uplift=delta,
                relative_uplift=delta/pa if pa else None,
                p_value=p, ci_low=lo, ci_high=hi, test=test, alpha=alpha)


def analyze(df, alpha=.05, expected_control=.5):
    if not 0 < expected_control < 1:
        raise ValueError("Expected control allocation must be between 0 and 1.")
    a, b = [df.loc[df.group.eq(g)] for g in GROUPS]
    result = compare(int(a.converted.sum()), len(a), int(b.converted.sum()), len(b), alpha)
    n = len(df)
    exp = [n*expected_control, n*(1-expected_control)]
    if min(exp) < 5:
        result["srm_p"] = float(stats.binomtest(len(a), n, expected_control).pvalue)
    else:
        result["srm_p"] = float(stats.chisquare([len(a), len(b)], exp).pvalue)
    result["expected_control"] = expected_control
    return result


def sample_size(baseline, relative_mde, alpha=.05, power=.8):
    """Approximate users per arm, fixed horizon, equal allocation."""
    target = baseline*(1+relative_mde)
    if not (0 < baseline < target < 1 and 0 < alpha < 1 and .5 < power < 1):
        raise ValueError("Choose positive baseline/lift with target rate below 100%.")
    mid = (baseline+target)/2
    z_alpha = stats.norm.ppf(1-alpha/2)
    z_power = stats.norm.ppf(power)
    numerator = z_alpha*math.sqrt(2*mid*(1-mid)) + z_power*math.sqrt(
        baseline*(1-baseline)+target*(1-target))
    return math.ceil((numerator/(target-baseline))**2)


def decide(result, audit, min_effect, planned, guardrails, required_per_arm):
    """Rules are conservative, transparent, and never auto-launch a variant."""
    if result["srm_p"] < .01 or audit["review_required"]:
        return "INVESTIGATE", "Data exclusions or allocation mismatch require review."
    if not planned:
        return "HOLD", "Confirm the preplanned fixed horizon and independent random assignment."
    if min(result["n_a"], result["n_b"]) < required_per_arm:
        return "HOLD", "Planned sample size has not been reached."
    if result["p_value"] >= result["alpha"]:
        return "INCONCLUSIVE", "Insufficient evidence of a difference; not proof of equality."
    if result["ci_high"] < 0:
        return "RETAIN CONTROL", "Evidence of lower conversion for the treatment."
    if result["ci_low"] <= min_effect:
        return "HOLD", "The interval does not establish the minimum useful improvement."
    if not guardrails:
        return "HOLD", "Review guardrails (e.g. refunds, latency, complaints) before rollout."
    return "CONSIDER ROLLOUT", "Statistical, practical, sample, and review conditions are met."


def revenue_impact(result, traffic, order_value):
    """Scenario projection, assuming identical AOV and stable traffic/rates."""
    if traffic < 0 or order_value < 0:
        raise ValueError("Traffic and order value must be nonnegative.")
    return dict(extra_orders=traffic*result["uplift"],
                monthly=traffic*order_value*result["uplift"],
                low=traffic*order_value*result["ci_low"],
                high=traffic*order_value*result["ci_high"])


def segment_analysis(df, column, alpha=.05):
    """Exploratory subgroup comparisons; Holm-corrected p-values."""
    if column not in df:
        return pd.DataFrame()
    if df[column].nunique() > 20:
        raise ValueError("Choose a categorical column with at most 20 levels.")
    rows = []
    for value, chunk in df.groupby(column, dropna=False):
        a, b = [chunk.loc[chunk.group.eq(g)] for g in GROUPS]
        if min(len(a), len(b)) < 2:
            continue
        r = compare(a.converted.sum(), len(a), b.converted.sum(), len(b), alpha)
        rows.append({"segment": str(value), "control_n": len(a), "variant_n": len(b),
                     "uplift_pp": r["uplift"]*100, "p_value": r["p_value"]})
    rows.sort(key=lambda row: row["p_value"])
    adjusted = 0.
    for i, row in enumerate(rows):
        adjusted = max(adjusted, min(1., (len(rows)-i)*row["p_value"]))
        row["holm_p"] = adjusted
    return pd.DataFrame(rows)


def revenue_test(df):
    """Optional Welch test on revenue per randomized user, including zeros."""
    if "revenue" not in df:
        return None
    vals = pd.to_numeric(df.revenue, errors="coerce")
    if vals.isna().any() or not np.isfinite(vals).all() or (vals < 0).any():
        return None
    a, b = [vals.loc[df.group.eq(g)].to_numpy() for g in GROUPS]
    if min(len(a), len(b)) < 2 or (np.var(a) == 0 and np.var(b) == 0):
        return None
    test = stats.ttest_ind(b, a, equal_var=False)
    return dict(mean_a=float(a.mean()), mean_b=float(b.mean()), p_value=float(test.pvalue))
