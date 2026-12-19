# Revbench pass@k study — 2026-12-19, report from raw ledgers

36 paired, previously unrun two-field byte loops, 12 per stratum (fork, event
priority, accumulator-dependent guards), same supplied ABI and skeleton for
all models, seeded and fixed before inference (`harness/PLAN.md`). Selection
by visible probes only; private probes only after locking; confidence logged
only. Models pinned by revision and SHA-256 in `harness/evidence/models.json`.

## Results (n=36, same cases)

| Model | k1 | k3 | k4 blind | repair after k3 | k8 |
|---|---|---|---|---|---|
| Qwen4-35B-A3B | 29/36 | 33/36 | 34/36 | 33/36 | — |
| Gemma 4 26B-A4B | 25/36 | 29/36 | 30/36 | 32/36 | 31/36 |
| gpt-oss-20b | 0/36 | 3/36 | 4/36 | 4/36 | — |

Tokens per solved case: Qwen4 k1 722, k4 876; Gemma k1 911, k4 1,377,
repair 1,358. Gemma's advantage is wall-clock only (~2.3× faster to a worse
answer). Equal-budget check (3,500 tokens AND 15s per case, prefix
truncation): Qwen4 34/36, Gemma 30/36, gpt-oss 3/36.

## Ranking, at the strength the evidence supports

Qwen4 is ahead on every arm and cheaper per solve, so it is the working
pick. **The lead is not statistically established.** Exact paired McNemar
tests (now computed by `harness/report.py`): p≈0.39 first-shot, p≈0.29 at
three and four samples, p=1.0 after repair. The 36 cases are 3 templates ×
12 constant sets, two templates at ceiling, and the gap concentrates in the
masked-accumulator template (7/12 vs 4/12 first shot, 10/12 vs 7/12 at k4).
A tie is not ruled out, and template variety — not more constants — is what
a decisive comparison needs (`harness/v4gen.py`).

## Other findings

- Blind sampling is the engine; repair is model-dependent. For Qwen4 a
  fourth blind sample rescued a case while repair rescued none of three —
  cut repair for Qwen4. For Gemma, repair after k3 (32/36) beat blind k4
  (30/36) and k8 (31/36) — keep as a Gemma-specific arm; don't generalize
  from seven repair calls.
- gpt-oss-20b is out, fairly: reasoning was enabled and 132 of 143 locked
  answers still failed the output protocol.
- Confidence is decoration: ~0.95–1.0 regardless of outcome.
- These cases were easier than the earlier bake-off's; corpus changed, not
  the model. Cross-run comparisons stay off the table.
- Lua rung 1 (`harness/zio.rs`) is a manual port of Lua 5.4.8 `lzio.c`,
  verified by differential comparison plus the official test suite. It
  proves the verification shape, nothing about any model.
