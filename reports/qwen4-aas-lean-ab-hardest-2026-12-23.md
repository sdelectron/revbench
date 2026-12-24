# Qwen4 lean AAS-derived prompt subset — Revbench hardest-case A/B, 2026-12-23

Question: does adding a lean subset of the new AAS-derived rules (inventory
first, verbatim constants/guards, destination discipline, preserve old
fields, per-path checks, numeric edges) to the local Qwen runner prompt
help on Revbench's hardest cases, before adopting it in production?
Production runner prompt was NOT changed.

## Hardest-case selection

Blind (final, after one resample) failures counted across 7 prior arms:
GLM Q4, Flash-Next IQ4_XS, Nano raw/existing/stolen, Qwen4 Le-Labs,
Qwen4 stock (Basalt protocol).

| Case | Blind fails / 7 arms |
|---|---|
| f04, f05, f09, f13 | 4 |
| f06, f08, f10, f14 | 3 |
| f03, f11, f12 | 2 |
| f07 | 0 |

Hardest subset = the 4-fail tier plus the tied 3-fail tier = 8 cases
(f04 f05 f06 f08 f09 f10 f13 f14), rather than arbitrarily cutting the tie.

## Protocol

Local Qwen4 Le-Labs Basalt pack, already running on port 8099
(alias qwen4-35b-a3b, --gbnf-grammar on; verified from process command line
and basalt_config.json; left running afterward since this test did not
start it). Blind arm identical to prior bake-offs: temp 0.8, seeds
1234/5678 (one blind resample on failure), grammar JSON, max_tokens 192,
thinking off (reasoning_effort none + enable_thinking false), scored on
608 visible + 512 private probes vs night.dll. Calibration passed before
the run: GLM f03 reference body ve=0/he=0 pass, b=b^1 mutant ve=600/he=512
fail. Arms interleaved per case (A then B). Scorer/runner freshly written
from the protocol text (prior harness code read as text only after an
execution-risk flag, same as the GLM/Flash-Next runs); interpreter matches
bytecode3 emit semantics.

Arm A (control): current lean SYS from harness/prompt.py, unchanged.
Arm B (treatment): SYS plus exactly this addition (~90 prompt tokens,
measured +83..+96 prompt tokens/attempt vs control):

> Before writing: inventory every constant, guard, and assignment
> destination in order. Copy constants and branch conditions verbatim;
> never invent or simplify them. Each computed value goes to the exact
> field the original writes (a or b); s/t only for true temporaries.
> Preserve old a/b until last use; check b==0 and b==1 paths separately,
> including paths that leave a unchanged. Mind wrap, signedness, shifts,
> and mask widths.

## Result

| Case | A control | A tokens | B treatment | B tokens |
|---|---|---|---|---|
| f04 | fail (ve 1→600) | 1,381 | **pass first-shot** | 771 |
| f05 | pass retry | 1,280 | pass retry | 1,471 |
| f06 | fail (ve 339→599) | 1,253 | fail (ve 339→339) | 1,424 |
| f08 | fail (ve 508→302) | 1,415 | fail (ve 598→338) | 1,594 |
| f09 | fail (ve 274→300) | 1,305 | **pass first-shot** | 771 |
| f10 | pass retry | 1,296 | fail (ve 299→1) | 1,478 |
| f13 | **pass first-shot** | 727 | fail (ve 340→340) | 1,625 |
| f14 | **pass first-shot** | 697 | fail (ve 317→317) | 1,576 |
| **Total** | **4/8 blind, 2/8 first** | **9,354 tok, 5.1s** | **3/8 blind, 2/8 first** | **10,710 tok, 4.7s** |

Cost beside score: treatment cost +1,356 tokens (+14.5%) for -1 case.
Wall time is noise at this scale (Basalt decode dominates, ~0.2-0.5s/attempt).

Per-case flips cancel: B rescued f04+f09 first-shot (both destination/
guard-flavored, exactly what the addition targets) and lost f13+f14
first-shot passes that A had, plus f10's retry pass. No case changed
first-shot count overall (2/8 both arms).

## Caveats — what this can and cannot show

- n=8 hardest cases, 2 seeds: this cannot establish a small effect in
  either direction. A ±1-2 case swing is well within run noise.
- Run-to-run variance is visibly large: control scored 4/8 on this subset
  where the earlier Le-Labs run passed only 2 of these same 8 cases
  (f05, f10) under nominally identical protocol. Basalt sampling is not
  perfectly seed-deterministic, so single-run deltas are weak evidence.
- Consistent with prior findings: extra scaffolding hurt Nano (raw 10/12
  > lean harness 8/12), and Basalt grammar+thinking-off depresses absolute
  scores (Le-Labs 4/12, stock 2/12 earlier) — only the within-test A/B
  delta is valid, and it is negative-but-noise.
- The treatment's +90 tokens/attempt is a real, certain cost (~+14% here,
  mostly because passing first-shot is what saves tokens); the benefit is
  unproven. On the overnight runner that cost compounds across thousands
  of calls.

## Verdict: reject for the runner prompt (for now)

Do not adopt the addition into the production runner prompt on this
evidence: no score gain, certain token cost, and the direction matches
the Nano scaffolding result. This is not proof the rules are useless —
they remain in the Qwen Code skills where context is cheaper and the
model can actually deliberate — but as blind-prompt scaffolding for a
thinking-off grammar-constrained translator, they did not pay.

For a stronger read before closing it: full 12 cases x both arms
x 2 seed-pairs (4 seeds/case/arm) would still only resolve a large effect;
a cheaper decisive variant is testing the addition only on retry with
the first attempt's ve/he witness class named (diagnosis-before-rewrite),
which this blind protocol does not exercise.

Raw data: data/qwen4-aas-lean-ab-hardest-2026-12-23.json (+ .jsonl).
PC logs: local run logs (not included).
Runner: a fresh test-only runner; production runner untouched.
