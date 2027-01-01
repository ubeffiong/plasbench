#!/usr/bin/env python3
"""The later additions to the Bins view: the replicon network, the rule text on a check, which tools use which evidence, the hash of scores.tsv, and the links out of the detail panel.

  * a pair of replicons is green only when the table of known pairs lists it, red for two alleles of one type that are not listed, and grey 'unverified' for any other pair (never drawn as compatible);
  * fewer than two replicons draws nothing and says so; the network is deterministic;
  * the 'rules' link of a check carries the parameters of its category; the provenance section holds the tool-by-evidence table and the SHA-256 of scores.tsv, which the checks never change;
  * the detail kit links only to sections that exist in the report.
Standard library only.
"""
import hashlib
import os
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "python"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bin_view_fixture as fx  # noqa: E402
import report_bin_charts as bc  # noqa: E402
import report_bins_view as bv  # noqa: E402

ok = True


def check(label, good, detail=""):
    global ok
    print(f"  {'ok  ' if good else 'FAIL'}  {label}{'' if good else ' -> ' + str(detail)[:300]}")
    ok &= bool(good)


compat = {("co_resident_ok", "IncFIA", "IncFIB"), ("multi_allele_ok", "IncFII", "IncFII")}
print("the replicon pairs")
check("a listed pair is co-resident", bc.replicon_pair_state("IncFIA(x)", "IncFIB(y)", compat) == "co_resident_ok")
check("the pair is found in either order", bc.replicon_pair_state("IncFIB(y)", "IncFIA(x)", compat) == "co_resident_ok")
check("two alleles of a listed multi-allele type are accepted", bc.replicon_pair_state("IncFII(a)", "IncFII(b)", compat) == "multi_allele_ok")
check("two alleles of an unlisted type are a chimera candidate", bc.replicon_pair_state("IncX1(a)", "IncX1(b)", compat) == "incompatible")
check("an unlisted pair of different types is unverified, never compatible", bc.replicon_pair_state("IncX1(a)", "IncN(b)", compat) == "unverified")
check("the allele is cut from the type", bc.replicon_type("IncFIB(AP001918)") == "IncFIB" and bc.replicon_type("Col156_1") == "Col156")
net = bc.replicon_network(["IncFIA(x)", "IncFIB(y)", "IncX1(z)"], compat)
check("three replicons draw three edges, each with its state", net.svg and [r["pair"] for r in net.rows] == ["co_resident_ok", "unverified", "unverified"], [r["pair"] for r in net.rows])
check("fewer than two replicons draws nothing and says why", not bc.replicon_network(["IncFIA(x)"], compat).svg and "fewer than two" in bc.replicon_network([], compat).note)
check("the network is deterministic", bc.replicon_network(["IncFIA(x)", "IncFIB(y)"], compat).svg == bc.replicon_network(["IncFIA(x)", "IncFIB(y)"], compat).svg)

print("the view")
with tempfile.TemporaryDirectory() as tmp:
    res = os.path.join(tmp, "res")
    fx.make(res)
    island = bv.Data(res).island()
    check("a bin with two replicons shows the network in its detail, a bin with one does not", 0 < sum("Replicons of" in v for v in island.values()) < len(island), sum("Replicons of" in v for v in island.values()))
    scores = os.path.join(tmp, "scores.tsv")
    with open(scores, "w", encoding="utf-8") as h:
        h.write("tool\tscore\nt\t1\n")
    sha = hashlib.sha256(open(scores, "rb").read()).hexdigest()
    page = bv.inject("<html><head><style></style></head><body><nav><a href='#recommendations'>R</a></nav><section id='recommendations'>R</section></body></html>", res, None, scores)
    check("the provenance section shows the SHA-256 of scores.tsv", sha in page)
    check("and says the checks do not read or change it", "change no score" in page)
    check("the tool-by-evidence table is in the provenance section", "Which tools use which evidence themselves" in page and "platon" in page)
    check("a check's rules link carries its category's parameters", "large_bin_bp = 50000" in page)
    check("without a scores file no hash is claimed", sha not in bv.inject("<html><head><style></style></head><body><section id='recommendations'>R</section></body></html>", res))
    kit = open(os.path.join(ROOT, "assets", "report", "bins_kit.html"), encoding="utf-8").read()
    check("the detail panel links out only to sections that exist", "document.getElementById(t[0])" in kit)

print("PASS" if ok else "FAIL")
sys.exit(0 if ok else 1)
