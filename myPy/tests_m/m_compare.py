"""M-tests (EXP-HB-009) - so output cua P2 (hb_runnable_v2) va MY (hb_my_python, pipeline v6-2026) tren cung mau.
FILE NAY GIONG HET o 2 repo. Doc output cua repo kia o che do chi doc (--other-root); ghi ket qua vao
out/<RUN_ID>/compare_<test>_P2r<i>_MYr<j>.json cua repo dang chay.

Truoc khi so (exit 3 neu sai, KHONG so):
  - manifest hai ben ton tai, dung repo/label, trung run_id, test_id, seed, window, sha256 mau, allStops, so stop;
  - cung host/platform/python/numpy/pandas/cpu_count; khong repo nao co file da track bi sua;
  - 5 input chung (GttTransit_v2, dfNdDetails_v2, dfAllTransfers, stopPairsDist, ndIDict_v2) cung sha256 hai ben;
  - bam lai moi file output ghi trong manifest (outputs_sha256): file thieu hoac da doi => khong so.
Hop dong (BAT BUOC, exit 1 neu sai):
  R1 record: cung tap khoa (stopFr, stopTo), khong trung khoa; timeFr, timeTo, flag, nodeFr, nodeTo, len(path),
     pathHash trung tung khoa. M1/M2/Mx them: list record giong het (ca thu tu va path), so transfer cua path trung,
     dem betweenness / route usage tu path (counts.json) trung.
  R2 metric (M1/M2/Mx, cap rep co metrics_ref.json cua P2): so voi ket qua cac ham metric cua hb_runnable
     (calcProxDensity, calcBetwCentral) tren record P2: frV_*, toV_* (6 danh muc) bang nhau tuyet doi; n_frV_*,
     n_toV_*, so path qua stop bang nhau; normBetwCentral = so path / ((N-1)(N-2)) bang nhau; avgDist_* sai so
     tuong doi <= 1e-9 (thu tu cong co the khac); N hai ben bang nhau.
  R3 metric (M3): dem ProxDens va tong stopPairsDist suy tu record P2 (dinh nghia calcProxDensity /
     calcDistanceDistrib, m_shared.derived_counts_from_arrays) so voi stop_attribs cua MY: n_frV_*, n_toV_* bang nhau,
     avgDist_* sai so tuong doi <= 1e-9. Betweenness o M3 khong so truc tiep (can duyet 17,66 trieu path); suy ra tu
     R1 (pathHash trung) + R2 (cung code dem tren M1/M2) - ghi ro la suy luan bac cau.
Exit: 0 dat, 1 sai khac, 3 khong so (manifest/input/output khong hop le).
"""
import argparse
import glob
import os
import pickle
import sys

import numpy as np

import m_shared as M


def run_path(root, repo, run_id, test_id, label, rep):
    return os.path.join(root, M.TESTS_SUBDIR[repo], 'out', run_id, '%s_%s_r%d' % (test_id, label, rep))


def check_manifests(mp2, mmy):
    errs = []
    if mp2.get('label') != 'P2' or mp2.get('repo') != 'hb_runnable_v2':
        errs.append('ben P2 khong phai hb_runnable_v2/P2')
    if mmy.get('label') != 'MY' or mmy.get('repo') != 'hb_my_python':
        errs.append('ben MY khong phai hb_my_python/MY')
    for k in ('experiment', 'run_id', 'test_id', 'seed', 'window', 'sample_sha256', 'allstops_sha256', 'n_stopfr',
              'n_stopto'):
        if mp2.get(k) != mmy.get(k):
            errs.append('lech %s: %r vs %r' % (k, mp2.get(k), mmy.get(k)))
    for k in M.ENV_KEYS_MUST_MATCH:
        if mp2['env'].get(k) != mmy['env'].get(k):
            errs.append('lech env.%s: %r vs %r' % (k, mp2['env'].get(k), mmy['env'].get(k)))
    for m in (mp2, mmy):
        if m.get('dirty_tracked_files'):
            errs.append('%s co file da track bi sua: %s' % (m['repo'], m['dirty_tracked_files']))
    for fn in M.COMMON_INPUTS:
        a, b = mp2.get('inputs_sha256', {}).get(fn), mmy.get('inputs_sha256', {}).get(fn)
        if not a or a != b:
            errs.append('input %s: sha256 P2 %s vs MY %s' % (fn, (a or '-')[:12], (b or '-')[:12]))
    return errs


def by_key_arrays(A):
    key = A['stopFr'].astype(np.int64) * 1000003 + A['stopTo'].astype(np.int64)
    o = np.argsort(key, kind='stable')
    return key[o], {k: np.asarray(A[k])[o] for k in M.ARRAY_FIELDS}


def compare_arrays(A, B):
    """A = P2, B = MY. Moi truong la bat buoc."""
    ka, fa = by_key_arrays(A)
    kb, fb = by_key_arrays(B)
    common, ia, ib = np.intersect1d(ka, kb, assume_unique=False, return_indices=True)
    res = {'n_p2': int(len(ka)), 'n_my': int(len(kb)), 'dup_p2': int(len(ka) - len(np.unique(ka))),
           'dup_my': int(len(kb) - len(np.unique(kb))), 'only_p2': int(len(ka) - len(common)),
           'only_my': int(len(kb) - len(common)), 'field_diff': {}}
    bad = np.zeros(len(common), dtype=bool)
    for k in M.REQUIRED_FIELDS:
        d = fa[k][ia].astype(np.uint64) != fb[k][ib].astype(np.uint64)
        res['field_diff'][k] = int(d.sum())
        bad |= d
    res['n_diff_pairs'] = int(bad.sum())
    if bad.any():
        j = np.nonzero(bad)[0][:10]
        res['examples'] = [{'key': [int(common[x]) // 1000003, int(common[x]) % 1000003],
                            **{k: [int(fa[k][ia[x]]), int(fb[k][ib[x]])] for k in M.ARRAY_FIELDS}} for x in j]
    sp = fa['flag'][ia] == -2
    same = fa['pathHash'][ia][sp] == fb['pathHash'][ib][sp]
    res['paths'] = {'n_sp_records': int(sp.sum()), 'n_identical_hash': int(same.sum()),
                    'share_identical': float(same.mean()) if sp.any() else 1.0}
    res['records_ok'] = bool(res['dup_p2'] == 0 and res['dup_my'] == 0 and res['only_p2'] == 0 and
                             res['only_my'] == 0 and res['n_diff_pairs'] == 0 and res['n_p2'] == res['n_my'])
    return res


def load_full(folder, label):
    parts = sorted(glob.glob(os.path.join(folder, 'shortestPaths_*.pkl')))
    if not parts:
        raise SystemExit('ERROR: khong co shortestPaths_*.pkl trong %s' % folder)
    acc = {}
    for i, p in enumerate(parts):
        with open(p, 'rb') as f:
            A = M.records_to_arrays(pickle.load(f))
        for k, v in A.items():
            acc.setdefault(k, []).append(v)
        if (i + 1) % 50 == 0 or i + 1 == len(parts):
            print('[cmp] %s %d/%d file' % (label, i + 1, len(parts)), flush=True)
    return {k: np.concatenate(v) for k, v in acc.items()}, len(parts)


def compare_sample_records(d2, dm):
    p2 = pickle.load(open(os.path.join(d2, 'shortestPaths_0.pkl'), 'rb'))
    my = pickle.load(open(os.path.join(dm, 'shortestPaths_m', 'shortestPaths_0.pkl'), 'rb'))
    res = compare_arrays(M.records_to_arrays(p2), M.records_to_arrays(my))
    norm = lambda rs: [[int(r[0]), int(r[1]), int(r[2]), int(r[3]), [int(v) for v in r[4]], int(r[5])] for r in rs]
    res['exact_list_equal'] = norm(p2) == norm(my)
    res['order_equal'] = [(r[0], r[1]) for r in p2] == [(r[0], r[1]) for r in my]
    res['n_path'] = sum(1 for r in p2 if r[5] == -2)
    res['n_walk'] = sum(1 for r in p2 if r[5] == -1)
    m2 = np.load(os.path.join(d2, 'path_metrics.npz'))
    mm = np.load(os.path.join(dm, 'path_metrics.npz'))
    t2 = {(int(a), int(b)): int(c) for a, b, c in zip(m2['stopFr'], m2['stopTo'], m2['n_transfers'])}
    tm = {(int(a), int(b)): int(c) for a, b, c in zip(mm['stopFr'], mm['stopTo'], mm['n_transfers'])}
    res['n_transfers_diff'] = sum(1 for k, v in t2.items() if tm.get(k) != v) + sum(1 for k in tm if k not in t2)
    c2 = M.load_json(os.path.join(d2, 'counts.json'))
    cm = M.load_json(os.path.join(dm, 'counts.json'))
    res['betweenness_counts'] = M.count_deviation(c2['bc'], cm['bc'])
    res['route_counts'] = M.count_deviation(c2['rc'], cm['rc'])
    res['records_ok'] = bool(res['records_ok'] and res['exact_list_equal'] and res['order_equal'] and
                             res['n_transfers_diff'] == 0 and res['betweenness_counts']['n_keys_diff'] == 0 and
                             res['route_counts']['n_keys_diff'] == 0)
    return res


def compare_metrics_ref(ref, attrs, n_my):
    """R2: metrics_ref.json (ham cua hb_runnable tren record P2) vs stop_attribs cua MY."""
    out = {'N_p2': ref['N'], 'N_my': n_my, 'diff': {}, 'examples': []}
    per = ref['per_stop']
    rows = {s: i for i, s in enumerate(attrs['StationId'])}
    stops = sorted(set(int(s) for s in per) | set(rows))
    missing = [s for s in stops if str(s) not in per or s not in rows]
    out['missing_stops'] = len(missing)
    exact_cols = ['frV_%s' % c for c in M.ALL_CATS] + ['toV_%s' % c for c in M.ALL_CATS] + \
                 ['n_frV_%s' % c for c in M.ALL_CATS] + ['n_toV_%s' % c for c in M.ALL_CATS] + ['n_paths_via_stop']
    rel_cols = ['avgDist_ndfrV_%s' % c for c in M.ALL_CATS] + ['avgDist_ndtoV_%s' % c for c in M.ALL_CATS]
    bc_den = (ref['N'] - 1) * (ref['N'] - 2)
    for col in exact_cols + rel_cols + ['normBetwCentral']:
        out['diff'][col] = 0
    for s in stops:
        if s in missing:
            continue
        e, i = per[str(s)], rows[s]
        checks = [(c, float(e[c]), attrs[c][i], c in rel_cols) for c in exact_cols + rel_cols]
        checks.append(('normBetwCentral', e['n_paths_via_stop'] / bc_den, attrs['normBetwCentral'][i], False))
        for c, a, b, rel in checks:
            ok = M.close_rel(a, b) if rel else (a == b)
            if not ok:
                out['diff'][c] += 1
                if len(out['examples']) < 20:
                    out['examples'].append({'stop': s, 'col': c, 'p2_hb': a, 'my': b})
    out['ok'] = bool(ref['N'] == n_my and not missing and not any(out['diff'].values()))
    return out


def spd_matrix_from_pickle(path, stops):
    with open(path, 'rb') as f:
        raw = pickle.load(f)
    idx = {int(s): i for i, s in enumerate(stops)}
    m = np.full((len(stops), len(stops)), np.nan)
    for k, v in raw.items():
        a, b = k.split('_')
        i, j = idx.get(int(a)), idx.get(int(b))
        if i is not None and j is not None:
            m[i, j] = v
    return m


def compare_metrics_derived(A_p2, attrs, spd_path, n_my):
    """R3: dem ProxDens / tong stopPairsDist suy tu record P2 vs stop_attribs cua MY."""
    stops = [int(s) for s in attrs['StationId']]
    spd = spd_matrix_from_pickle(spd_path, stops)
    D = M.derived_counts_from_arrays(A_p2, stops, spd)
    out = {'N_my': n_my, 'diff': {}, 'examples': []}
    for cat in M.ALL_CATS:
        for side in ('fr', 'to'):
            cnt, dsum = D[(side, cat)]
            my_n = np.asarray(attrs['n_%sV_%s' % (side, cat)])
            my_avg = np.asarray(attrs['avgDist_nd%sV_%s' % (side, cat)])
            dn = np.nonzero(cnt != my_n)[0]
            out['diff']['n_%sV_%s' % (side, cat)] = int(len(dn))
            ref_avg = np.where(cnt > 0, dsum / np.maximum(cnt, 1) * 1e-3, np.nan)
            da = [i for i in range(len(stops)) if not M.close_rel(float(ref_avg[i]), float(my_avg[i]))]
            out['diff']['avgDist_nd%sV_%s' % (side, cat)] = len(da)
            for i in list(dn[:5]) + da[:5]:
                if len(out['examples']) < 20:
                    out['examples'].append({'stop': stops[i], 'cat': cat, 'side': side, 'p2_n': int(cnt[i]),
                                            'my_n': int(my_n[i]), 'p2_avg': float(ref_avg[i]),
                                            'my_avg': float(my_avg[i])})
    out['betweenness'] = 'khong so truc tiep o M3 (suy ra tu R1 + R2, bac cau)'
    out['ok'] = not any(out['diff'].values())
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--run-id', required=True)
    ap.add_argument('--test-id', required=True, choices=M.TEST_IDS)
    ap.add_argument('--p2-rep', type=int, required=True)
    ap.add_argument('--my-rep', type=int, required=True)
    ap.add_argument('--other-root', required=True, help='thu muc goc cua repo kia (chi doc)')
    a = ap.parse_args()
    M.check_run_id(a.run_id)
    me = M.repo_identity()
    other_root = M.read_only_other_repo(a.other_root, '--other-root')
    other = M.repo_identity(root=other_root, allow_dirty=True)
    roots = {me['repo']: M.REPO_ROOT, other['repo']: other_root}
    if set(roots) != {'hb_runnable_v2', 'hb_my_python'}:
        raise SystemExit('ERROR: can mot repo hb_runnable_v2 va mot repo hb_my_python')
    d2 = run_path(roots['hb_runnable_v2'], 'hb_runnable_v2', a.run_id, a.test_id, 'P2', a.p2_rep)
    dm = run_path(roots['hb_my_python'], 'hb_my_python', a.run_id, a.test_id, 'MY', a.my_rep)
    res = {'experiment': M.EXPERIMENT, 'run_id': a.run_id, 'test_id': a.test_id, 'p2_rep': a.p2_rep,
           'my_rep': a.my_rep, 'p2_dir': d2, 'my_dir': dm}
    out = os.path.join(M.OUT_ROOT, a.run_id, 'compare_%s_P2r%d_MYr%d.json' % (a.test_id, a.p2_rep, a.my_rep))
    M.require_inside(out, 'out')

    def refuse(msg_key, msg):
        res.update({'match': False, msg_key: msg})
        M.save_json(res, out)
        print('KET QUA: KHONG SO - %s' % (msg if isinstance(msg, str) else '; '.join(msg)))
        sys.exit(3)

    for d in (d2, dm):
        if not os.path.isfile(os.path.join(d, 'manifest.json')):
            refuse('error', 'thieu manifest.json trong %s' % d)
    m2, mm = M.load_json(os.path.join(d2, 'manifest.json')), M.load_json(os.path.join(dm, 'manifest.json'))
    errs = check_manifests(m2, mm)
    if errs:
        refuse('manifest_errors', errs)
    errs = M.verify_outputs(d2, m2) + M.verify_outputs(dm, mm)
    if errs:
        refuse('output_errors', errs)
    res['n_search_p2'] = m2.get('n_search')
    res['n_search_my'] = mm.get('n_search')
    attrs = M.read_stop_attribs_csv(os.path.join(dm, mm['stop_attribs']))

    if a.test_id in M.SAMPLE_TESTS:
        res.update(compare_sample_records(d2, dm))
        if m2.get('metric_ref'):
            ref = M.load_json(os.path.join(d2, 'metrics_ref.json'))
            res['metrics'] = compare_metrics_ref(ref, attrs, mm['N'])
            res['metrics']['reference'] = 'ham cua hb_runnable (ttgPostprocMultip, sha256 %s) tren record P2' % \
                                          ref['ttgPostprocMultip_sha256'][:12]
        else:
            res['metrics'] = None
    else:
        A, n2 = load_full(d2, 'P2')
        B, nm = load_full(os.path.join(dm, 'shortestPaths_m'), 'MY')
        res['p2_files'], res['my_files'] = n2, nm
        res.update(compare_arrays(A, B))
        res['n_path'] = int((A['flag'] == -2).sum())
        res['n_walk'] = int((A['flag'] == -1).sum())
        spd_path = os.path.join(roots['hb_runnable_v2'], 'myPy', 'outputs', 'pickles', 'stopPairsDist.pkl')
        res['metrics'] = compare_metrics_derived(A, attrs, spd_path, mm['N'])
        res['metrics']['reference'] = 'dem suy tu record P2 (dinh nghia calcProxDensity / calcDistanceDistrib)'
    res['match'] = bool(res['records_ok'] and (res['metrics'] is None or res['metrics']['ok']))
    M.save_json(res, out)
    print('[cmp] %s P2 r%d vs MY r%d: P2 %d, MY %d record; chi P2 %d, chi MY %d; truong lech %s; path trung %.6f (%d/%d)'
          % (a.test_id, a.p2_rep, a.my_rep, res['n_p2'], res['n_my'], res['only_p2'], res['only_my'],
             res['field_diff'], res['paths']['share_identical'], res['paths']['n_identical_hash'],
             res['paths']['n_sp_records']))
    if res['metrics'] is not None:
        print('[cmp] metric (%s): %s; cot lech %s' % (res['metrics']['reference'],
                                                      'DAT' if res['metrics']['ok'] else 'SAI KHAC',
                                                      {k: v for k, v in res['metrics']['diff'].items() if v}))
    print('KET QUA: %s' % ('DAT (trung 100%)' if res['match'] else 'SAI KHAC'))
    sys.exit(0 if res['match'] else 1)


if __name__ == '__main__':
    main()
