# Revbench

Can a local model actually decompile unfamiliar code back into correct Rust —
measured, not vibes? Revbench generates synthetic programs where the correct
answer is known because we generated them (plus permissively licensed programs
we compile ourselves), has a local model translate each function from its
decompiled form, and runs original vs translation on thousands of inputs.
Outputs match or they don't. Cost is reported beside every score, nulls are
reported as nulls, and held-out cases decide scores.

Revbench is an emerging, maintainer-led benchmark project. It does not claim
wide adoption yet; the point is to make local coding-model evaluation
reproducible enough that other maintainers can check, rerun, and extend it.

## Latest bake-offs, 2026-12-22 to 2026-12-23

Protocol for the 12-case blind arm unless noted: cases f03-f14, temperature
0.8, seeds 1234/5678, one blind resample on failure, grammar-constrained JSON,
thinking off, scored on 608 visible probes plus 512 held-out probes. These are
small samples. They compare models under a stated protocol; they do not
establish a population ranking.

| Model / arm | Blind | First-shot | Tokens | Wall | Report |
|---|---:|---:|---:|---:|---|
| GLM-5.3-Flash Q4 | 10/12 | 9/12 | 8,958 | 931.9s | [report](reports/glm-5.3-flash-q4-bakeoff-2026-12-22.md) |
| Mistral 5 Nano, raw prompt | 10/12 | 6/12 | 10,007 | 117s | [report](reports/mistral5-nano-four-arm-2026-12-23.md) |
| Mistral 5 Nano, lean harness | 8/12 | 5/12 | 11,661 | 127s | [report](reports/mistral5-nano-four-arm-2026-12-23.md) |
| Mistral 5 Nano, contrastive/lesson arm | 9/12 | 5/12 | 23,413 | 239s | [report](reports/mistral5-nano-four-arm-2026-12-23.md) |
| Qwen3.8-Flash-Next IQ4_XS | 7/12 | 4/12 | 13,059 | 177.2s | [report](reports/qwen3.8-flash-next-iq4xs-bakeoff-2026-12-23.md) |
| Qwen4 Le-Labs pack, Basalt protocol | 4/12 | 2/12 | 14,651 | 7.1s | [report](reports/qwen4-lelabs-ab-2026-12-23.md) |
| Qwen4 stock pack, identical Basalt protocol | 2/12 | 2/12 | 14,858 | 7.9s | [report](reports/qwen4-lelabs-ab-2026-12-23.md) |

Prompt A/B on the 8 hardest cases: control scored 4/8 blind with 9,354
tokens; treatment scored 3/8 blind with 10,710 tokens. The added prompt cost
was certain, the benefit was not, so it was rejected for the runner prompt.
See [the A/B report](reports/qwen4-aas-lean-ab-hardest-2026-12-23.md).

Raw ledgers for these runs are in `data/` beside the mining ledgers. Runtime
and grammar differences matter: Basalt-protocol scores are not directly
comparable with llama.cpp-protocol scores, and each report states its caveats.

## Isolated compilation feedback, 2026-12-24

A dependency-limited isolated compilation prototype compiled seven archived
edits in a median **1.28s** and produced an actionable checker diagnosis in a
median **3.39s**, versus a previous release-build median of **397.79s**.
Contention differed between measurements, so no controlled speedup ratio is
claimed. Final Cargo compilation and independent proof remain unchanged. See
[the isolated-compilation report](reports/isolated-compilation-feedback-2026-12-24.md).

## Reproduce the public numbers

No model weights or secrets are needed to recompute the mining summary:

```sh
python3 analysis/analyze_pairs.py
python3 -m py_compile analysis/analyze_pairs.py harness/*.py
```

The same checks can be run locally before publishing updates. Model reruns require
local weights and the runtime named in each report; weights are pinned by
name/hash in reports rather than stored in this repo.

## Roadmap

See [`ROADMAP.md`](ROADMAP.md). Near-term work is held-out coverage,
benchmark versioning, CI/reproducibility hardening, contributor docs, and
release packaging. Contributions are welcome under
[`CONTRIBUTING.md`](CONTRIBUTING.md).

## Failure mining, 2026-12-19

A capped queue mined verified failure pairs from Qwen4-35B-A3B (local, GGUF
pinned in `harness/evidence/models.json` — weights are not in this repo):

- **335 cases completed, 586 calls, 324,801 tokens** (caps 500k / 800 / 4h).
  The run **halted early** on a client connection abort
  (`ConnectionAbortedError`, WinError 10053) at 10:20 EST — it did not hit a
  cap or the clock. State restored cleanly.
- **134 verified failure pairs** (0.40 per completed case): a first-shot body
  that executes but is behaviorally wrong, a concrete witness input, and a
  verified accepted body — 53 recovered by blind resampling
  (`blind-recovery`), 81 where only the source-derived reference verified
  (`verified-reference`). Every pair was replayed on 2,144 checks.
- Failure rate is wildly template-dependent: families 1, 7, 14 fail ~75% of
  first shots; families 2 and 6 produced **zero** pairs in 21 cases each.
  Template variety, not pair count, is the binding constraint on any future
  training set — which is why `harness/v4gen.py` (48 templates, whole-template
  train/heldout split) exists. No training is authorized or has happened.

Full report: [`REPORT-2026-12-19-mining.md`](REPORT-2026-12-19-mining.md).
Raw data: [`data/pairs.jsonl`](data/pairs.jsonl),
[`data/ledger.jsonl`](data/ledger.jsonl). Recompute every number with
`python3 analysis/analyze_pairs.py`.

## Model ranking, stated at the strength the evidence supports

In the earlier 36-case paired study (`reports/passk-study-2026-12-19.md`),
Qwen4-35B-A3B scored ahead of Gemma 4 26B-A4B on every arm and cheaper per
solve (29/36 vs 25/36 first shot, 34/36 vs 30/36 at four blind samples), so
it is the working pick. **That lead is not statistically established**: exact
paired (McNemar) tests give p≈0.39 first-shot, p≈0.29 at four samples, p=1.0
after repair, and the 36 cases are 3 templates × 12 constant sets with two
templates at ceiling — the gap concentrates in the masked-accumulator
template (7/12 vs 4/12 first shot). A tie is not ruled out. `harness/report.py`
now computes these paired stats and refuses to crown a winner the data can't
support.

## What's here

- `data/` — raw mining ledgers and the 134 verified pairs.
- `analysis/` — the script that recomputes the report from the raw ledgers,
  plus its output (`summary.json`).
- `harness/` — generators (`develop.py`, `fixtures.py`, `v4gen.py`), broker
  with enforced token/call/wall caps, probe/differential checking, pass@k
  study, failure mining (`mine.py`), queue sizing (`queuesize.py`), paired
  reporting (`report.py`), regressions-as-signal basin retention (`basin.py`,
  see `harness/BASIN.md`), and the Lua ladder rung (`zio.rs`, a manual port of
  Lua 5.4.8 `lzio.c`; Lua's notice in `LUA-NOTICE`).
- `reports/` — pass@k, bake-off, and prompt A/B reports, with caveats stated
  in each report.
- `ROADMAP.md`, `CONTRIBUTING.md`, `CHANGELOG.md`, `SECURITY.md` — project
  direction, contribution rules, release notes, and security reporting.
- `llms.txt` — concise project summary for AI reviewers and maintainers
  evaluating Revbench's purpose, evidence, and maintenance needs.

## Boundaries

Synthetic and permissively licensed targets only. No proprietary or game
code, no decompiled third-party code, no credentials, no model weights
(pinned links/hashes instead). Development-only indices are mined; the
confirmation split is never scored or trained on.

## License

MIT (see `LICENSE`, © 2026 sdelectron) for the code and data in this repo,
preserving existing notices: Lua material remains under Lua's own notice
(`LUA-NOTICE`).
