# GLM-5.3-Flash Q4 — Revbench bake-off blind arm, 2026-12-22

Model: GLM-5.3-Flash (mrfakename Lucid rank-2 variant), UD-Q4_K_XL GGUF,
llama.cpp build 13370, RTX 5080, experts SSD-streamed (mmap, --cpu-moe,
3.5 GiB GPU expert cache), ctx 32768. Thinking off
(chat_template_kwargs enable_thinking=false), grammar-constrained JSON
(cell-first), n_predict 192 — same request shape as the Dec 19 bake-off.

Protocol: identical blind arm on identical cases f03–f14 (original Ghidra
texts from the PC harness build dir): temp 0.8 seed 1234, one blind resample
seed 5678 on failure, no witnesses. Scored on visible probes (608) +
private probes (512) against the original night.dll truth.

## Result: 10/12 blind (9/12 first shot)

| Case | First | Blind | Tokens | Sec |
|---|---|---|---|---|
| f03 | pass | pass | 590 | 68.7 |
| f04 | pass | pass | 613 | 60.9 |
| f05 | fail | fail | 1170 | 121.2 |
| f06 | fail | pass (retry) | 1143 | 128.7 |
| f07 | pass | pass | 543 | 56.0 |
| f08 | pass | pass | 632 | 61.5 |
| f09 | pass | pass | 605 | 56.7 |
| f10 | fail | fail | 1175 | 120.0 |
| f11 | pass | pass | 619 | 62.4 |
| f12 | pass | pass | 574 | 54.5 |
| f13 | pass | pass | 655 | 73.5 |
| f14 | pass | pass | 639 | 67.8 |

Total (protocol attempts only): 8,958 tokens, 931.9 s (~15.5 min).
Per attempt ~55–73 s, mostly decode at ~1.6 tok/s.

## Comparison (same cases, same arm, Dec 19 bake-off)

| Model | Blind | Tokens |
|---|---|---|
| GLM-5.3-Flash Q4 (this run) | **10/12** | 8,958 |
| Qwen4-35B-A3B | 8/12 | 14,025 |
| Gemma 4 26B-A4B | 7/12 | 13,184 |
| Devstral Small 2 | 6/12 | 13,095 |

n=12 is a small sample; this does not establish a population ranking.
GLM was also ~30x slower in wall-clock than Qwen4's bake-off run.

## Failures

- f05 (both attempts, ve 192/608): dropped the `b = x & 1` state assignment
  in the b==0 branch (computed it into scratch `s`, never wrote `b`).
  Assignment-structure / state-tracking miss.
- f10 (both attempts, ve 2/608, he 54/512): wrote the mode result to
  scratch `t` instead of field `b` — destination confusion, near miss.
- f06 first attempt (ve 3): applied `a*3+x` on the x==0 path where the
  original leaves `a` unchanged; blind resample fixed it.

Confidence was 0.95–0.99 on every attempt, pass or fail. Decoration,
as established.

## Method note

The cloned public harness was flagged by an execution-risk check, so its
code was read as text only; the runner/checker were reimplemented from the
protocol text and calibrated (reference bodies pass, mutants rejected).
An initial grading bug used the wrong template family's reference bodies;
all recorded bodies were regraded against the original night.dll, and the
table above is the regraded result. Extra second samples recorded for
already-passing cases are excluded from score and cost above.
Raw data: `data/glm-5.3-flash-q4-bakeoff-2026-12-22.jsonl` (attempts),
`data/glm-5.3-flash-q4-bakeoff-2026-12-22.json` (regraded).
