"""Offline replay: would regressing candidates have led anywhere?

Pool = the first three blind samples (k3) of every 2026-12-19 study case that
k3 left unsolved, for Qwen4 and Gemma. That is the honest pool: in a live arm
you would not also own the k4/k8 samples you chose not to buy. The actual
later blind samples are reported beside the result as the control that really
happened, with their token cost.

Selection and search see visible probes only. Private probes run once, after
a child passes visible, exactly as study.py locks before scoring. The
reference body is used only to compute expected probe outputs -- the same
oracle the DLL provided live -- never for features or selection.

Interpreter check first: every replayed candidate's visible error count must
equal the `bad` the Rust path logged, or the replay stops.
"""
import json, pathlib, sys, collections, time
sys.path.insert(0, str(pathlib.Path(__file__).parent))
import basin
from fixtures import solution
import random

def inputs(job, private):
    # Copied from probes.inputs so replay needs no DLL or broker.
    rng = random.Random((91933 if private else 71290) + int(job[1:]))
    def val(): return rng.getrandbits(32)
    if not private:
        return [(val(), m, bytes([x])) for x in range(256) for m in [0, 1]] + \
               [(val(), i % 2, rng.randbytes(i % 13)) for i in range(96)]
    out = []
    for i in range(512):
        xs = bytearray(rng.randbytes(rng.randrange(3, 41)))
        if i < 256: xs[0] = i
        if i % 5 == 0: xs[-1] = 0
        out.append((val(), i % 2, bytes(xs)))
    return out

def expected(job, probes):
    tree = basin.parse(solution(int(job[1:])))
    return [basin.run(tree, a, b, xs) for a, b, xs in probes]

ROOT = pathlib.Path(__file__).parent / 'live/study'
CAP = int(sys.argv[1]) if len(sys.argv) > 1 else 400

def main():
    results, checked = [], 0
    for model in ('qwen4a3b', 'gemma4'):
        rows = []
        for ph in ('rank', 'sample'):
            rows += [json.loads(l) for l in (ROOT / f'{ph}-{model}/ledger.jsonl').read_text().splitlines()]
        by = collections.defaultdict(list)
        for r in rows:
            if r.get('event') == 'sample': by[r['target']].append(r)
        for job, rs in sorted(by.items()):
            rs = sorted(rs, key=lambda r: r['n'])
            probes = inputs(job, False); exp = expected(job, probes)
            recs = []
            for r in rs:
                if not r['body']: continue
                rec = basin.candidate_record(r['id'][:8], r['body'], probes, exp,
                                             n=r['n'], tokens=r['tokens'], sec=r['sec'])
                assert rec['errors'] == r['bad'], (model, job, r['n'], rec['errors'], r['bad'])
                checked += 1; recs.append(rec)
            pool = [r for r in recs if r['n'] < 3]
            if not pool or min(r['errors'] for r in pool) == 0: continue
            later = [r for r in rs if r['n'] >= 3]
            kept = basin.retain([dict(r) for r in pool])
            t = time.time()
            children, evals = basin.recombine(kept, probes, exp, cap=CAP)
            secs = time.time() - t
            passing = [c for c in children if c['errors'] == 0]
            private = None
            if passing:
                hp = inputs(job, True); he = expected(job, hp)
                private = basin.evaluate(basin.parse(passing[0]['body']), hp, he)['errors']
            best_child = min(children, key=lambda c: c['errors']) if children else None
            results.append(dict(
                model=model, job=job,
                pool=[dict(n=r['n'], errors=r['errors'], a=r['a_errors'], b=r['b_errors'],
                           **{k: r.get(k) for k in ('class','unique_probes','field_win','delta')},
                           basin=r['features']['basin']) for r in basin.classify([dict(x) for x in pool])],
                retained=len(kept), evaluations=evals, seconds=round(secs, 2),
                best_child_errors=best_child['errors'] if best_child else None,
                best_child_from_regression=best_child['from_regression'] if best_child else None,
                solved_visible=bool(passing), private_errors=private,
                edits=passing[0]['edits'] if passing else None,
                from_regression=passing[0]['from_regression'] if passing else None,
                blind_later_samples=len(later),
                blind_later_solved=any(r['bad'] == 0 for r in later),
                blind_later_tokens=sum(r['tokens'] for r in later),
                blind_later_seconds=round(sum(r['sec'] for r in later), 1)))
            r = results[-1]
            print(f"{model} {job}: pool errors {[p['errors'] for p in r['pool']]} "
                  f"classes {[p['class'] for p in r['pool']]} unique {[p['unique_probes'] for p in r['pool']]} | "
                  f"{evals} evals {secs:.1f}s best child {r['best_child_errors']} "
                  f"solved={r['solved_visible']} private={private} edits={r['edits']} "
                  f"regression_parent={r['from_regression']} | blind later "
                  f"{r['blind_later_samples']} samples solved={r['blind_later_solved']} "
                  f"{r['blind_later_tokens']} tok")
    out = pathlib.Path(__file__).parent / 'basin-replay.json'
    out.write_text(json.dumps(dict(cap=CAP, interpreter_checked=checked, results=results), indent=1))
    print(f"\ninterpreter agreed with the logged Rust score on {checked} candidates")
    print(f"cases {len(results)}  recombination solved {sum(r['solved_visible'] and r['private_errors']==0 for r in results)}"
          f"  blind later samples solved {sum(r['blind_later_solved'] for r in results)}")
    print(f"total evaluations {sum(r['evaluations'] for r in results)}  "
          f"blind later tokens {sum(r['blind_later_tokens'] for r in results)}")

if __name__ == '__main__':
    main()
