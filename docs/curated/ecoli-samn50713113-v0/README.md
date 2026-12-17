# Hand-check table: 30 mobile element outcomes on one real run (17 December 2026)

`mge_handcheck.tsv` is the output of `python python/mge_handcheck.py --seed 12345` on the *E. coli* isolate `escherichia_coli_samn50713113` (an evaluation-study isolate, not a registered one): 12 real tools, real reads, insertion sequences annotated with ISEScan 1.7.3 and the ISfinder sequence file (SHA-256 `47607f9e398d200f1954b18b9d91d6f5a612331ee137cb10d63897688f9d5507`). The method, the rules and the caveats are in [../../MGE_HANDCHECK.md](../../MGE_HANDCHECK.md).

* 30 rows: 10 kept whole, 10 broken, 5 lost, 5 unplaceable. The script agrees with the pipeline on all 30 (`agree`), with the pipeline's `lost_below` line at 5 % (a 35 bp overlap is missed, not truncated).
* **`person_agree` is empty. A person fills it in** after opening the alignment (`<tool>.pred_vs_ref.paf`, `.pred_vs_ref.all.paf`), with a reason in `note` for every `no`.
* The same copies recur across tools, so the 30 rows cover fewer than 30 different copies.
* The alignments themselves are not in the repository. They are the outputs of the run, which was made outside it.
* The script was adjusted twice after a first look at this isolate (24 of 30 before the repeat rule, 29 before the rule on records already placed), so 30 of 30 on this seed is a sanity check, not a validation figure. Seeds 1 to 5 give 28, 29, 30, 30 and 29 of 30.
