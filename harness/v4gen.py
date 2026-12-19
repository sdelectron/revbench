"""Revbench v4 synthetic test-set generator.

Generates 48 structurally distinct byte-loop templates across 6 semantic families
(8 templates per family), split cleanly by WHOLE TEMPLATE into:
  - 24 train/dev templates (4 per family)
  - 24 held-out confirmation templates (4 per family)

Guarantees:
  - Deterministic & seeded.
  - Every body is valid in bytecode3.emit() and safe C17 (all shifts < 32).
  - Structural skeleton audit verifies all 48 templates have unique shapes
    (not constant-reskinned clones) and discloses any overlap with v3
    fixtures.py and develop.py.
"""
from pathlib import Path
import hashlib, json, random, re, sys
from bytecode3 import emit

# Each entry: (template_id, family, split, builder(r) -> body_str)
# Splits are strictly leave-template-out: 4 'train' + 4 'heldout' per family.


def _pick_params(r):
    c1, c2, c3, c4 = r.sample(range(5, 244), 4)
    lo = r.randrange(16, 110)
    hi = lo + r.randrange(24, 110)
    k1, k2 = r.sample(range(2, 16), 2)
    sh1 = r.randrange(1, 8)
    sh2 = r.randrange(8, 16)
    mask = r.choice([3, 7, 15, 31, 63, 127])
    op = r.choice(['+', '-', '^'])
    return dict(c1=c1, c2=c2, c3=c3, c4=c4, lo=lo, hi=hi, k1=k1, k2=k2, sh1=sh1, sh2=sh2, mask=mask, op=op)


def _templates():
    T = []

    def add(tid, family, split, fn):
        T.append((tid, family, split, fn))

    # --- Family 1: state_machine (multi-value b FSMs, gated transitions) ---
    add('sm_3state_cycle', 'state_machine', 'train', lambda p: (
        f'if(b==0){{a=a+x;if(x>{p["c1"]}){{b=1;}}}}else{{if(b==1){{a=a^x;if(x<{p["c2"]}){{b=2;}}}}else{{a=a*3+x;b=0;}}}}'
    ))
    add('sm_2bit_dispatch', 'state_machine', 'train', lambda p: (
        f'if((b&3)==0){{a=a+{p["k1"]};}}else{{if((b&3)==1){{a=a-x;}}else{{a=a^(x+{p["k2"]});}}}}b=(b+(x&1))&3;'
    ))
    add('sm_latch_reset', 'state_machine', 'train', lambda p: (
        f'if(b==2){{a=(a<<1)^x;if(x=={p["c1"]}){{b=0;}}}}else{{if(x=={p["c2"]}){{b=2;}}else{{a=a{p["op"]}(x+b);b=b^1;}}}}'
    ))
    add('sm_countdown_mode', 'state_machine', 'train', lambda p: (
        f'if(b>0){{a=a+x*{p["k1"]};b=b-1;}}else{{a=a^x;if((x&{p["mask"]})==0){{b={p["k2"]};}}}}'
    ))
    add('sm_4state_xor', 'state_machine', 'heldout', lambda p: (
        f'if((b&3)==0){{a=a+x;b=1;}}else{{if((b&3)==1){{a=a^({p["c1"]}+x);b=2;}}else{{if((b&3)==2){{a=a-x;b=3;}}else{{a=(a>>1)+x;b=0;}}}}}}'
    ))
    add('sm_saturating_counter', 'state_machine', 'heldout', lambda p: (
        f'if(x>{p["c1"]}){{if(b<3){{b=b+1;}}}}else{{if(b>0){{b=b-1;}}}}a=a+(x<<b);'
    ))
    add('sm_mode_parity_flip', 'state_machine', 'heldout', lambda p: (
        f'if(b==0){{if((x&1)==0){{a=a+x;}}else{{b=1;a=a^{p["c1"]};}}}}else{{if((x&1)==1){{a=a-x;}}else{{b=0;a=a+{p["c2"]};}}}}'
    ))
    add('sm_armed_trigger', 'state_machine', 'heldout', lambda p: (
        f'if(b==0){{if(x=={p["c1"]}){{b=1;}}a=a+x;}}else{{if(x=={p["c2"]}){{a=a*{p["k1"]};b=0;}}else{{a=a-x;}}}}'
    ))

    # --- Family 2: scratch_carry (loop-carried s, t registers: deltas, sequences, hysteresis) ---
    add('sc_prev_delta', 'scratch_carry', 'train', lambda p: (
        f'a=a+(x-s);if(x>s){{b=1;}}else{{b=0;}}s=x;'
    ))
    add('sc_two_byte_seq', 'scratch_carry', 'train', lambda p: (
        f'if(s=={p["c1"]}&&x=={p["c2"]}){{a=a+{p["c3"]};b=b^1;}}else{{a=a^x;}}s=x;'
    ))
    add('sc_running_xor_gate', 'scratch_carry', 'train', lambda p: (
        f's=s^x;if((s&{p["mask"]})==0){{a=a+{p["k1"]};b=1;}}else{{a=a+s;}}'
    ))
    add('sc_streak_counter', 'scratch_carry', 'train', lambda p: (
        f'if(x>{p["c1"]}){{t=t+1;}}else{{t=0;}}if(t>=2){{a=a+x;b=1;}}else{{a=a^x;}}'
    ))
    add('sc_prev_xor_blend', 'scratch_carry', 'heldout', lambda p: (
        f't=x^s;a=(a<<1)+(t&{p["mask"]});if(t>{p["c1"]}){{b=b^1;}}s=x;'
    ))
    add('sc_dual_accum', 'scratch_carry', 'heldout', lambda p: (
        f's=s+x;t=t^x;if(b==0){{a=a+s;}}else{{a=a^t;}}b=(s>t);'
    ))
    add('sc_monotonic_bonus', 'scratch_carry', 'heldout', lambda p: (
        f'if(x>=s){{t=t+1;a=a+t;}}else{{t=0;a=a-x;b=b^1;}}s=x;'
    ))
    add('sc_max_tracker', 'scratch_carry', 'heldout', lambda p: (
        f'if(x>s){{s=x;b=1;a=a+{p["k1"]};}}else{{a=a+(s-x);b=0;}}'
    ))

    # --- Family 3: index_length (loop index i and total length n) ---
    add('il_even_odd_pos', 'index_length', 'train', lambda p: (
        f'if((i&1)==0){{a=a+x;}}else{{a=a^(x*{p["k1"]});b=b^1;}}'
    ))
    add('il_header_body', 'index_length', 'train', lambda p: (
        f'if(i<{p["k1"]}){{a=(a<<2)+x;b=1;}}else{{a=a{p["op"]}(x+i);b=0;}}'
    ))
    add('il_tail_phase', 'index_length', 'train', lambda p: (
        f'if(i+2>=n){{a=a^{p["c1"]};b=1;}}else{{a=a+x;}}'
    ))
    add('il_index_weighted', 'index_length', 'train', lambda p: (
        f'a=a+((x+i)*{p["k1"]});if((i&3)==3){{b=b^1;}}'
    ))
    add('il_midpoint_split', 'index_length', 'heldout', lambda p: (
        f'if(i*2<n){{a=a+x+i;b=0;}}else{{a=(a^{p["c1"]})-x;b=1;}}'
    ))
    add('il_early_index_stop', 'index_length', 'heldout', lambda p: (
        f'if(i>={p["k2"]}&&b==1){{break;}}a=a+(x^i);if(x>{p["c1"]}){{b=1;}}'
    ))
    add('il_stride_skip', 'index_length', 'heldout', lambda p: (
        f'if((i&3)==0){{continue;}}a=a{p["op"]}(x+(n-i));b=(a&1);'
    ))
    add('il_len_parity_mix', 'index_length', 'heldout', lambda p: (
        f'if((n&1)==0){{a=(a<<1)^x;}}else{{a=a+x+i;}}if(i==0){{b=x&1;}}'
    ))

    # --- Family 4: bitfield_width (rotates, byte/nibble masks, dynamic shifts < 32) ---
    add('bw_rotl_mix', 'bitfield_width', 'train', lambda p: (
        f'a=((a<<{p["sh1"]})|(a>>{32 - p["sh1"]}))^x;if((a&{p["mask"]})==0){{b=b^1;}}'
    ))
    add('bw_rotr_mode', 'bitfield_width', 'train', lambda p: (
        f'if(b==0){{a=(a>>{p["sh1"]})|(a<<{32 - p["sh1"]});}}else{{a=a+{p["c1"]};}}a=a^x;b=(a>>{p["sh2"]})&1;'
    ))
    add('bw_high_byte_match', 'bitfield_width', 'train', lambda p: (
        f'if(((a>>8)&255)==x){{a=a*{p["k1"]};b=1;}}else{{a=(a<<4)^x;b=0;}}'
    ))
    add('bw_nibble_swap', 'bitfield_width', 'train', lambda p: (
        f't=((x&15)<<4)|((x>>4)&15);a=a{p["op"]}t;if(t>{p["c1"]}){{b=b^1;}}'
    ))
    add('bw_dyn_shift_x', 'bitfield_width', 'heldout', lambda p: (
        f'a=a^(x<<(x&7));if(((a>>{p["sh1"]})&{p["mask"]})=={p["k1"] & p["mask"]}){{b=1;}}else{{b=0;}}'
    ))
    add('bw_dyn_shift_a', 'bitfield_width', 'heldout', lambda p: (
        f'if(b==1){{a=(a>>(x&7))+x;}}else{{a=(a<<(x&3))^x;}}b=(a>>{p["sh2"]})&1;'
    ))
    add('bw_mid_byte_xor', 'bitfield_width', 'heldout', lambda p: (
        f't=(a>>16)&255;if((t^x)<{p["c1"]}){{a=a+(t<<1);b=1;}}else{{a=a^({p["k1"]}*x);b=0;}}'
    ))
    add('bw_bit_extract_gate', 'bitfield_width', 'heldout', lambda p: (
        f'if(((a>>{p["sh1"]})&1)==((x>>2)&1)){{a=a+{p["c1"]};b=b^1;}}else{{a=(a<<1)|x;}}'
    ))

    # --- Family 5: compound_predicates (&&, ||, ranges, multi-variable guards) ---
    add('cp_range_band', 'compound_predicates', 'train', lambda p: (
        f'if(x>={p["lo"]}&&x<={p["hi"]}){{a=a+x;b=1;}}else{{a=a^{p["c1"]};b=0;}}'
    ))
    add('cp_outside_or', 'compound_predicates', 'train', lambda p: (
        f'if(x<{p["lo"]}||x>{p["hi"]}){{a=a-{p["k1"]};b=b^1;}}else{{a=a*3+x;}}'
    ))
    add('cp_mode_and_mask', 'compound_predicates', 'train', lambda p: (
        f'if(b==1&&(a&{p["mask"]})==0){{a=a+{p["c1"]};b=0;}}else{{a=a^x;if(x>{p["c2"]}){{b=1;}}}}'
    ))
    add('cp_or_sentinel', 'compound_predicates', 'train', lambda p: (
        f'if(x=={p["c1"]}||x=={p["c2"]}){{b=b^1;a=a+{p["k1"]};}}else{{a=(a<<1)+x;}}'
    ))
    add('cp_three_way_band', 'compound_predicates', 'heldout', lambda p: (
        f'if(x<{p["lo"]}){{a=a+x;b=0;}}else{{if(x<={p["hi"]}){{a=a^x;b=1;}}else{{a=a-x;b=b^1;}}}}'
    ))
    add('cp_mode_or_high', 'compound_predicates', 'heldout', lambda p: (
        f'if((b==1&&x>{p["c1"]})||(b==0&&x<{p["c2"]})){{"a=a+{p["k1"]};"}}else{{a=a-x;}}b=b^1;'
    ).replace('"', ''))
    add('cp_accum_and_byte', 'compound_predicates', 'heldout', lambda p: (
        f'if((a&1)==0&&x>={p["lo"]}&&x<={p["hi"]}){{a=a+{p["c1"]};b=1;}}else{{a=(a>>1)^x;b=0;}}'
    ))
    add('cp_parity_match_or', 'compound_predicates', 'heldout', lambda p: (
        f'if((x&3)==(a&3)||x=={p["c1"]}){{a=a*{p["k1"]}+x;b=1;}}else{{a=a+x;b=0;}}'
    ))

    # --- Family 6: control_flow (continue/break semantics, post-branch fallthrough) ---
    add('cf_skip_masked_post', 'control_flow', 'train', lambda p: (
        f'if((x&{p["mask"]})==0){{b=1;continue;}}a=a{p["op"]}x;b=0;'
    ))
    add('cf_break_on_band', 'control_flow', 'train', lambda p: (
        f'if(x>={p["lo"]}&&x<={p["hi"]}){{b=1;break;}}a=(a<<1)+x;b=0;'
    ))
    add('cf_double_continue', 'control_flow', 'train', lambda p: (
        f'if(x=={p["c1"]}){{b=1;continue;}}if(x=={p["c2"]}){{b=0;continue;}}if(b==1){{a=a+x;}}else{{a=a^x;}}'
    ))
    add('cf_break_after_mix', 'control_flow', 'train', lambda p: (
        f'a=a+{p["k1"]};if((a&{p["mask"]})=={p["c1"] & p["mask"]}){{b=1;break;}}a=a^x;b=0;'
    ))
    add('cf_mode_gated_break', 'control_flow', 'heldout', lambda p: (
        f'if(b==1){{if(x<{p["c1"]}){{a=a+{p["c2"]};break;}}a=a-x;}}else{{a=a+x;if(x>{p["c3"]}){{b=1;}}}}'
    ))
    add('cf_skip_then_fallthrough', 'control_flow', 'heldout', lambda p: (
        f'if(x<{p["lo"]}){{s=s+x;continue;}}a=a+x+s;if(a>{p["c1"]}){{b=b^1;}}s=0;'
    ))
    add('cf_guard_break_or_skip', 'control_flow', 'heldout', lambda p: (
        f'if(x=={p["c1"]}){{break;}}if(x=={p["c2"]}){{b=b^1;continue;}}a=(a*{p["k1"]})^(x+b);'
    ))
    add('cf_nested_continue', 'control_flow', 'heldout', lambda p: (
        f'if(b==0){{if((x&1)==0){{a=a+x;continue;}}b=1;}}a=a^{p["c1"]};if(x>{p["c2"]}){{b=0;}}'
    ))

    return T


TEMPLATES = _templates()


def skeleton(body):
    """Normalize numeric constants to K so structurally identical shapes collide."""
    toks = re.findall(r'0x[0-9a-fA-F]+|[0-9]+|[A-Za-z_]+|==|!=|<=|>=|<<|>>|&&|\|\||\S', body)
    norm = []
    for t in toks:
        if re.fullmatch(r'0x[0-9a-fA-F]+|[0-9]+', t):
            norm.append('K')
        else:
            norm.append(t)
    return ' '.join(norm)


def audit_variety(templates=None):
    templates = templates or TEMPLATES
    seen = {}
    dups = []
    by_family = {}
    for tid, fam, split, fn in templates:
        body = fn(_pick_params(random.Random(12345)))
        emit(body)  # hard check: must compile through bytecode3
        sk = skeleton(body)
        if sk in seen:
            dups.append((tid, seen[sk]))
        else:
            seen[sk] = tid
        by_family.setdefault(fam, {'train': [], 'heldout': []})[split].append(tid)

    # Disclose any structural overlap with v3 fixtures.py and develop.py
    overlap_v3 = []
    overlap_dev = []
    try:
        import fixtures
        v3_skels = {skeleton(fixtures.solution(i)): f'v3_mod3_{i % 3}' for i in range(1, 4)}
        for sk, tid in seen.items():
            if sk in v3_skels:
                overlap_v3.append(dict(v4=tid, v3=v3_skels[sk]))
    except Exception:
        pass
    try:
        import develop
        dev_skels = {skeleton(develop.body(i)): f'dev_fam_{i}' for i in range(16)}
        for sk, tid in seen.items():
            if sk in dev_skels:
                overlap_dev.append(dict(v4=tid, develop=dev_skels[sk]))
    except Exception:
        pass

    return dict(
        total_templates=len(templates),
        unique_skeletons=len(seen),
        duplicate_pairs=dups,
        families={k: dict(train=len(v['train']), heldout=len(v['heldout'])) for k, v in by_family.items()},
        overlap_with_v3_fixtures=overlap_v3,
        overlap_with_develop_mining=overlap_dev,
    )


def generate_cohort(out_dir, split='heldout', draws_per_template=2, seed=404001):
    """Generate a deterministic v4 C cohort + manifest.json.

    split: 'heldout' (24 unseen templates), 'train' (24 dev templates), or 'all' (48).
    """
    audit = audit_variety()
    if audit['duplicate_pairs']:
        raise RuntimeError(f'duplicate template skeletons: {audit["duplicate_pairs"]}')
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    chosen = [t for t in TEMPLATES if split == 'all' or t[2] == split]
    cases = []
    c_rows = []
    idx = 1
    for tid, fam, sp, fn in chosen:
        for draw in range(draws_per_template):
            r = random.Random(seed + idx * 997 + draw * 31)
            body = fn(_pick_params(r))
            emit(body)  # verify Rust syntax/safety before writing C
            target = f'f{idx:03d}'
            c_rows.append(
                f'__declspec(dllexport) void {target}(const unsigned char*p,unsigned n,unsigned*st)'
                f'{{unsigned a=st[0],b=st[1],s=0,t=0;for(unsigned i=0;i<n;i++){{unsigned x=p[i];{body}}}st[0]=a;st[1]=b;}}'
            )
            cases.append(dict(
                target=target,
                template=tid,
                family=fam,
                split=sp,
                draw=draw,
                body=body,
                skeleton_sha=hashlib.sha256(skeleton(body).encode()).hexdigest()[:12],
            ))
            idx += 1
    (out_dir / 'night.c').write_text('\n'.join(c_rows) + '\n')
    manifest = dict(
        version='v4',
        split=split,
        seed=seed,
        draws_per_template=draws_per_template,
        case_count=len(cases),
        template_count=len(chosen),
        audit=audit,
        cases=cases,
    )
    (out_dir / 'manifest.json').write_text(json.dumps(manifest, indent=2) + '\n')
    return manifest


if __name__ == '__main__':
    args = sys.argv[1:]
    if '--audit' in args or not args:
        print(json.dumps(audit_variety(), indent=2))
    else:
        out = Path(args[0])
        split = args[1] if len(args) > 1 else 'heldout'
        draws = int(args[2]) if len(args) > 2 else 2
        m = generate_cohort(out, split=split, draws_per_template=draws)
        print(json.dumps({k: v for k, v in m.items() if k != 'cases'}, indent=2))
