"""M-tests (EXP-HB-009) - tong hop thoi gian, bo nho va ket qua so sanh cua mot RUN_ID. FILE NAY GIONG HET o 2 repo.
Doc manifest cua P2 (hb_runnable_v2) va MY (hb_my_python; repo kia: chi doc) + cac compare_*.json cua RUN_ID nay.
Ghi out/<RUN_ID>/m_summary.json va m_summary.md cua repo dang chay. Chi tong hop file cua DUNG RUN_ID nay
(khong doc RUN_ID khac, khong doc output cua T/F/C/D/E).

Ty so thoi gian luon la MY / P2 (> 1: P2 nhanh hon). Khoang [min, max] = min(MY)/max(P2) .. max(MY)/min(P2).
kernel: P2 = calcShortestPathsSubset_v4 tru ghi output; MY (M1/M2/Mx) = tong thoi gian tim duong theo stopFr cua v6
(khong gom cong metric, ghi file); MY (M3) = wall cua Pool (gom ca cong metric va ghi file cua v6) - ghi ro trong bang.
prep: P2 = addTransferEdgesAllStops (moi lan chay); MY = buoc 1 + buoc 2 (mot lan cho moi RUN_ID, hoac dung lai).
"""
import argparse
import glob
import os
import statistics as st

import numpy as np

import m_shared as M


def collect(root, repo, run_id):
    rows = []
    for mp in sorted(glob.glob(os.path.join(root, M.TESTS_SUBDIR[repo], 'out', run_id, '*_r*', 'manifest.json'))):
        m = M.load_json(mp)
        if m.get('run_id') != run_id or m.get('experiment') != M.EXPERIMENT:
            raise SystemExit('ERROR: %s khong thuoc %s/%s' % (mp, M.EXPERIMENT, run_id))
        rows.append(m)
    return rows


def ms(xs):
    xs = [x for x in xs if x is not None]
    if not xs:
        return None, None
    return st.mean(xs), (st.stdev(xs) if len(xs) > 1 else 0.0)


def fmt(m, s, nd=2):
    return '-' if m is None else ('%.*f ± %.*f' % (nd, m, nd, s))


def ratio(my, p2):
    my, p2 = [x for x in my if x], [x for x in p2 if x]
    if not my or not p2:
        return None
    return st.mean(my) / st.mean(p2), min(my) / max(p2), max(my) / min(p2)


def fit(per):
    x = np.array([p['n_search'] for p in per], dtype=float)
    y = np.array([p['s'] for p in per], dtype=float)
    if len(x) < 3 or np.ptp(x) == 0:
        return None
    b, a = np.polyfit(x, y, 1)
    r2 = 1 - ((y - (a + b * x)) ** 2).sum() / max(((y - y.mean()) ** 2).sum(), 1e-12)
    return {'a_s': float(a), 'b_s_per_search': float(b), 'r2': float(r2), 'n': int(len(x))}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--run-id', required=True)
    ap.add_argument('--other-root', required=True)
    a = ap.parse_args()
    M.check_run_id(a.run_id)
    me = M.repo_identity(allow_dirty=True)
    other_root = M.read_only_other_repo(a.other_root, '--other-root')
    other = M.repo_identity(root=other_root, allow_dirty=True)
    roots = {me['repo']: M.REPO_ROOT, other['repo']: other_root}
    runs = collect(roots['hb_runnable_v2'], 'hb_runnable_v2', a.run_id) + \
        collect(roots['hb_my_python'], 'hb_my_python', a.run_id)
    cmps = [M.load_json(p) for p in sorted(glob.glob(os.path.join(M.OUT_ROOT, a.run_id, 'compare_*.json')))]
    S = {'experiment': M.EXPERIMENT, 'run_id': a.run_id, 'tests': {}}
    my_k = sorted({'%s (numba %s)' % (r.get('kernel', 'python'), (r.get('env') or {}).get('numba'))
                   if r.get('kernel') == 'numba' else r.get('kernel', 'python') for r in runs if r['label'] == 'MY'})
    my_jit = [r.get('jit_s') for r in runs if r['label'] == 'MY' and r.get('jit_s') is not None]
    md = ['# M-tests (%s) - %s: hb_runnable_v2 (P2) so voi hb_my_python (MY, pipeline v6-2026)'
          % (M.EXPERIMENT, a.run_id), '',
          'Kernel MY: %s; JIT %s s (nam trong load s cua MY). Kernel P2: igraph %s (C).'
          % (', '.join(my_k) or '-', ('%.2f-%.2f' % (min(my_jit), max(my_jit))) if my_jit else '-',
             (runs[0].get('env') or {}).get('igraph') if runs else '-'), '',
          'Ty so = MY / P2 (> 1: P2 nhanh hon). kernel P2 = calcShortestPathsSubset_v4 (tru ghi output). kernel MY: '
          'M1/M2/Mx = tong thoi gian tim duong cua v6 theo stopFr; M3 = wall cua Pool (gom cong metric va ghi file). '
          'prep MY = buoc 1 + buoc 2 (mot lan cho RUN_ID); prep P2 = addTransferEdgesAllStops.', '',
          '## Thoi gian va bo nho', '',
          '| Test | Ben | n | load s | prep s | kernel s | kernel s/stopFr | metric s (MY) | postproc s (MY) | '
          'tong (load+prep+kernel) s | maxRSS MiB |', '|---|---|---|---|---|---|---|---|---|---|---|']
    S['my_kernel'], S['my_jit_s'] = my_k, my_jit
    kc_path = os.path.join(roots['hb_my_python'], M.TESTS_SUBDIR['hb_my_python'], 'out', a.run_id, 'kernel_check.json')
    if os.path.isfile(kc_path):
        kc = M.load_json(kc_path)
        S['kernel_check'] = {k: kc.get(k) for k in ('ok', 'numba', 'jit_s', 'synthetic', 'real')}
        rl = kc.get('real') or {}
        ps = rl.get('per_search') or []
        at = md.index('## Thoi gian va bo nho')
        md[at:at] = ['Kiem kernel (m_kernel_check.py, truoc moi test): %s; tong hop %d lan tim kiem, %d lech; do thi that %d '
               'nguon, %d lech%s.' % ('DAT' if kc.get('ok') else 'KHONG DAT', kc['synthetic']['n_runs'],
                                      kc['synthetic']['n_mismatch'], len(ps), rl.get('n_mismatch', 0),
                                      '; python %.2f s, numba %.3f s moi lan tim kiem' % (
                                          sum(x['python_s'] for x in ps) / len(ps),
                                          sum(x['numba_s'] for x in ps) / len(ps)) if ps else ''), '']
    for tid in [t for t in M.TEST_IDS if any(r['test_id'] == t for r in runs)]:
        T = {}
        for lab in ('P2', 'MY'):
            rs = sorted([r for r in runs if r['test_id'] == tid and r['label'] == lab], key=lambda r: r['rep'])
            if not rs:
                continue
            g = lambda k: [r.get(k) for r in rs]
            n_fr = rs[0]['n_stopfr']
            tot = [(r.get('load_s') or 0) + (r.get('prep_s') or 0) + (r.get('kernel_s') or 0) for r in rs]
            T[lab] = {'reps': g('rep'), 'load_s': g('load_s'), 'prep_s': g('prep_s'), 'kernel_s': g('kernel_s'),
                      'metric_s': g('metric_s') if tid in M.SAMPLE_TESTS else g('metric_s_sum'),
                      'postproc_s': g('postproc_s'), 'total_s': tot, 'max_rss_mib': g('max_rss_mib'),
                      'max_rss_children_mib': g('max_rss_children_mib'), 'n_search': g('n_search'),
                      'workers': rs[0].get('workers'), 'sched': rs[0].get('sched'), 'n_stopfr': n_fr,
                      'n_stopto': rs[0]['n_stopto'], 'seed': rs[0]['seed'],
                      'prep_reused_from': rs[0].get('prep_reused_from'),
                      'commit': '%s@%s' % (rs[0]['repo'], rs[0]['commit_short'])}
            rss = max(x for x in g('max_rss_mib') if x is not None)
            if rs[0].get('max_rss_children_mib'):
                rss = max(rss, max(x for x in g('max_rss_children_mib') if x))
            md.append('| %s | %s (%s) | %d | %s | %s | %s | %s | %s | %s | %s | %.0f |' % (
                tid, lab, T[lab]['commit'], len(rs), fmt(*ms(g('load_s')), nd=1), fmt(*ms(g('prep_s')), nd=1),
                fmt(*ms(g('kernel_s')), nd=1), fmt(*ms([x / n_fr for x in g('kernel_s')]), nd=3),
                fmt(*ms(T[lab]['metric_s']), nd=1) if lab == 'MY' else '-',
                fmt(*ms(g('postproc_s')), nd=1) if lab == 'MY' else '-', fmt(*ms(tot), nd=1), rss))
            if tid in M.SAMPLE_TESTS:
                per = [p for r in rs for p in r.get('per_stopfr', [])]
                T[lab]['fit_time_vs_searches'] = fit(per)
        if 'P2' in T and 'MY' in T:
            for k in ('kernel_s', 'load_s', 'total_s'):
                T['ratio_my_over_p2_' + k] = ratio(T['MY'][k], T['P2'][k])
        T['compares'] = [{k: c.get(k) for k in ('p2_rep', 'my_rep', 'match', 'records_ok', 'exact_list_equal',
                                                'order_equal', 'n_p2', 'n_my', 'only_p2', 'only_my', 'n_diff_pairs',
                                                'field_diff', 'n_transfers_diff', 'paths', 'metrics', 'n_search_p2',
                                                'n_search_my', 'n_path', 'n_walk', 'manifest_errors', 'output_errors',
                                                'error')}
                         for c in cmps if c.get('test_id') == tid]
        T['all_match'] = bool(T['compares']) and all(c['match'] for c in T['compares'])
        S['tests'][tid] = T

    md += ['', '## Ty so MY / P2', '', '| Test | kernel (mean, [min, max]) | load | tong |', '|---|---|---|---|']
    f3 = lambda r: '-' if not r else '%.2f× [%.2f, %.2f]' % r
    for tid, T in S['tests'].items():
        if 'P2' in T and 'MY' in T:
            md.append('| %s | %s | %s | %s |' % (tid, f3(T['ratio_my_over_p2_kernel_s']),
                                                 f3(T['ratio_my_over_p2_load_s']), f3(T['ratio_my_over_p2_total_s'])))
    md += ['', '## Hoi quy thoi gian tung stopFr theo so lan tim kiem (s = a + b × n_search)', '',
           '| Test | Ben | a (s) | b (s / lan tim kiem) | R² | n |', '|---|---|---|---|---|---|']
    for tid, T in S['tests'].items():
        for lab in ('P2', 'MY'):
            f = T.get(lab, {}).get('fit_time_vs_searches')
            if f:
                md.append('| %s | %s | %.3f | %.3f | %.3f | %d |' % (tid, lab, f['a_s'], f['b_s_per_search'], f['r2'],
                                                                   f['n']))
    md += ['', '## Tinh dung (P2 so voi MY)', '',
           'Bat buoc: khoa, timeFr, timeTo, flag, nodeFr, nodeTo, len(path), pathHash; M1/M2/Mx them list record '
           'giong het, so transfer va dem betweenness / route usage tu path; metric (R2: so voi ham cua hb_runnable '
           'o rep 1; R3: dem suy tu record P2 o M3).', '',
           '| Test | P2 r | MY r | Ket qua | record | chi P2 / chi MY | cap lech | path trung | metric | cot metric lech |',
           '|---|---|---|---|---|---|---|---|---|---|']
    for tid, T in S['tests'].items():
        for c in T['compares']:
            p = c.get('paths') or {}
            mt = c.get('metrics')
            status = 'DAT' if c['match'] else ('KHONG SO' if (c.get('manifest_errors') or c.get('output_errors') or
                                                             c.get('error')) else 'SAI KHAC')
            mt_s = '-' if mt is None else ('DAT' if mt.get('ok') else 'SAI KHAC')
            bad = '-' if mt is None else ', '.join('%s:%d' % (k, v) for k, v in mt.get('diff', {}).items() if v) or '0'
            md.append('| %s | %s | %s | %s | %s | %s / %s | %s | %s (%s/%s) | %s | %s |' % (
                tid, c['p2_rep'], c['my_rep'], status, c.get('n_p2'), c.get('only_p2'), c.get('only_my'),
                c.get('n_diff_pairs'), '-' if p.get('share_identical') is None else '%.6f' % p['share_identical'],
                p.get('n_identical_hash'), p.get('n_sp_records'), mt_s, bad))
    md += ['', 'Cung may, cung moi truong, cung mau (file mau cua 2 repo giong het tung byte); M1/M2 1 process, chay '
           'xen ke doi thu tu moi lan lap; M3 cung so worker, cung lich. Output duoc bam sha256 khi chay xong va bam '
           'lai truoc khi so.']
    M.save_json(S, os.path.join(M.OUT_ROOT, a.run_id, 'm_summary.json'))
    with open(os.path.join(M.OUT_ROOT, a.run_id, 'm_summary.md'), 'w') as f:
        f.write('\n'.join(md) + '\n')
    print('\n'.join(md))


if __name__ == '__main__':
    main()
