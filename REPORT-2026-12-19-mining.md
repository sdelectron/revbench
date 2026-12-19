# Revbench mining run — 2026-12-19, report from raw ledgers

Every number below recomputes from `data/ledger.jsonl` and `data/pairs.jsonl`
via `analysis/analyze_pairs.py`. Counted facts, inferences, and hope are kept
in separate piles.

## What ran (counted)

- Model: Qwen4-35B-A3B, local GGUF pinned by revision/SHA-256 in
  `harness/evidence/models.json`. No weights in this repo.
- Queue: `harness/mine.py night`, caps 500,000 tokens / 800 calls / 14,400s,
  development-only synthetic indices starting at f1000, 16 template families
  (`family = index % 16`, generator in `harness/develop.py`). Per case: up to
  3 blind samples, stop at first zero visible errors. One reproduced
  behavioral failure kept per source; syntax/protocol-only failures excluded.
  Positives and negatives replayed on 1,024 fresh inputs; 2,144 checks per pair.
- Started 07:37 EST. **Halted 10:20 EST on `ConnectionAbortedError`
  (WinError 10053)** — a client connection abort, cause unknown, server did
  not crash. This was not a cap stop and not a clock stop: it ended at
  324,801/500,000 tokens and 586/800 calls, ~76 minutes before its hard stop.
  Final heartbeat state `halted`, restored cleanly at 10:21 EST.
- **335 cases completed** (f1000–f1334), **586 calls** (1.75/case),
  **324,801 tokens** (970/case).
- **134 verified failure pairs** — 0.40 per completed case, 2,424 tokens and
  4.37 calls per pair. All 134 source hashes unique.
  - 53 `blind-recovery`: a later blind sample verified, so the pair is
    (wrong first shot → model's own verified body).
  - 81 `verified-reference`: no sample verified; accepted body is the
    source-derived reference. These are the harder residue.
- Batches: 1000 → 128 cases, 55 pairs; 1128 → 128 cases, 49 pairs;
  1256 → 79 cases, 30 pairs (halted mid-batch). Pair rate was stable
  (0.43 / 0.38 / 0.38) even as wall-clock per case drifted from ~14s to
  ~37–41s — token and call rates did not drift, only wall time did.
  `harness/queuesize.py` now preflights queue sizing on the trailing window
  instead of extrapolating from the first batch, which is exactly the
  mistake that drift would have caused.
- First-shot pass rate is only bounded, not counted: at most 201/335 (60%)
  passed first shot, because non-pair cases mix first-shot passes with
  protocol/syntax failures, which mining deliberately does not record as pairs.

## Failure classes (counted, with the method named)

Tags are overlapping lexical heuristics comparing rejected vs accepted bodies
(`analysis/analyze_pairs.py`), not semantic ground truth:

| Tag | Pairs (of 134) |
|---|---|
| constant-set differs | 94 |
| b/t assignment structure differs | 55 |
| `==` count differs | 50 |
| guard (`if`) count differs | 39 |
| `!=` count differs | 39 |
| `+` / `^` / `&` count differs | 38 / 37 / 37 |
| `<` count differs | 30 |

Witnesses: 65 pairs diverge only in field `a`, 28 only in field `b`, 41 in
both. 132 of 134 witnesses need a single input byte — these failures are
shallow to expose, which is good for a checker and says nothing about depth.

Examples (rejected → accepted):

- f1001 (family 9): `b=(x==3)^(b^1);` → `if(x==3){b=b^1;}` — boolean
  arithmetic substituted for a conditional toggle; wrong whenever `x!=3`.
- f1006 (family 14): spurious leading `a=a+x;` before an otherwise correct
  body — an invented accumulation step.
- f1003 (family 11): guard/branch structure rebuilt wrongly, dropping the
  nested `b==1` update on one path.

## Per-family rates (counted)

| Family | Cases | Pairs | Rate | | Family | Cases | Pairs | Rate |
|---|---|---|---|---|---|---|---|---|
| 0 | 21 | 2 | 9.5% | | 8 | 21 | 9 | 42.9% |
| 1 | 21 | 16 | 76.2% | | 9 | 21 | 6 | 28.6% |
| 2 | 21 | 0 | 0% | | 10 | 21 | 1 | 4.8% |
| 3 | 21 | 8 | 38.1% | | 11 | 21 | 12 | 57.1% |
| 4 | 21 | 10 | 47.6% | | 12 | 21 | 6 | 28.6% |
| 5 | 21 | 12 | 57.1% | | 13 | 21 | 9 | 42.9% |
| 6 | 21 | 0 | 0% | | 14 | 21 | 16 | 76.2% |
| 7 | 20 | 15 | 75.0% | | 15 | 21 | 12 | 57.1% |

## What this implies (inference, labeled)

- At 0.40 pairs/case, ~1,000 pairs would take ~2,500 cases, ~4,400 calls,
  ~2.4M tokens, and roughly 20–28 wall-clock hours at observed rates.
  That arithmetic is the easy part and mostly irrelevant: **template variety
  blocks adapter training more than pair count does.** These 134 pairs span
  14 of 16 families of one generator shape (single-loop, two-field, byte
  stream); two families are already saturated at zero failures. Mining more
  of the same buys constants, not families. The ~1,000 pairs / 50 families
  figure is a planning guess, not a measured threshold, and **no training is
  authorized**.
- The fix in tree: `harness/v4gen.py` generates 48 templates across 6
  families, split by **whole template** into 24 train / 24 heldout, skeleton
  audit clean (48 unique skeletons, no overlap with the v3 or mining
  generators), 3,072 C-vs-Rust differential checks, 0 mismatches. Honest
  limit: still one ABI, no heap/pointers/cross-function calls/floats/nested
  loops. Multi-function realism is the Lua ladder's job (`harness/zio.rs`).
- `harness/report.py` now reports per-template breakdowns, Wilson CIs, exact
  paired McNemar tests, and a ranking gate (≥10 template clusters and
  p<0.05 required to crown a winner). On the 36-case study it reproduces
  Qwen4-vs-Gemma p=0.388 / 0.289 / 0.289 / 1.000 — the lead is real on every
  arm and cheaper per solve, and it is **not statistically established**;
  36 cases = 3 templates × 12 constant sets, two at ceiling, gap concentrated
  in masked-accumulator. Qwen4 stays the working pick; a tie is not ruled out.

## Regressions as signal (replay, counted)

`harness/BASIN.md`: retaining regressing-but-informative candidates and
recombining them solved 2/10 previously unsolved cases at a large checker
budget — but an incumbent-only control solved 1 of those 2, blind sampling
solved 3/10, and only one case genuinely needed the regressing parent.
Pre-fixed live-test criteria are in that file; the claim retires if
recombination can't beat the control. Not yet run live.

## Caveats that don't move

- Synthetic corpus, one generator shape, corpus sensitivity is real: easier
  corpora flatter later scores, and cross-run comparisons stay off the table.
- Nothing here proves anything about realistic-scale parity. State across
  function boundaries, allocation, callbacks, and concurrency remain untested
  at model level.
- Hope, labeled as hope: that verified failure pairs at family scale teach a
  local model to close the gap. These ledgers show the pairs can be mined and
  verified cheaply. They do not show the teaching works.
