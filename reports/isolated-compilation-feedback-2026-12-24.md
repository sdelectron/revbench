# Isolated compilation for actionable checker feedback — 2026-12-24

## Summary

A dependency-limited isolated compilation prototype reduced the time to
compile archived model edits and obtain an actionable checker diagnosis from
minutes to seconds in a narrow feedback experiment.

This is feedback infrastructure only. It does not replace final Cargo
compilation, independent checker proof, mutation testing, or any existing
proof requirement.

## Measurements

Seven archived compiling edits were replayed on a shared Windows host.

| Work | Median | Worst |
|---|---:|---:|
| Previous release build | 397.79 s | 402.03 s |
| Isolated compilation | 1.28 s | 1.32 s |
| Compilation through actionable feedback diagnosis | 3.39 s | 3.46 s |

Earlier and later measurements experienced different contention, so a
controlled speedup ratio is deliberately withheld. These numbers show that
seconds-level feedback is feasible in the tested scope; they are not a fleet
throughput estimate.

## Method

The prototype compiles a dependency-limited runner from original source with
a pinned Rust compiler. Removing unreachable dependencies from the feedback
binary avoids rebuilding a large library and example dispatcher for every
candidate edit.

The current scope is deliberately narrow: two tested function addresses,
manual source-range selection, and archived edits. Generalization to other
functions, dependency shapes, inline callees, hosts, and inputs remains
unproven. Unsupported edits or isolated-compile failures require full Cargo
confirmation.

## Correctness checks

- 16,000 runner responses across 80 chunks matched Cargo exactly.
- Checker results matched for both tested addresses, including secondary
  seed groups.
- All seven historical seed-1 logs reproduced.
- The original compiler failure reproduced.
- All eight safety controls passed.

No mutation or survivor comparison with the isolated probe is authorized by
this design. Final Cargo compilation and independent proof requirements remain
unchanged.

## Why this matters for Revbench

Revbench measures whether AI coding models can produce behaviorally correct
translations under held-out differential probes. Fast, exact feedback changes
the economics of that measurement: more candidate edits can be diagnosed,
more failure modes can be mined, and maintainers can distinguish compile
errors, first divergences, and proof failures without waiting for a full
release build on every iteration.

The next step is a reviewed pilot for automatic dependency discovery with
full-build cross-checks, rejection of unsupported edits, preservation of
full-build diagnostics, and a hard stop on any difference.
