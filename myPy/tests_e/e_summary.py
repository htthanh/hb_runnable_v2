"""E-tests (EXP-HB-008) - tong hop thoi gian, bo nho va ket qua so sanh cua mot RUN_ID. FILE NAY GIONG HET o 2 repo.
Doc manifest cua P2 (hb_runnable_v2) va HF moi (hb_fast_python, kernel dial; repo kia: chi doc) + cac compare_*.json.
Ghi out/<RUN_ID>/e_summary.json va e_summary.md cua repo dang chay.

Ty so thoi gian luon la HF / P2 (> 1: P2 nhanh hon). Khoang [min, max] = min(HF)/max(P2) .. max(HF)/min(P2).
Hoi quy tung stopFr (E1, E2): thoi_gian_stopFr = a + b * so_lan_tim_kiem, uoc luong rieng cho P2 va HF.
"""
import argparse
import glob
import os
import statistics as st

import numpy as np

import e_shared as C
from e_compare import TESTS_SUBDIR


def collect(root, repo, run_id):
    rows = []
    for mp in sorted(glob.glob(os.path.join(root, TESTS_SUBDIR[repo], 'out', run_id, '*', 'manifest.json'))):
        rows.append(C.load_json(mp))
    return rows


def ms(xs):
    xs = [x for x in xs if x is not None]
    if not xs:
        return None, None
    return st.mean(xs), (st.stdev(xs) if len(xs) > 1 else 0.0)


def fmt(m, s, nd=2):
    return '-' if m is None else ('%.*f ± %.*f' % (nd, m, nd, s))


def ratio(hf, p2):
    hf, p2 = [x for x in hf if x], [x for x in p2 if x]
    if not hf or not p2:
        return None, None, None
    return st.mean(hf) / st.mean(p2), min(hf) / max(p2), max(hf) / min(p2)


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
    C.check_run_id(a.run_id)
    me = C.repo_identity(allow_dirty=True)
    other_root = C.read_only_other_repo(a.other_root, '--other-root')
    other = C.repo_identity(root=other_root, allow_dirty=True)
    roots = {me['repo']: C.REPO_ROOT, other['repo']: other_root}
    runs = collect(roots['hb_runnable_v2'], 'hb_runnable_v2', a.run_id) + \
        collect(roots['hb_fast_python'], 'hb_fast_python', a.run_id)
    cmps = [C.load_json(p) for p in sorted(glob.glob(os.path.join(C.OUT_ROOT, a.run_id, 'compare_*.json')))]
    S = {'experiment': C.EXPERIMENT, 'run_id': a.run_id, 'tests': {}}
    hf_algo = sorted({'%s%s' % (r.get('sp_algo'), ('-' + r['dial_order']) if r.get('dial_order') else '')
                      for r in runs if r.get('label') == 'HF'})
    md = ['# E-tests (EXP-HB-008) - %s: hb_runnable_v2 (P2) so voi hb_fast_python moi (HF, kernel %s)'
          % (a.run_id, ', '.join(hf_algo)), '',
          'Ty so = HF / P2 (> 1: P2 nhanh hon). kernel = ham buoc 5 (khong gom ghi output); kernel_adj (HF) = kernel '
          'tru phan viec HF lam them (path_hash, betweenness, route usage).', '',
          '## Thoi gian va bo nho', '',
          '| Test | Ben | n | load s | prep s | kernel s | kernel_adj s | kernel s/stopFr | tong (load+prep+kernel) s | maxRSS MiB |',
          '|---|---|---|---|---|---|---|---|---|---|']
    for tid in [t for t in C.TEST_IDS if any(r['test_id'] == t for r in runs)]:
        T = {}
        for lab in ('P2', 'HF'):
            rs = sorted([r for r in runs if r['test_id'] == tid and r['label'] == lab], key=lambda r: r['rep'])
            if not rs:
                continue
            g = lambda k: [r.get(k) for r in rs]
            adj = g('kernel_adj_s') if lab == 'HF' else g('kernel_s')
            n_fr = rs[0]['n_stopfr']
            T[lab] = {'reps': g('rep'), 'load_s': g('load_s'), 'prep_s': g('prep_s'), 'kernel_s': g('kernel_s'),
                      'kernel_adj_s': adj, 'total_wall_s': g('total_wall_s'), 'max_rss_mib': g('max_rss_mib'),
                      'max_rss_children_mib': g('max_rss_children_mib'), 'n_search': g('n_search'),
                      'workers': rs[0].get('workers'), 'sched': rs[0].get('sched'), 'n_stopfr': n_fr,
                      'n_stopto': rs[0]['n_stopto'], 'seed': rs[0]['seed'],
                      'commit': '%s@%s' % (rs[0]['repo'], rs[0]['commit_short'])}
            rss = max(x for x in g('max_rss_mib') if x is not None)
            if rs[0].get('max_rss_children_mib'):
                rss = max(rss, max(x for x in g('max_rss_children_mib') if x))
            md.append('| %s | %s (%s) | %d | %s | %s | %s | %s | %s | %s | %.0f |' % (
                tid, lab, T[lab]['commit'], len(rs), fmt(*ms(g('load_s')), nd=1), fmt(*ms(g('prep_s')), nd=1),
                fmt(*ms(g('kernel_s')), nd=1), fmt(*ms(adj), nd=1),
                fmt(*ms([x / n_fr for x in g('kernel_s')]), nd=3), fmt(*ms(g('total_wall_s')), nd=1), rss))
            if tid in C.SAMPLE_TESTS:
                per = [p for r in rs for p in r.get('per_stopfr', [])]
                T[lab]['fit_time_vs_searches'] = fit(per)
                T[lab]['per_stopfr_r1'] = rs[0].get('per_stopfr', [])
        if 'P2' in T and 'HF' in T:
            for k in ('kernel_s', 'kernel_adj_s', 'load_s', 'prep_s', 'total_wall_s'):
                T['ratio_hf_over_p2_' + k] = ratio(T['HF'][k], T['P2'][k])
        T['compares'] = [{k: c.get(k) for k in ('p2_rep', 'hf_rep', 'match', 'hf_sp_algo', 'hf_dial_order',
                                                'order_equal', 'exact_list_equal', 'n_p2', 'n_hf', 'only_p2',
                                                'only_hf', 'n_required_diff_pairs', 'n_transfers_diff', 'paths',
                                                'betweenness_counts', 'route_counts', 'n_search_p2', 'n_search_hf',
                                                'n_path', 'n_walk', 'manifest_errors')}
                         for c in cmps if c.get('test_id') == tid]
        T['all_match'] = bool(T['compares']) and all(c['match'] for c in T['compares'])
        S['tests'][tid] = T

    md += ['', '## Ty so HF / P2', '', '| Test | kernel (mean, [min, max]) | kernel_adj | load | prep | tong |',
           '|---|---|---|---|---|---|']
    f3 = lambda r: '-' if not r or r[0] is None else '%.2f× [%.2f, %.2f]' % r
    for tid, T in S['tests'].items():
        if 'P2' in T and 'HF' in T:
            md.append('| %s | %s | %s | %s | %s | %s |' % (tid, f3(T['ratio_hf_over_p2_kernel_s']),
                      f3(T['ratio_hf_over_p2_kernel_adj_s']), f3(T['ratio_hf_over_p2_load_s']),
                      f3(T['ratio_hf_over_p2_prep_s']), f3(T['ratio_hf_over_p2_total_wall_s'])))
    md += ['', '## Hoi quy thoi gian tung stopFr theo so lan tim kiem (s = a + b × n_search)', '',
           '| Test | Ben | a (s) | b (s / lan tim kiem) | R² | n |', '|---|---|---|---|---|---|']
    for tid, T in S['tests'].items():
        for lab in ('P2', 'HF'):
            f = T.get(lab, {}).get('fit_time_vs_searches')
            if f:
                md.append('| %s | %s | %.3f | %.3f | %.3f | %d |' % (tid, lab, f['a_s'], f['b_s_per_search'], f['r2'],
                                                                   f['n']))
    md += ['', '## Tinh dung (P2 so voi HF moi)', '',
           'Bat buoc: khoa, thu tu (E1/E2/Ex), timeFr, timeTo, flag, nodeFr, nodeTo, so transfer cua path (E1/E2/Ex). '
           'Bao cao: ty le path trung, do lech dem betweenness / route usage tren mau.', '',
           '| Test | P2 r | HF r | Ket qua (bat buoc) | record | chi P2 / chi HF | cap lech bat buoc | so transfer lech | '
           'path trung | betweenness L1 rel (rho) | route L1 rel | n_search P2 / HF |',
           '|---|---|---|---|---|---|---|---|---|---|---|---|']
    f4 = lambda x: '-' if x is None else '%.4f' % x
    for tid, T in S['tests'].items():
        for c in T['compares']:
            p = c.get('paths') or {}
            bcd = c.get('betweenness_counts') or {}
            rcd = c.get('route_counts') or {}
            md.append('| %s | %s | %s | %s | %s | %s / %s | %s | %s | %s (%s/%s) | %s (%s) | %s | %s / %s |' % (
                tid, c['p2_rep'], c['hf_rep'], 'DAT' if c['match'] else ('KHONG SO' if c.get('manifest_errors')
                                                                        else 'SAI KHAC'),
                c.get('n_p2'), c.get('only_p2'), c.get('only_hf'), c.get('n_required_diff_pairs'),
                c.get('n_transfers_diff', '-'), f4(p.get('share_identical')), p.get('n_identical_hash'),
                p.get('n_sp_records'), f4(bcd.get('l1_rel')), f4(bcd.get('spearman_rho')), f4(rcd.get('l1_rel')),
                c.get('n_search_p2'), c.get('n_search_hf')))
    md += ['', 'Cung may, cung moi truong, cung mau (file mau cua 2 repo giong het tung byte); E1/E2 1 process, chay '
           'xen ke doi thu tu moi lan lap; E3 cung so worker, lich dong ca 2 ben. Khong gom buoc 6. So lieu phu '
           '(so transfer, dem betweenness / route usage) tinh sau kernel, khong tinh vao thoi gian.']
    C.save_json(S, os.path.join(C.OUT_ROOT, a.run_id, 'e_summary.json'))
    with open(os.path.join(C.OUT_ROOT, a.run_id, 'e_summary.md'), 'w') as f:
        f.write('\n'.join(md) + '\n')
    print('\n'.join(md))


if __name__ == '__main__':
    main()
