# Regressions as signal — what changed, what the replay said, what would prove it

*2026-12-19. Credit for the idea: a coupled-pins write-up from a separate
exact-match rewrite project — "best score != right basin," three coupled
pins that each regressed the score alone. No code or data from that project
is used here, only the search lesson.*

## The problem in our harness was worse than the analogy suggested

`study.py` logged one scalar per candidate — `bad`, the count of visible
probes where `[a,b]` differed — plus three witnesses, then selected
`min(rows, key=bad)` and forgot the rest. That scalar saturates. In the
2026-12-19 study, failing candidates sit between 300 and 600 of 608 probes,
so a candidate that's right about field `b` everywhere and wrong about field
`a` is indistinguishable from noise. The repair arm only ever saw the
incumbent. A coupled fix whose first half makes the scalar worse wasn't
unlikely in that design; it was unreachable.

## What's implemented

- **`basin.py`** — parser and interpreter for the bounded loop language,
  per-probe correctness masks, per-field errors, structural features and a
  basin signature (guard skeleton plus write order, constants excluded, since
  "right basin, wrong constant" is exactly the rescuable case).
- **Classification** — a candidate worse than the incumbent counts as
  `regressing_informative` when it's correct on probes the incumbent fails,
  beats it on one field, or carries guards/assignments it lacks. Only
  candidates dominated on all three get excluded from selection, and even
  those stay in the ledger.
- **Retention and pairing** — Pareto set over errors, field errors and unique
  coverage, plus the best candidate per basin. Pairs are ordered by union
  probe coverage, then structural distance, deterministically.
- **Coupled search** — statement transplants and guard swaps, then the best
  children crossed back against the originals so a second and third edit can
  accumulate. Children that regress but cover new probes stay in the beam
  instead of being sorted away. Hard evaluation cap, visible probes only,
  and every child records parents, edit count and whether a regressing
  candidate actually contributed.
- **`study.py`** now writes a `candidate` ledger row beside every `sample`
  row, so future runs accumulate basins whether or not anyone uses them.

## Replay: the honest answer is "once, and blind sampling was still better"

Pool: the first three blind samples of the ten cases k3 left unsolved
(Qwen4 3, Gemma 7). That's the pool you'd actually own if you spent the
budget here instead of on more samples. The interpreter agreed with the
logged Rust score on all 132 candidates first, or the replay would have
stopped.

| Budget | Recombination solved | Blind samples that actually followed |
|---|---|---|
| 400 checker evaluations/case | 0/10 | 3/10 (22,294 tokens total) |
| up to 5,000/case | 2/10, both clean on private probes | same 3/10 |

Both solves needed two coupled edits and both had a regressing parent on
paper — Qwen4 f12 at 505 evaluations, Gemma f06 at 1,086. Then I ran the
control that matters: the incumbent alone, allowed to transplant its own
parts. Gemma f06 still solved, and f30 and f21 reached exactly the same best
child (81 and 98 errors) without any other candidate. **Only Qwen4 f12
genuinely needed the regressing candidate** — the one scoring 313 against the
incumbent's 308, which happened to be correct on 35 probes the incumbent
failed. That's a real exhibit of the phenomenon, and it's one case in ten.

Three more findings worth keeping:

1. **Diversity is the binding constraint, not search.** Four of ten cases
   produced no pairs at all because Gemma returned the same body repeatedly
   or invalid output. Recombination can't cross a candidate with itself and
   learn much — the control proves it can, but only within one basin.
2. **Error counts collapsed without solving.** 329→81, 600→59, 318→98.
   Search moves candidates a long way and then stalls, which suggests the
   missing piece often isn't in any parent. That's the argument for pairing
   this with a model repair call seeded by two parents, rather than treating
   recombination as a standalone arm.
3. **Checker evaluations are a real currency.** 505 evaluations solved f12
   where 573 tokens of blind sampling also solved it. In the interpreter
   that's about five seconds; through the Rust compile path it would be far
   worse, so live search must screen in the interpreter and verify only the
   winner in Rust.

## Pre-fixed criteria for a live test

Written before any live run, so the result can't move them:

- **Cases:** fresh synthetic indices, never the confirmation split, at least
  30 cases that k3 blind sampling leaves unsolved. Fewer than that and we
  report counts without a verdict.
- **Arms, same k3 pool:** (A) one more blind sample; (B) recombination capped
  at 1,500 interpreter evaluations; (C) incumbent-only self-transplant at the
  same cap, because without C we can't attribute anything to regressions;
  (D) one model repair call given the incumbent *and* the most complementary
  regressing candidate, with their probe disagreement.
- **Success:** an arm earns its place only with net incremental solves over A
  at stated cost in both currencies — tokens and checker evaluations, plus
  wall-clock. B must also beat C, or "regressions" isn't the active
  ingredient and we say so.
- **Nulls that retire it:** B ≤ C retires the regression claim; B and D both
  ≤ A retires the whole direction for this corpus. Partial error reduction
  doesn't count as a win, since parity is the goal and 81 errors is still
  wrong.
- **Guards:** visible probes for all selection, private probes once after
  locking, Rust verification before any case is called solved, diversity
  logged per case (distinct basins in the pool) so a null can be read
  correctly.

## Next live test, when the GPU is free

Arm D is the one I'd actually bet on, because the replay says the missing
piece often isn't in the parents but the disagreement between them is
informative. A capped run — Qwen4, 36 fresh cases, k3 blind, then arms A–D
on whatever k3 leaves — fits in roughly the study's own footprint plus a few
minutes of interpreter time. It shouldn't run until mining finishes and the operator
says go, and the mined failure classes may argue for harder cases first,
since a corpus Qwen4 nearly saturates won't leave 30 unsolved cases to
measure on.
