# Mistral 5 Nano — four-arm test 2026-12-23

Model: Nu0p/NemoChonk-Nano-95B-A7B-Preview GGUF variant, native MXFP4
59.90GB, SHA256 verified. Runtime: llama.cpp b13656 side-by-side (mainline NemoChonk support merged
2026-12-17; PC build 13370 predated it, left untouched).
Key flag: `--cpu-moe --moe-cache-fit -fitt 256` (19.6 tok/s decode vs
3.6 with fixed 8GiB cache). Reasoning effort low; `none` = HTTP 500.
A separate local row additionally needed `--reasoning-budget 512` (unbounded reasoning
ate the whole 5000-token cap, empty content).

## Revbench f03-f14 (608 visible + 512 private, temp 0.8, seeds 1234/5678)

| Arm | Blind | First-shot | Tokens | Wall |
|---|---|---|---|---|
| 1 RAW minimal prompt | 10/12 | 6/12 | 10,007 | 117s |
| 2 Existing lean harness | 8/12 | 5/12 | 11,661 | 127s |
| 3 Stolen Harness² ideas | 9/12 | 5/12 | 23,413 | 239s |
| 4 Harness² itself | blocked | — | — | — |

Comparison: GLM Q4 10/12 (9 first, 932s), Qwen4 8/12, Flash-Next 7/12
(4 first, 177s), Gemma 7/12, Devstral 6/12.

Arm 3 stolen/adapted: contrastive probe (3 prompt variants on failure,
compose winner), lesson ledger (lesson admitted only when a variant pass
verifies it), reflection between cases carrying verified lessons forward.
Effect: +1 case over arm 2 (f04, f07 rescued by variants; lessons admitted
destination-discipline, guard-fidelity) at 2x tokens/wall; f13/f14 lost
despite lessons. Extra attempts, not clearly better harnessing, explain
most of the gain. Raw prompt beating lean harness suggests the lean
system prompt's extra scaffolding hurts Nano (or n=12 noise).

Arm 4 blocked: cloned google-research/harness2 failed an execution-risk
check, so its code was read as text only, not run. Text evidence: setup
requires Vertex AI project/model IDs + gcloud auth; benchmarks are
JobBench/LAB/WorkBuddy only; executors OpenCode/Codex with Vertex
provider/model config. No documented local OpenAI-compatible endpoint
path. Not attempted with cloud credentials.

## Verdict

Nano raw ties GLM Q4's 10/12 at ~8x the speed and beats Qwen4/Flash-Next
on this sample (n=12, first-shot 6 vs GLM 9 — GLM still better first
drafts). 19.6 tok/s, 5.9k preflight 10.4s. Best large-model candidate yet for supervised hard cases in this sample; overnight proven-rows/hour remains unproven.

