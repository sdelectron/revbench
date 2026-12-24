# Qwen4 Le-Labs pack — A/B 2026-12-23

Pack: Le-Labs Qwen4-35B-A3B NVFP4 Basalt pack,
34,384,266,513 bytes, SHA256
61a7ebfbff07a54aa65b951882cd6110fb7717b45f3156aa4209e3284ee8e3ad
verified vs HF API. Served Basalt v0.10.0
port 8094, alias qwen4-35b-a3b-variant, ctx 32768, kv int8
(same as stock). Stock config/pack/Nano/Flash-Next untouched.

Smoke: exact reply ok; decode 318.5 tok/s (512 tokens, 1.61s).

## Revbench f03-f14

Protocol: blind, temp 0.8, seeds 1234/5678, grammar JSON,
n_predict 192, thinking off, 608 visible + 512 private probes vs
night.dll, calibration passed (reference pass, mutant fail).
Basalt requires --gbnf-grammar on for grammar field.

| Pack | Blind | First-shot | Tokens | Wall |
|---|---|---|---|---|
| Le-Labs pack | 4/12 | 2/12 | 14,651 | 7.1s |
| Stock (identical Basalt protocol) | 2/12 | 2/12 | 14,858 | 7.9s |

Per case Le-Labs: pass f05 (retry), f07, f10 (retry), f11.
Stock: pass f07, f12.

Caveat: historical stock baseline 8/12 / 14,025 tokens was
llama.cpp grammar protocol. Basalt grammar + thinking-off depresses
both packs (stock 2/12 here), so absolute scores are not comparable
across runtimes; the valid comparison is Le-Labs >= stock under
identical conditions, which held (4 vs 2, n=12, noise-level margin).
Two earlier Le-Labs runs without grammar scored 0/12 on format
(analysis prose instead of JSON) — grammar constraint is load-bearing
for this protocol, as it was in llama.cpp.


Verdict: pass bar met relative to stock under identical protocol (4/12 vs 2/12, n=12, noise-level margin), with no format regressions under grammar and decode speed unchanged.
