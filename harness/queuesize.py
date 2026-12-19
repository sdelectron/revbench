"""Windowed queue-sizing preflight check for Revbench runs.

Estimates calls/tokens/wall-seconds per case from recent ledgers using a
trailing window (skipping the first batch when multiple batches exist) so
caps and wall-clock budgets are calibrated before arming a queue.
"""
from datetime import datetime
from pathlib import Path
import json, statistics, sys


def _parse_ts(s):
    return datetime.fromisoformat(s).timestamp()


def _load_jsonl(path):
    if not path.exists():
        return []
    out = []
    for line in path.read_text().splitlines():
        line = line.strip()
        if line:
            out.append(json.loads(line))
    return out


def collect_cases(run_dir):
    """Collect ordered terminal case records across batch subdirs of run_dir."""
    run_dir = Path(run_dir)
    if not run_dir.exists():
        return [], []
    # Find batch dirs sorted numerically when possible
    batch_dirs = []
    for p in run_dir.iterdir():
        if p.is_dir() and (p / 'ledger.jsonl').exists():
            key = (0, int(p.name)) if p.name.isdigit() else (1, p.name)
            batch_dirs.append((key, p))
    batch_dirs.sort(key=lambda kv: kv[0])

    cases = []
    batches = []
    for _, bdir in batch_dirs:
        rows = _load_jsonl(bdir / 'ledger.jsonl')
        samples_by_target = {}
        terms = []
        for r in rows:
            ev = r.get('event')
            if ev == 'sample':
                samples_by_target[r['target']] = samples_by_target.get(r['target'], 0) + 1
            elif ev == 'terminal':
                t_sec = _parse_ts(r['time'])
                c_calls = samples_by_target.get(r['target'], 1)
                terms.append(dict(
                    batch=bdir.name,
                    target=r['target'],
                    ts=t_sec,
                    tokens=r['tokens'],
                    calls=c_calls,
                    sample_sec=r.get('seconds', 0.0),
                    passed=bool(r.get('passed')),
                ))
        if not terms:
            continue
        # Measure wall-clock span of the batch from first ledger event to last terminal
        first_ts = _parse_ts(rows[0]['time'])
        last_ts = terms[-1]['ts']
        span = max(last_ts - first_ts, sum(x['sample_sec'] for x in terms))
        batches.append(dict(
            batch=bdir.name,
            cases=len(terms),
            tokens=sum(x['tokens'] for x in terms),
            calls=sum(x['calls'] for x in terms),
            wall_sec=round(span, 2),
            sec_per_case=round(span / len(terms), 2),
            tokens_per_case=round(sum(x['tokens'] for x in terms) / len(terms), 1),
            calls_per_case=round(sum(x['calls'] for x in terms) / len(terms), 3),
        ))
        cases.extend(terms)
    return cases, batches


def _window_stats(cases, batches):
    """Compute trailing-window rates, skipping the first batch when >=2 batches exist."""
    if not cases:
        return None
    if len(batches) >= 2:
        # Skip the first batch (often faster / warmup) and use all subsequent batches
        first_name = batches[0]['batch']
        win_batches = batches[1:]
        win_cases = [c for c in cases if c['batch'] != first_name]
        window_desc = f'batches after {first_name} ({len(win_cases)} cases across {len(win_batches)} batch(es))'
    elif len(cases) >= 20:
        cut = len(cases) // 3
        win_cases = cases[cut:]
        win_batches = None
        window_desc = f'trailing {len(win_cases)}/{len(cases)} cases (skipped initial {cut})'
    else:
        win_cases = cases
        win_batches = batches
        window_desc = f'all {len(cases)} cases (too few to skip warmup)'

    n = len(win_cases)
    tok = sum(c['tokens'] for c in win_cases)
    calls = sum(c['calls'] for c in win_cases)

    if win_batches:
        wall = sum(b['wall_sec'] for b in win_batches)
    else:
        # Inter-case wall deltas, capping idle gaps at 600s so pauses don't skew rate
        deltas = [min(max(b['ts'] - a['ts'], 0.0), 600.0) for a, b in zip(win_cases, win_cases[1:])]
        avg_d = statistics.mean(deltas) if deltas else statistics.mean(c['sample_sec'] for c in win_cases)
        wall = sum(deltas) + avg_d

    return dict(
        window=window_desc,
        cases=n,
        tokens_per_case=round(tok / n, 1),
        calls_per_case=round(calls / n, 3),
        wall_sec_per_case=round(wall / n, 2),
        tokens_per_call=round(tok / calls, 1) if calls else None,
        calls_per_hour=round(calls / (wall / 3600.0), 1) if wall > 0 else None,
        cases_per_hour=round(n / (wall / 3600.0), 1) if wall > 0 else None,
    )


def estimate(run_dir, caps):
    """Project cap exhaustion times and flag cap vs wall-clock disagreements.

    caps: (token_cap, call_cap, wall_sec_cap)
    """
    token_cap, call_cap, wall_cap = caps
    cases, batches = collect_cases(run_dir)
    if not cases:
        return dict(
            calibrated=False,
            source=str(run_dir),
            caps=list(caps),
            warnings=['no recent ledger cases found; cannot calibrate caps before arming'],
        )
    win = _window_stats(cases, batches)
    first_b = batches[0] if batches else None

    cases_by_tok = token_cap / win['tokens_per_case'] if win['tokens_per_case'] > 0 else float('inf')
    cases_by_call = call_cap / win['calls_per_case'] if win['calls_per_case'] > 0 else float('inf')
    cases_by_wall = wall_cap / win['wall_sec_per_case'] if win['wall_sec_per_case'] > 0 else float('inf')

    sec_to_tok = cases_by_tok * win['wall_sec_per_case']
    sec_to_call = cases_by_call * win['wall_sec_per_case']
    limits = [('tokens', sec_to_tok), ('calls', sec_to_call), ('wall_clock', float(wall_cap))]
    binding_name, binding_sec = min(limits, key=lambda kv: kv[1])
    projected_cases = int(min(cases_by_tok, cases_by_call, cases_by_wall))

    warnings = []
    if binding_name != 'wall_clock' and binding_sec < 0.60 * wall_cap:
        warnings.append(
            f'UNDERSIZED CAPS: {binding_name} cap projects to exhaust in '
            f'{binding_sec / 60:.0f}m ({binding_sec / 3600:.2f}h), well short of '
            f'wall-clock cap {wall_cap / 60:.0f}m ({wall_cap / 3600:.2f}h).'
        )
    if min(sec_to_tok, sec_to_call) > 1.50 * wall_cap:
        warnings.append(
            f'OVERSIZED CAPS: wall-clock cap ({wall_cap / 60:.0f}m) will stop the run '
            f'long before token ({sec_to_tok / 60:.0f}m) or call ({sec_to_call / 60:.0f}m) caps bind.'
        )
    if first_b and len(batches) >= 2 and first_b['sec_per_case'] > 0:
        drift = win['wall_sec_per_case'] / first_b['sec_per_case']
        if drift > 1.5 or drift < 0.67:
            warnings.append(
                f'RATE DRIFT: trailing window ({win["wall_sec_per_case"]:.1f}s/case) differs '
                f'{drift:.2f}x from first batch ({first_b["sec_per_case"]:.1f}s/case); '
                f'first-batch extrapolation would mislead.'
            )

    return dict(
        calibrated=True,
        source=str(run_dir),
        caps=dict(tokens=token_cap, calls=call_cap, wall_sec=wall_cap),
        batches=batches,
        windowed_rate=win,
        projected=dict(
            binding_cap=binding_name,
            binding_minutes=round(binding_sec / 60.0, 1),
            tokens_exhaust_minutes=round(sec_to_tok / 60.0, 1),
            calls_exhaust_minutes=round(sec_to_call / 60.0, 1),
            wall_cap_minutes=round(wall_cap / 60.0, 1),
            projected_cases=projected_cases,
        ),
        warnings=warnings,
    )


def format_summary(res):
    if not res.get('calibrated'):
        return 'Queue-sizing preflight: ' + '; '.join(res.get('warnings', ['uncalibrated']))
    w = res['windowed_rate']
    p = res['projected']
    lines = [
        f'Queue-sizing preflight ({res["source"]}):',
        f'  Window: {w["window"]}',
        f'  Rate:   {w["tokens_per_case"]} tok/case, {w["calls_per_case"]} calls/case, '
        f'{w["wall_sec_per_case"]}s/case (~{w["cases_per_hour"]} cases/h, ~{w["calls_per_hour"]} calls/h)',
        f'  Caps:   tokens->{p["tokens_exhaust_minutes"]}m, calls->{p["calls_exhaust_minutes"]}m, '
        f'wall->{p["wall_cap_minutes"]}m | binding={p["binding_cap"]} (~{p["projected_cases"]} cases)',
    ]
    if res['warnings']:
        for warn in res['warnings']:
            lines.append('  WARNING: ' + warn)
    else:
        lines.append('  OK: caps and wall-clock are aligned within tolerance.')
    return '\n'.join(lines)


if __name__ == '__main__':
    args = sys.argv[1:]
    src = Path(args[0]) if len(args) > 0 else Path('live/night')
    tok = int(args[1]) if len(args) > 1 else 500000
    calls = int(args[2]) if len(args) > 2 else 800
    wall = int(args[3]) if len(args) > 3 else 14400
    res = estimate(src, (tok, calls, wall))
    print(format_summary(res))
    if '--json' in args:
        print(json.dumps(res, indent=2))
