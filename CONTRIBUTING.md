# Contributing to Revbench

Revbench measures whether local coding models can translate decompiled
functions into behaviorally correct Rust. Contributions should make the
measurement more reproducible, broader, or harder to overclaim.

## Ground rules

- Synthetic and permissively licensed targets only.
- No proprietary code, game code, decompiled third-party code, credentials,
  or model weights.
- Held-out probes decide scores. Do not tune prompts or harnesses against
  held-out cases and then report the result as held-out.
- Report cost beside score: tokens, wall time, runtime, quantization, seeds,
  temperature, context, and hardware when known.
- State uncertainty plainly. Small samples do not establish rankings.
- Raw ledgers should accompany summary claims whenever possible.

## Before opening a pull request

Run:

```sh
python3 analysis/analyze_pairs.py
python3 -m py_compile analysis/analyze_pairs.py harness/*.py
git diff --check
```

If you add a report, include the protocol, model/runtime details, raw data
path, failures, and caveats. If a number cannot be recomputed from committed
data, say why.

## Maintainer

Maintained by sdelectron. Revbench is an emerging project; issues and pull
requests that improve reproducibility are especially welcome.
