# Revbench roadmap

Revbench is an emerging benchmark for local-model decompile-to-Rust
correctness. The roadmap is ordered by trust first, scale second.

## Near term

- Version the benchmark protocol so scores name the exact case set, probe
  split, prompt shape, and scoring rule they used.
- Expand held-out coverage with whole-template splits, not just more constant
  sets from the same templates.
- Harden CI: recompute public summaries, compile-check harness code, validate
  report/data links, and reject accidental secrets or local paths.
- Package a first tagged release with changelog and reproduction notes.
- Add contributor templates for new model reports and harness changes.

## Medium term

- Add more permissively licensed target programs that can be compiled locally.
- Publish failure taxonomy summaries from verified pairs without exposing
  held-out cases.
- Compare repair strategies under identical budgets: blind resampling,
  witness-guided repair, contrastive variants, and lesson ledgers.
- Track cost-normalized results: proven cases per token, per minute, and per
  dollar where pricing is known.

## Non-goals

- No proprietary or game-code targets.
- No leaderboard claims from tiny samples.
- No training on held-out or confirmation splits.
- No model weights in the repository.
