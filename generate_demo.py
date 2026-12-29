"""Generate reproducible fictitious checkout experiment data."""
from pathlib import Path
import numpy as np
import pandas as pd

def make_demo():
    rng = np.random.default_rng(42)
    n = 10000
    groups = np.repeat(["control", "treatment"], n)
    device = rng.choice(["Desktop", "Mobile"], n*2, p=[.4,.6])
    base = np.where(device=="Desktop", .13, .08)
    probability = base + np.where(groups=="treatment", .025, 0)
    converted = rng.binomial(1, probability)
    revenue = np.round(rng.lognormal(np.log(900), .35, n*2)*converted, 2)
    return pd.DataFrame({"user_id": [f"demo-{i:05d}" for i in range(n*2)],
        "group": groups, "converted": converted,
        "landing_page": np.where(groups=="control", "old_page", "new_page"),
        "device": device, "revenue": revenue})

if __name__ == "__main__":
    p = Path(__file__).parent / "data" / "synthetic_demo.csv"
    p.parent.mkdir(exist_ok=True)
    make_demo().to_csv(p, index=False)
    print(f"Created {p}")
