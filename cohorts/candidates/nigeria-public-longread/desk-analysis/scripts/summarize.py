#!/usr/bin/env python3
"""summarize.py HERE TIER: acceptance counts and reasons for the reference builds."""
import sys, collections
from pathlib import Path
here, tier = Path(sys.argv[1]), sys.argv[2]
rows = [l.split("\t")[0] for l in (here/"cohort"/f"tier{tier}.tsv").read_text().splitlines()[1:]]
c = collections.Counter(); reasons = collections.Counter()
for s in rows:
    f = here/"status"/f"{s}.status"
    st = f.read_text().strip() if f.exists() else "not started"
    k = st.split(":")[0].split()[0]; c[k] += 1
    if k == "rejected": reasons[st.split(": ",1)[1][:70]] += 1
print(f"tier {tier}: {len(rows)} isolates ->", dict(c))
for r, n in reasons.most_common(8): print(f"  {n} rejected: {r}")
