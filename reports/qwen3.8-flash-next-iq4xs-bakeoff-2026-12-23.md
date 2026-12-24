# Qwen3.8-Flash-Next UD-IQ4_XS — Revbench bake-off blind arm, 2026-12-23

Model: Qwen3.8-Flash-Next (SC117 variant based on Unsloth UD quant), UD-IQ4_XS GGUF, llama.cpp build 13370,
RTX 5080 16GB / 32GB RAM, experts + PLE n-gram table SSD-streamed (mmap,
--cpu-moe, 8 GiB GPU expert cache), ctx 32768, port 8096. Thinking off
(chat_template_kwargs enable_thinking=false), grammar-constrained JSON
(cell-first), n_predict 192.

Protocol: identical blind arm on identical cases f03–f14 (original Ghidra
texts + night.dll from the local harness build directory): temp 0.8
seed 1234, one blind resample seed 5678 on failure, no witnesses. Scored
on visible probes (608) + private probes (512) against night.dll truth.
Scorer reimplemented from protocol text (interpreter matching bytecode3
emit semantics); calibration: GLM's f03 passing body scored ve=0/he=0,
its b=b^1 mutant ve=600/he=512.

## Result: 7/12 blind (4/12 first shot)

| Case | First | Blind | Tokens | Sec |
|---|---|---|---|---|
| f03 | pass | pass | 634 | 11.5 |
| f04 | fail | fail | 1350 | 18.0 |
| f05 | fail | fail | 1213 | 15.1 |
| f06 | fail | fail | 1219 | 17.2 |
| f07 | pass | pass | 593 | 8.5 |
| f08 | fail | fail | 1389 | 18.0 |
| f09 | pass | pass | 671 | 9.1 |
| f10 | fail | pass (retry) | 1254 | 16.0 |
| f11 | pass | pass | 686 | 9.4 |
| f12 | fail | pass (retry) | 1279 | 18.4 |
| f13 | fail | fail | 1399 | 18.1 |
| f14 | fail | pass (retry) | 1372 | 17.6 |

Total: 13,059 tokens, 177.2 s (~3.0 min). Per attempt ~7–12 s.

## Comparison (same cases, same arm)

| Model | Blind | First | Tokens | Wall |
|---|---|---|---|---|
| GLM-5.3-Flash Q4 | **10/12** | 9/12 | 8,958 | 931.9 s |
| Qwen4-35B-A3B | 8/12 | — | 14,025 | (Dec 19) |
| Qwen3.8-Flash-Next IQ4_XS (this run) | 7/12 | 4/12 | 13,059 | 177.2 s |
| Gemma 4 26B-A4B | 7/12 | — | 13,184 | (Dec 19) |
| Devstral Small 2 | 6/12 | — | 13,095 | (Dec 19) |

n=12 is a small sample; this does not establish a population ranking.
Flash-Next was ~5.3x faster in wall-clock than GLM Q4 on this protocol,
with materially weaker first-shot accuracy.

## Failures

- f04 (ve 598→214): scratch/destination confusion around the a^x vs a+2
  branch; retry closer but still wrong on b==0 path values.
- f05 (ve 575→336): first attempt collapsed to `a=a+x;` only; retry had
  the right skeleton but a-update signs/branches wrong.
- f06 (ve 339 both): a*3+x misapplied as a+x*3 / a+x+a*3 in b==0 branch —
  same family GLM missed first-shot then fixed; Flash-Next missed twice.
- f08 (ve 57→337): first attempt near miss (extra +1 / b threshold);
  retry regressed.
- f13 (ve 334→340): state/scratch handling around (x>>2&1) guard wrong
  both attempts.

Confidence was 0.95–0.99 on every attempt, pass or fail. Decoration.

Raw data: `data/qwen3.8-flash-next-iq4xs-bakeoff-2026-12-23.jsonl`
(attempts+outcomes), `...json` (attempt records). PC logs:
local run logs (not included).
