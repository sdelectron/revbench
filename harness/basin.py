"""Regressions as signal: retain, classify and recombine candidates that
score worse overall but may sit in the right basin missing a coupled piece.

Provenance: the idea is borrowed, with credit, from a coupled-pins write-up
in a separate exact-match rewrite project ("best score != right basin";
three coupled pins, each of which regressed the score alone). No code,
source or data from that project is used here -- only the search lesson,
applied to Revbench's synthetic candidates. This is a transfer, not a
discovery.

Why the old ledger could not see basins
---------------------------------------
`study.py` logs `bad` (one scalar: visible probes where [a,b] differs) and
three witnesses. That scalar saturates: in the 2026-12-19 study, failing
candidates sit at 300-600 of 608 probes, and a candidate that is right about
field b everywhere and wrong about field a looks identical to noise. Selection
(`min(rows, key=bad)`) then discards everything except one incumbent, and the
repair arm only ever sees that incumbent. A coupled fix whose first half makes
the scalar worse is unreachable by construction.

What this module adds
---------------------
1. `candidate_record()` -- per-probe correctness mask, per-field errors,
   structural features and a basin signature for every protocol-valid
   candidate, including dominated ones. Nothing is thrown away at log time.
2. `classify()` -- a candidate worse than the incumbent is
   `regressing_informative` when it is correct on probes the incumbent fails,
   or beats it on a single field, or carries structural features it lacks.
   Only candidates dominated on all three are `dominated`, and even those
   stay in the ledger; they just do not get selected.
3. `retain()` -- Pareto set over (errors, a-errors, b-errors, -unique
   coverage) plus the best candidate per basin signature, capped.
4. `pairs()` / `recombine()` -- a deterministic selector arm that crosses
   complementary retained candidates (statement-subtree and guard swaps),
   then crosses the best children back against the parents so two and three
   coupled edits can accumulate. Variant budget is a hard cap, selection
   uses visible probes only, and every child records its parents and edit
   count so a win can be attributed to a regressing parent or not.

Costs are not free and must not be reported as if they were: recombination
spends checker evaluations instead of model calls. Any live comparison has to
put both currencies beside the score (see BASIN.md).

The interpreter here mirrors `bytecode3.emit` semantics for offline replay.
Live runs should still verify a passing child through the Rust path in
`bytecode3.execute` before calling it solved.
"""
import copy, hashlib, itertools, re

MASK = (1 << 32) - 1
OP = {'||':1,'&&':2,'|':3,'^':4,'&':5,'==':6,'!=':6,'<':7,'>':7,'<=':7,'>=':7,
      '<<':8,'>>':8,'+':9,'-':9,'*':10}

# ---------------------------------------------------------------- parsing
# AST nodes are lists: ['block', [stmts]], ['if', cond, then, else|None],
# ['set', name, expr], ['store', idx, val], ['continue'], ['break'],
# ['bin', op, l, r], ['var', name], ['num', v], ['read', idx]

def parse(body):
    ts = re.findall(r'0x[0-9a-fA-F]+|[0-9]+|[A-Za-z_]+|==|!=|<=|>=|<<|>>|&&|\|\||\S', body)
    ts.reverse()
    def peek(): return ts[-1] if ts else ''
    def take(k=None):
        if not ts or (k and peek() != k): raise ValueError('syntax')
        return ts.pop()
    def expr(low=1):
        x = take()
        if x == '(':
            x = expr(1); take(')')
        elif x == 'o':
            take('['); idx = expr(1); take(']'); x = ['read', idx]
        elif x in ('a','b','s','t','h','x','i','n'):
            x = ['var', x]
        else:
            if not re.fullmatch(r'0x[\da-fA-F]+|[0-9]+', x): raise ValueError('syntax')
            x = ['num', int(x, 16 if x.startswith('0x') else 10) & MASK]
        while OP.get(peek(), 0) >= low:
            op = take(); x = ['bin', op, x, expr(OP[op] + 1)]
        return x
    def block():
        out = []
        while ts and peek() != '}':
            k = take()
            if k == 'if':
                take('('); cond = expr(); take(')'); take('{')
                then = block(); take('}')
                other = None
                if peek() == 'else':
                    take(); take('{'); other = block(); take('}')
                out.append(['if', cond, then, other])
            elif k in ('continue', 'break'):
                take(';'); out.append([k])
            elif k == 'o':
                take('['); idx = expr(); take(']'); take('='); val = expr(); take(';')
                out.append(['store', idx, val])
            else:
                if k not in ('a','b','s','t'): raise ValueError('syntax')
                take('='); v = expr(); take(';'); out.append(['set', k, v])
        return ['block', out]
    tree = block()
    if ts: raise ValueError('syntax')
    return tree

def render(node):
    k = node[0]
    if k == 'block': return ''.join(render(s) for s in node[1])
    if k == 'if':
        s = f"if({render(node[1])}){{{render(node[2])}}}"
        return s + (f"else{{{render(node[3])}}}" if node[3] else '')
    if k == 'set': return f"{node[1]}={render(node[2])};"
    if k == 'store': return f"o[{render(node[1])}]={render(node[2])};"
    if k in ('continue', 'break'): return k + ';'
    if k == 'bin': return f"({render(node[2])}{node[1]}{render(node[3])})"
    if k == 'var': return node[1]
    if k == 'num': return str(node[1])
    if k == 'read': return f"o[{render(node[1])}]"
    raise ValueError(k)

# ---------------------------------------------------------------- running

def _ev(e, env, o):
    k = e[0]
    if k == 'num': return e[1]
    if k == 'var': return env[e[1]]
    if k == 'read':
        j = _ev(e[1], env, o); return o[j] if j < 65 else 0
    op, l, r = e[1], _ev(e[2], env, o), _ev(e[3], env, o)
    if op == '+': return (l + r) & MASK
    if op == '-': return (l - r) & MASK
    if op == '*': return (l * r) & MASK
    if op == '<<': return (l << (r & 31)) & MASK
    if op == '>>': return l >> (r & 31)
    if op == '&': return l & r
    if op == '|': return l | r
    if op == '^': return l ^ r
    if op == '&&': return int(bool(l) and bool(r))
    if op == '||': return int(bool(l) or bool(r))
    return int({'==':l==r,'!=':l!=r,'<':l<r,'>':l>r,'<=':l<=r,'>=':l>=r}[op])

def run(tree, a, b, xs):
    """One probe. Returns [a, b] or None when the candidate stores out of
    range (bytecode3 prints 'bad' for the whole line)."""
    env = dict(a=a, b=b, s=0, t=0, n=len(xs))
    o = [0] * 65
    def block(node):
        for st in node[1]:
            r = stmt(st)
            if r: return r
    def stmt(st):
        k = st[0]
        if k == 'if':
            branch = st[2] if _ev(st[1], env, o) else st[3]
            return block(branch) if branch else None
        if k == 'set': env[st[1]] = _ev(st[2], env, o) & MASK
        elif k == 'store':
            idx, val = _ev(st[1], env, o), _ev(st[2], env, o)
            if idx >= 65: return 'bad'
            o[idx] = val & 255
        elif k in ('continue', 'break'): return k
    for i, x in enumerate(xs):
        env.update(x=x, i=i, h=int(chr(x), 16) if chr(x) in '0123456789abcdefABCDEF' else MASK)
        r = block(tree)
        if r == 'bad': return None
        if r == 'break': break
    return [env['a'], env['b']]

def evaluate(tree, probes, expected):
    """Visible-probe evaluation. `mask` bit i = probe i fully correct."""
    mask = a_err = b_err = invalid = 0
    for i, ((a, b, xs), e) in enumerate(zip(probes, expected)):
        got = run(tree, a, b, xs)
        if got is None:
            invalid += 1; a_err += 1; b_err += 1; continue
        if got[0] != e[0]: a_err += 1
        if got[1] != e[1]: b_err += 1
        if got == list(e): mask |= 1 << i
    n = len(probes)
    return dict(errors=n - bin(mask).count('1'), a_errors=a_err, b_errors=b_err,
                invalid=invalid, probes=n, mask=mask)

# ---------------------------------------------------------------- features

def _walk(node, path=()):
    yield path, node
    k = node[0]
    if k == 'block':
        for i, s in enumerate(node[1]): yield from _walk(s, path + (1, i))
    elif k == 'if':
        yield from _walk(node[1], path + (1,))
        yield from _walk(node[2], path + (2,))
        if node[3]: yield from _walk(node[3], path + (3,))
    elif k == 'set': yield from _walk(node[2], path + (2,))
    elif k in ('store',): 
        yield from _walk(node[1], path + (1,)); yield from _walk(node[2], path + (2,))
    elif k == 'bin':
        yield from _walk(node[2], path + (2,)); yield from _walk(node[3], path + (3,))
    elif k == 'read': yield from _walk(node[1], path + (1,))

def _at(tree, path):
    for p in path: tree = tree[p]
    return tree

def _replace(tree, path, new):
    tree = copy.deepcopy(tree)
    if not path: return copy.deepcopy(new)
    parent = _at(tree, path[:-1]); parent[path[-1]] = copy.deepcopy(new)
    return tree

def features(tree):
    """Structural features of the candidate alone. Never derived from the
    reference solution -- selection must not be able to see the answer."""
    guards, assigns, consts, ops, depth = [], [], set(), set(), 0
    for path, node in _walk(tree):
        depth = max(depth, len(path))
        if node[0] == 'if': guards.append(render(node[1]))
        elif node[0] == 'set': assigns.append(node[1] + '=' + render(node[2]))
        elif node[0] == 'num' and node[1] > 1: consts.add(node[1])
        elif node[0] == 'bin': ops.add(node[1])
    # Basin signature: guard skeleton plus which fields get written, in order.
    # Constants are deliberately excluded -- same basin, wrong constant is
    # exactly the case a coupled edit is supposed to rescue.
    skeleton = re.sub(r'\d+', '#', '|'.join(guards)) + '::' + ','.join(a[0] for a in assigns)
    return dict(guards=guards, assignments=assigns, constants=sorted(consts),
                operators=sorted(ops), depth=depth,
                statements=sum(1 for _, n in _walk(tree) if n[0] in ('if','set','store')),
                basin=hashlib.sha256(skeleton.encode()).hexdigest()[:12],
                skeleton=skeleton)

def candidate_record(cid, body, probes, expected, **extra):
    """The ledger row study.py should have been writing. `mask` is hex so it
    survives JSON; 608 probes cost 152 characters."""
    tree = parse(body)
    ev = evaluate(tree, probes, expected)
    rec = dict(event='candidate', id=cid, body=body, **extra)
    rec.update({k: v for k, v in ev.items() if k != 'mask'})
    rec['mask'] = format(ev['mask'], 'x')
    rec['features'] = features(tree)
    return rec

def _mask(rec): return int(rec['mask'], 16) if isinstance(rec['mask'], str) else rec['mask']

def classify(records):
    """Label every record against the scalar incumbent. Mutates and returns."""
    if not records: return records
    best = min(records, key=lambda r: (r['errors'], r.get('n', 0)))
    bm = _mask(best)
    bf = set(best['features']['guards']) | set(best['features']['assignments'])
    for r in records:
        unique = bin(_mask(r) & ~bm).count('1')
        novel = sorted((set(r['features']['guards']) | set(r['features']['assignments'])) - bf)
        field_win = r['a_errors'] < best['a_errors'] or r['b_errors'] < best['b_errors']
        r['unique_probes'] = unique
        r['novel_features'] = novel
        r['field_win'] = bool(field_win)
        r['delta'] = r['errors'] - best['errors']
        if r is best: r['class'] = 'incumbent'
        elif r['errors'] == 0: r['class'] = 'passing'
        elif unique or field_win or novel: r['class'] = 'regressing_informative'
        else: r['class'] = 'dominated'
    return records

def retain(records, cap=8):
    """Pareto set plus best-per-basin. Dominated candidates stay in the ledger
    but never reach the selector."""
    classify(records)
    live = [r for r in records if r['class'] != 'dominated']
    def key(r): return (r['errors'], r['a_errors'], r['b_errors'], -r['unique_probes'])
    pareto = [r for r in live if not any(
        s is not r and all(x <= y for x, y in zip(key(s), key(r))) and key(s) != key(r)
        for s in live)]
    keep = {r['id']: r for r in pareto}
    for basin in {r['features']['basin'] for r in live}:
        best = min((r for r in live if r['features']['basin'] == basin), key=key)
        keep.setdefault(best['id'], best)
    return sorted(keep.values(), key=key)[:cap]

# ---------------------------------------------------------------- selector

def pairs(retained):
    """Complementary pairs first: union probe coverage, then structural
    distance. Deterministic, so a run replays exactly."""
    out = []
    for x, y in itertools.combinations(retained, 2):
        union = bin(_mask(x) | _mask(y)).count('1')
        fx = set(x['features']['guards'] + x['features']['assignments'])
        fy = set(y['features']['guards'] + y['features']['assignments'])
        out.append((-(union), -len(fx ^ fy), x['id'], y['id'], x, y))
    return [(x, y) for *_, x, y in sorted(out, key=lambda t: t[:4])]

def _subtrees(tree, kinds):
    return [(p, n) for p, n in _walk(tree) if n[0] in kinds and p]

def _crossovers(a_tree, b_tree):
    """Statement-subtree transplants and guard swaps, both directions."""
    seen = set()
    for base, donor, tag in ((a_tree, b_tree, 'ab'), (b_tree, a_tree, 'ba')):
        slots = _subtrees(base, ('if', 'set', 'store'))
        parts = [n for _, n in _subtrees(donor, ('if', 'set', 'store'))]
        guards = [(p, n[1]) for p, n in _walk(base) if n[0] == 'if']
        donor_guards = [n[1] for _, n in _walk(donor) if n[0] == 'if']
        for path, old in slots:
            for part in parts:
                if part == old: continue
                child = _replace(base, path, part)
                body = render(child)
                if body not in seen:
                    seen.add(body); yield child, body, f'{tag}:stmt'
        for path, old in guards:
            for g in donor_guards:
                if g == old: continue
                child = _replace(base, path + (1,), g)
                body = render(child)
                if body not in seen:
                    seen.add(body); yield child, body, f'{tag}:guard'

def recombine(retained, probes, expected, cap=400, rounds=3, beam=6):
    """Capped coupled-edit search over retained candidates.

    Round 1 crosses the originals. Later rounds cross the best children back
    against the originals, which is how a second and third pin accumulate --
    a single crossover cannot express a three-pin fix any more than
    reword.py's `pairs` could. Children that regress are kept in the beam
    when they cover probes nothing else covers, rather than sorted away.

    Returns (children, evaluations). Every child carries parents, edit count
    and whether a regressing candidate contributed.
    """
    originals = {r['id']: r for r in retained}
    trees = {r['id']: parse(r['body']) for r in retained}
    children, seen, evals = [], {r['body'] for r in retained}, 0
    frontier = list(retained)
    for rnd in range(1, rounds + 1):
        pool = frontier if rnd == 1 else frontier + [r for r in retained
                                                      if r['id'] not in {f['id'] for f in frontier}]
        made = []
        for x, y in pairs(pool):
            if evals >= cap: break
            for tree, body, how in _crossovers(trees[x['id']], trees[y['id']]):
                if evals >= cap: break
                if body in seen: continue
                seen.add(body)
                ev = evaluate(tree, probes, expected); evals += 1
                parents = sorted(set(x.get('parents', [x['id']])) | set(y.get('parents', [y['id']])))
                cid = f"x{rnd}-{len(children)+len(made)}"
                rec = dict(event='child', id=cid, body=body, parents=parents,
                           edits=rnd, how=how, round=rnd,
                           from_regression=any(originals[p]['class'] == 'regressing_informative'
                                               for p in parents if p in originals),
                           **{k: v for k, v in ev.items() if k != 'mask'})
                rec['mask'] = format(ev['mask'], 'x')
                rec['features'] = features(tree)
                trees[cid] = tree; made.append(rec)
                if rec['errors'] == 0:
                    children += made
                    return children, evals
        children += made
        if not made or evals >= cap: break
        # Beam: best few by scalar, plus anything with unique coverage.
        classify(made + retained)
        ranked = sorted(made, key=lambda r: (r['errors'], -r['unique_probes']))
        frontier = ranked[:beam]
        for r in ranked:
            if r['unique_probes'] and r not in frontier and len(frontier) < beam + 3:
                frontier.append(r)
    return children, evals
