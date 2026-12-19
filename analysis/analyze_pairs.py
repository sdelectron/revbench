#!/usr/bin/env python3
"""Recompute every headline number in REPORT-2026-12-19-mining.md from raw ledgers.

Usage: python3 analysis/analyze_pairs.py [data-dir]
Failure-class tags are transparent lexical heuristics (overlapping, not a
semantic ground truth): they compare the rejected first-shot body against the
verified accepted body.
"""
import collections, json, re, sys
from pathlib import Path

data = Path(sys.argv[1] if len(sys.argv) > 1 else Path(__file__).parent.parent / "data")
pairs = [json.loads(l) for l in (data / "pairs.jsonl").read_text().splitlines() if l.strip()]
ledger = [json.loads(l) for l in (data / "ledger.jsonl").read_text().splitlines() if l.strip()]
end = [r for r in ledger if r["event"] == "end"][0]

def constants(body):
    c = collections.Counter()
    for tok in re.findall(r"0x[0-9a-fA-F]+|\b\d+\b", body):
        c[int(tok, 0)] += 1
    return c

def tags(r):
    rej, acc = r["rejected"], r["accepted"]
    t = []
    if constants(rej) != constants(acc): t.append("constant-set-diff")
    if rej.count("if") != acc.count("if"): t.append("guard-count-diff")
    if ("b=" in rej) != ("b=" in acc) or ("t=" in rej) != ("t=" in acc): t.append("b/t-assign-diff")
    for op in [">>", "<<", "^", "&", "|", "*", "+", "-", "==", "!=", "<=", ">=", "<", ">"]:
        if rej.count(op) != acc.count(op): t.append(f"op-count-diff:{op}")
    return t

den = collections.Counter(i % 16 for i in range(1000, 1000 + end["completed"]))
num = collections.Counter(r["family"] for r in pairs)
out = {
    "completed": end["completed"], "calls": end["calls"], "charged_tokens": end["charged"],
    "caps": end["caps"], "state": end["state"],
    "verified_pairs": len(pairs),
    "labels": dict(collections.Counter(r["label"] for r in pairs)),
    "pairs_per_completed_case": round(len(pairs) / end["completed"], 4),
    "tokens_per_pair": round(end["charged"] / len(pairs), 1),
    "calls_per_pair": round(end["calls"] / len(pairs), 3),
    "per_family": {str(f): {"cases": den[f], "pairs": num[f],
                            "rate": round(num[f] / den[f], 3) if den[f] else None}
                   for f in range(16)},
    "witness_diff_fields": {str(k): v for k, v in collections.Counter(
        tuple(i for i in range(2) if r["witness"]["expected"][i] != r["witness"]["actual"][i])
        for r in pairs).items()},
    "failure_class_tags_overlapping": dict(collections.Counter(
        t for r in pairs for t in tags(r)).most_common()),
    "unique_source_sha": len({r["source_sha"] for r in pairs}),
    "checked_per_pair": sorted({r["checked"] for r in pairs}),
}
print(json.dumps(out, indent=2))
