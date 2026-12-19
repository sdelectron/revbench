"""Rebuild study stats from reservations, locks and selected terminals.

Includes paired exact McNemar tests on shared cases, Wilson 95% CIs,
per-template breakdowns with ceiling warnings, cost per solved case,
and sample-size-calibrated ranking verdicts.
"""
from broker import *
import collections, itertools, math

DEFAULT_MODELS = ('qwen4a3b', 'gemma4', 'gptoss20b')
V3_TEMPLATE_NAMES = {
    1: 'mod3_1_nested_mode',
    2: 'mod3_2_chained_eq',
    0: 'mod3_0_masked_accum',
}


def ratio(x, y):
    return round(x / y, 2) if y else None


def wilson_ci(k, n, z=1.96):
    if not n:
        return [0.0, 0.0]
    p = k / n
    d = 1.0 + z * z / n
    c = (p + z * z / (2.0 * n)) / d
    h = z * math.sqrt(p * (1.0 - p) / n + z * z / (4.0 * n * n)) / d
    return [round(max(0.0, c - h), 3), round(min(1.0, c + h), 3)]


def mcnemar_exact(b, c):
    """Exact two-sided McNemar test for discordant pairs (b, c)."""
    n = b + c
    if not n:
        return 1.0
    k = min(b, c)
    p = sum(math.comb(n, i) for i in range(k + 1)) / (2 ** n)
    return round(min(1.0, 2.0 * p), 4)


def load_template_map(root, explicit=None):
    if explicit is not None:
        return dict(explicit)
    manifest = root / 'manifest.json'
    if manifest.exists():
        data = json.loads(manifest.read_bytes())
        if isinstance(data, dict) and 'cases' in data:
            return {
                c['target']: str(c.get('template', c.get('family', 'unknown')))
                for c in data['cases']
                if 'target' in c
            }
    return {}


def template_of(target, tmap):
    if target in tmap:
        return tmap[target]
    return V3_TEMPLATE_NAMES[int(target[1:]) % 3]


def discover_models(root):
    found = list(DEFAULT_MODELS)
    if root.exists():
        for p in sorted(root.iterdir()):
            if not p.is_dir() or '-' not in p.name:
                continue
            phase, name = p.name.split('-', 1)
            if phase in ('dry', 'rank', 'sample', 'repair') and name not in found:
                found.append(name)
    return found


def template_breakdown(t, tmap):
    buckets = collections.defaultdict(lambda: [0, 0])
    for j, x in t.items():
        key = template_of(j, tmap)
        buckets[key][0] += int(bool(x['passed']))
        buckets[key][1] += 1
    out = {}
    warnings = []
    for key in sorted(buckets):
        solved, n = buckets[key]
        rate = round(solved / n, 3) if n else 0.0
        at_ceiling = (n >= 4 and solved >= n - 1) or (n >= 10 and rate >= 0.9)
        out[key] = dict(solved=solved, n=n, rate=rate, ceiling=at_ceiling)
        if at_ceiling:
            warnings.append(f'{key} at ceiling ({solved}/{n})')
    return out, warnings


def paired_comparisons(all_terms, answer, tmap):
    models = [m for m in answer if m not in ('paired', 'ranking') and m in all_terms]
    paired = {}
    for a, b in itertools.combinations(models, 2):
        key = f'{a}_vs_{b}'
        shared_arms = [
            arm for arm in ('k1', 'k3', 'k4', 'repair', 'k8')
            if arm in all_terms[a] and arm in all_terms[b]
        ]
        for arm in all_terms[a]:
            if arm in all_terms[b] and arm not in shared_arms:
                shared_arms.append(arm)
        arm_out = {}
        for arm in shared_arms:
            ta, tb = all_terms[a][arm], all_terms[b][arm]
            common = sorted(set(ta) & set(tb))
            if not common:
                continue
            a_only = [j for j in common if ta[j]['passed'] and not tb[j]['passed']]
            b_only = [j for j in common if tb[j]['passed'] and not ta[j]['passed']]
            both_pass = [j for j in common if ta[j]['passed'] and tb[j]['passed']]
            both_fail = [j for j in common if not ta[j]['passed'] and not tb[j]['passed']]
            p = mcnemar_exact(len(a_only), len(b_only))
            per_t = collections.defaultdict(lambda: [0, 0, 0])
            for j in common:
                tk = template_of(j, tmap)
                per_t[tk][0] += int(bool(ta[j]['passed']))
                per_t[tk][1] += int(bool(tb[j]['passed']))
                per_t[tk][2] += 1
            a_stat, b_stat = answer[a][arm], answer[b][arm]
            arm_out[arm] = dict(
                n=len(common),
                a_solved=sum(bool(ta[j]['passed']) for j in common),
                b_solved=sum(bool(tb[j]['passed']) for j in common),
                a_only=len(a_only),
                b_only=len(b_only),
                both_pass=len(both_pass),
                both_fail=both_fail,
                mcnemar_p=p,
                significant_05=p < 0.05,
                a_tokens_per_solve=a_stat['tokens_per_solve'],
                b_tokens_per_solve=b_stat['tokens_per_solve'],
                a_seconds_per_solve=a_stat['seconds_per_solve'],
                b_seconds_per_solve=b_stat['seconds_per_solve'],
                per_template={
                    k: dict(a_solved=v[0], b_solved=v[1], n=v[2], delta=v[0] - v[1])
                    for k, v in sorted(per_t.items())
                },
            )
        if arm_out:
            paired[key] = arm_out
    return paired


def build_ranking(answer, paired):
    models = [m for m in answer if m not in ('paired', 'ranking')]
    arms = []
    for m in models:
        for k, v in answer[m].items():
            if isinstance(v, dict) and 'solved' in v and k not in arms:
                arms.append(k)
    ranking = {}
    for arm in arms:
        contenders = [
            (m, answer[m][arm]) for m in models
            if arm in answer[m] and isinstance(answer[m][arm], dict)
        ]
        if len(contenders) < 2:
            continue
        contenders.sort(
            key=lambda kv: (
                -kv[1]['solved'],
                kv[1]['tokens_per_solve'] if kv[1]['tokens_per_solve'] is not None else math.inf,
                kv[1]['seconds_per_solve'] if kv[1]['seconds_per_solve'] is not None else math.inf,
            )
        )
        lead, runner = contenders[0][0], contenders[1][0]
        lead_s, run_s = contenders[0][1], contenders[1][1]
        pair_key = f'{lead}_vs_{runner}' if f'{lead}_vs_{runner}' in paired else f'{runner}_vs_{lead}'
        pair = paired.get(pair_key, {}).get(arm)
        p_val = pair['mcnemar_p'] if pair else None
        n_cases = pair['n'] if pair else lead_s['n']
        n_templates = len(lead_s.get('per_template', {}))
        ceiling_count = sum(1 for v in lead_s.get('per_template', {}).values() if v.get('ceiling'))
        statistically_separated = (
            p_val is not None and p_val < 0.05 and n_cases >= 30 and n_templates >= 10
        )
        caveats = []
        if p_val is not None and p_val >= 0.05:
            caveats.append(f'paired McNemar vs {runner} not significant (p={p_val:.3f})')
        if n_templates < 10:
            caveats.append(f'only {n_templates} template cluster(s); effective sample is small')
        if n_templates and ceiling_count * 2 >= n_templates:
            caveats.append(f'{ceiling_count}/{n_templates} template(s) at ceiling')
        if statistically_separated:
            verdict = (
                f'{lead} leads {runner} on {arm} ({lead_s["solved"]}/{lead_s["n"]} vs '
                f'{run_s["solved"]}/{run_s["n"]}, p={p_val:.4f} across {n_templates} templates).'
            )
        else:
            reason = '; '.join(caveats) if caveats else 'insufficient separation'
            verdict = (
                f'{lead} is the operational lead on {arm} ({lead_s["solved"]}/{lead_s["n"]} vs '
                f'{run_s["solved"]}/{run_s["n"]}), NOT a statistically crowned winner: {reason}.'
            )
        ranking[arm] = dict(
            order=[m for m, _ in contenders],
            working_lead=lead,
            runner_up=runner,
            n=n_cases,
            templates=n_templates,
            mcnemar_p_vs_runner=p_val,
            statistically_separated=statistically_separated,
            caveats=caveats,
            verdict=verdict,
        )
    return ranking


def report(root, templates=None):
    root = Path(root)
    tmap = load_template_map(root, templates)
    answer = {}
    all_terms = {}
    for name in discover_models(root):
        terms = collections.defaultdict(dict)
        samples = {}
        locks = {}
        cost = 0
        calls = 0
        overhead = 0
        for phase in ('dry', 'rank', 'sample', 'repair'):
            path = root / (phase + '-' + name)
            bills = records(path / 'cost.jsonl')
            if not bills:
                continue
            charged = {}
            settles = {}
            for x in bills:
                if x['event'] == 'reserve':
                    require(x['job'] not in charged, 'duplicate')
                    charged[x['job']] = x['tokens']
                    require(sum(charged.values()) <= bills[0]['tokens'] and len(charged) <= bills[0]['calls'], 'over budget')
                if x['event'] == 'settle':
                    k = x['job']
                    require(k not in settles and x['tokens'] <= charged[k], 'invalid settlement')
                    charged[k] = x['tokens']
                    settles[k] = x
                if x['event'] == 'done':
                    require(sum(charged.values()) == x['tokens'] and len(charged) == x['calls'], 'charge')
            cost += sum(charged.values())
            calls += len(charged)
            overhead += charged.get('stop-test', 0)
            if phase == 'dry':
                continue
            select = {}
            for x in records(path / 'ledger.jsonl'):
                kind = x['event']
                if kind == 'lock':
                    locks[x['id']] = x
                if kind == 'sample':
                    k = x['id']
                    require(locks[k]['body'] == x['body'] and settles[k]['tokens'] == x['tokens'], 'lock')
                    samples[k] = x
                if kind == 'select':
                    rows = [samples[k] for k in x['ids']]
                    require(all(r['target'] == x['target'] for r in rows), 'target mismatch')
                    require(min(rows, key=lambda r: r['bad'])['id'] == x['chosen'], 'selection')
                    select[x['target'], x['arm']] = rows
                if kind == 'terminal':
                    a = x['arm']
                    j = x['target']
                    rows = select[j, a]
                    pick = min(rows, key=lambda r: r['bad'])
                    require(x['chosen'] == pick['id'] and x['passed'] == (pick['bad'] == 0 and x['private_errors'] == 0), 'terminal')
                    require(sum(r['tokens'] for r in rows) == x['tokens'] and j not in terms[a], 'cost')
                    require(all(r['n'] == i and r['repair'] == (a == 'repair' and i == 3) for i, r in enumerate(rows)), 'branch')
                    require(all(r['bad'] > 0 for r in rows[:-1]), 'late sample')
                    if a != 'repair':
                        require(len(rows) == int(a[1:]) or rows[-1]['bad'] == 0, 'early stop')
                    terms[a][j] = dict(x, rows=rows)
        if not terms:
            continue
        all_terms[name] = terms
        data = dict(
            charged=cost,
            calls=calls,
            stop_tests=overhead,
            reasoning_traces=sum(x['reason_chars'] > 0 for x in locks.values()),
            responses=len(locks),
        )
        for arm, t in list(terms.items()):
            rows = list(t.values())
            n = len(rows)
            passed = sum(bool(x['passed']) for x in rows)
            tok = sum(x['tokens'] for x in rows)
            sec = sum(x['seconds'] for x in rows)
            scalls = sum(len(x['rows']) for x in rows)
            per_t, ceil_warn = template_breakdown(t, tmap)
            stat = dict(
                n=n,
                solved=passed,
                ci95=wilson_ci(passed, n),
                tokens=tok,
                seconds=round(sec, 2),
                tokens_per_solve=ratio(tok, passed),
                seconds_per_solve=ratio(sec, passed),
                calls=scalls,
                strata=[sum(x['passed'] for j, x in t.items() if int(j[1:]) % 3 == v) for v in (1, 2, 0)],
                per_template=per_t,
                ceiling_warnings=ceil_warn,
                private_rejects=sum(bool(x['private_errors']) for x in rows),
                wins=[j for j, x in t.items() if x['passed']],
            )
            data[arm] = stat
            if arm in ['k3', 'k8']:
                # Censored success curve. Do not refund failed/overrunning calls.
                data[arm]['within3500and15s'] = sum(x['passed'] and x['seconds'] <= 15 and x['tokens'] <= 3500 for x in rows)
            if arm in ['k4', 'repair']:
                stat['gains_over_3'] = [j for j in stat['wins'] if j in terms['k3'] and not terms['k3'][j]['passed']]
                extra = [x['rows'][3] for x in rows if len(x['rows']) == 4]
                stat['extra'] = [len(extra), sum(e['tokens'] for e in extra), round(sum(e['sec'] for e in extra), 2)]
        answer[name] = data
    if all_terms:
        answer['paired'] = paired_comparisons(all_terms, answer, tmap)
        answer['ranking'] = build_ranking(answer, answer['paired'])
    return answer


def render_markdown(scores):
    models = [m for m in scores if m not in ('paired', 'ranking')]
    lines = ['# Revbench Study Report (Recomputed from Raw Ledgers)', '']
    lines += [
        '## Per-model results (with 95% Wilson CI and cost per solved case)',
        '',
        '| Model | Arm | Solved | 95% CI | Tok/solve | Sec/solve | Calls | Ceiling warnings |',
        '|---|---|---|---|---|---|---|---|',
    ]
    for m in models:
        for arm, s in scores[m].items():
            if not isinstance(s, dict) or 'solved' not in s:
                continue
            ci = f'[{s["ci95"][0]:.3f}, {s["ci95"][1]:.3f}]'
            tps = '-' if s['tokens_per_solve'] is None else f'{s["tokens_per_solve"]:.1f}'
            sps = '-' if s['seconds_per_solve'] is None else f'{s["seconds_per_solve"]:.2f}'
            cw = '; '.join(s['ceiling_warnings']) if s['ceiling_warnings'] else 'none'
            lines.append(f'| {m} | {arm} | {s["solved"]}/{s["n"]} | {ci} | {tps} | {sps} | {s["calls"]} | {cw} |')
    if 'paired' in scores and scores['paired']:
        lines += [
            '',
            '## Paired comparisons (exact two-sided McNemar on shared cases)',
            '',
            '| Pair | Arm | Shared n | A vs B | A-only | B-only | Exact p | Sig (0.05) | A vs B tok/solve |',
            '|---|---|---|---|---|---|---|---|---|',
        ]
        for pair, arms in scores['paired'].items():
            for arm, d in arms.items():
                atps = '-' if d['a_tokens_per_solve'] is None else f'{d["a_tokens_per_solve"]:.1f}'
                btps = '-' if d['b_tokens_per_solve'] is None else f'{d["b_tokens_per_solve"]:.1f}'
                lines.append(
                    f'| {pair} | {arm} | {d["n"]} | {d["a_solved"]} vs {d["b_solved"]} | '
                    f'{d["a_only"]} | {d["b_only"]} | {d["mcnemar_p"]:.3f} | '
                    f'{"yes" if d["significant_05"] else "no"} | {atps} vs {btps} |'
                )
        lines += ['', '## Per-template split (first pair, k1 and k4)', '']
        first_pair = next(iter(scores['paired']))
        for arm in ('k1', 'k4'):
            if arm not in scores['paired'][first_pair]:
                continue
            lines.append(f'### {first_pair} — {arm}')
            lines.append('| Template | A solved | B solved | Delta |')
            lines.append('|---|---|---|---|')
            for tk, tv in scores['paired'][first_pair][arm]['per_template'].items():
                lines.append(f'| {tk} | {tv["a_solved"]}/{tv["n"]} | {tv["b_solved"]}/{tv["n"]} | {tv["delta"]:+d} |')
            lines.append('')
    if 'ranking' in scores and scores['ranking']:
        lines += ['## Calibrated ranking verdicts', '']
        for arm, r in scores['ranking'].items():
            lines.append(f'- **{arm}:** {r["verdict"]}')
    return '\n'.join(lines)


if __name__ == '__main__':
    args = sys.argv[1:]
    as_md = '--md' in args
    args = [a for a in args if a != '--md']
    p = Path(args[0] if len(args) > 0 else 'live/study')
    scores = report(p)
    if as_md:
        out = render_markdown(scores)
        print(out)
        if len(args) > 1:
            Path(args[1]).write_text(out + '\n')
    else:
        print(json.dumps(scores, indent=2))
        if len(args) > 1:
            put(Path(args[1]), scores)
