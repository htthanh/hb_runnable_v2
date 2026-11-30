"""E-tests (EXP-HB-008) - so output buoc 5 cua P2 (hb_runnable_v2) va HF moi (hb_fast_python, kernel dial) tren cung
mau. FILE NAY GIONG HET o 2 repo. Doc output cua repo kia o che do chi doc (--other-root); ghi ket qua vao
out/<RUN_ID>/compare_<test>_P2r<i>_HFr<j>.json cua repo dang chay.

Hop dong (hb_fast_python/docs/DIAL.md muc 4):
  BAT BUOC (exit 1 neu sai): cung tap khoa (stopFr, stopTo), khong trung khoa; timeFr, timeTo, flag, nodeFr, nodeTo
    trung tung khoa. E1/E2/Ex them: thu tu record trung (list khoa giong het thu tu) va so transfer cua path trung
    (n_transfers tu path_metrics.npz cua moi ben).
  BAO CAO (khong bat buoc): ty le path trung (E1/E2/Ex so truc tiep list node; E3 so pathHash), phan bo chenh lech
    do dai path; E1/E2/Ex: do lech dem betweenness va route usage tren mau (counts.json cua moi ben).
Exit: 0 dat hop dong, 1 sai khac o truong bat buoc, 3 manifest khong khop (khong so).
"""
import argparse
import glob
import os
import pickle
import sys

import numpy as np

import e_shared as E

TESTS_SUBDIR = {'hb_runnable_v2': os.path.join('myPy', 'tests_e'), 'hb_fast_python': 'tests_e'}


def run_path(root, repo, run_id, test_id, label, rep):
    return os.path.join(root, TESTS_SUBDIR[repo], 'out', run_id, '%s_%s_r%d' % (test_id, label, rep))


def check_manifests(mp2, mhf):
    errs = []
    if mp2.get('label') != 'P2' or mp2.get('repo') != 'hb_runnable_v2':
        errs.append('ben P2 khong phai hb_runnable_v2/P2')
    if mhf.get('label') != 'HF' or mhf.get('repo') != 'hb_fast_python':
        errs.append('ben HF khong phai hb_fast_python/HF')
    if not mhf.get('sp_algo'):
        errs.append('manifest HF thieu sp_algo (khong phai hb_fast_python >= v0.2.0)')
    for k in ('experiment', 'run_id', 'test_id', 'seed', 'window', 'sample_sha256', 'allstops_sha256', 'n_stopfr',
              'n_stopto'):
        if mp2.get(k) != mhf.get(k):
            errs.append('lech %s: %r vs %r' % (k, mp2.get(k), mhf.get(k)))
    for k in E.ENV_KEYS_MUST_MATCH:
        if mp2['env'].get(k) != mhf['env'].get(k):
            errs.append('lech env.%s: %r vs %r' % (k, mp2['env'].get(k), mhf['env'].get(k)))
    for m in (mp2, mhf):
        if m.get('dirty_tracked_files'):
            errs.append('%s co file da track bi sua: %s' % (m['repo'], m['dirty_tracked_files']))
    if mp2.get('inputs_sha256', {}).get('stopPairsDist.pkl') != mhf.get('inputs_sha256', {}).get('stopPairsDist.pkl'):
        errs.append('stopPairsDist.pkl cua 2 repo khac sha256')
    return errs


def by_key_arrays(A):
    key = A['stopFr'].astype(np.int64) * 1000003 + A['stopTo'].astype(np.int64)
    o = np.argsort(key, kind='stable')
    return key[o], {k: np.asarray(A[k])[o] for k in E.ARRAY_FIELDS}


def compare_arrays(A, B):
    """A = P2, B = HF. Truong bat buoc va truong bao cao, theo khoa."""
    ka, fa = by_key_arrays(A)
    kb, fb = by_key_arrays(B)
    common, ia, ib = np.intersect1d(ka, kb, assume_unique=False, return_indices=True)
    res = {'n_p2': int(len(ka)), 'n_hf': int(len(kb)), 'dup_p2': int(len(ka) - len(np.unique(ka))),
           'dup_hf': int(len(kb) - len(np.unique(kb))), 'only_p2': int(len(ka) - len(common)),
           'only_hf': int(len(kb) - len(common)), 'required_field_diff': {}, 'reported_field_diff': {}}
    bad = np.zeros(len(common), dtype=bool)
    for k in E.REQUIRED_FIELDS:
        d = fa[k][ia].astype(np.uint64) != fb[k][ib].astype(np.uint64)
        res['required_field_diff'][k] = int(d.sum())
        bad |= d
    res['n_required_diff_pairs'] = int(bad.sum())
    if bad.any():
        j = np.nonzero(bad)[0][:10]
        res['examples_required'] = [{'key': int(common[x]), **{k: [int(fa[k][ia[x]]), int(fb[k][ib[x]])]
                                                              for k in E.ARRAY_FIELDS}} for x in j]
    for k in E.REPORTED_FIELDS:
        res['reported_field_diff'][k] = int((fa[k][ia].astype(np.uint64) != fb[k][ib].astype(np.uint64)).sum())
    sp = fa['flag'][ia] == -2
    same = fa['pathHash'][ia][sp] == fb['pathHash'][ib][sp]
    dlen = (fb['pathLen'][ib][sp].astype(np.int64) - fa['pathLen'][ia][sp].astype(np.int64))[~same]
    vals, cnts = np.unique(dlen, return_counts=True)
    res['paths'] = {'n_sp_records': int(sp.sum()), 'n_identical_hash': int(same.sum()),
                    'share_identical': float(same.mean()) if sp.any() else 1.0,
                    'pathlen_diff_hist_hf_minus_p2': {str(int(v)): int(c) for v, c in zip(vals, cnts)}}
    res['required_ok'] = bool(res['dup_p2'] == 0 and res['dup_hf'] == 0 and res['only_p2'] == 0 and
                              res['only_hf'] == 0 and res['n_required_diff_pairs'] == 0 and
                              res['n_p2'] == res['n_hf'])
    return res


def load_p2_full(d):
    parts = sorted(glob.glob(os.path.join(d, 'shortestPaths_*.pkl')))
    if not parts:
        raise SystemExit('ERROR: khong co shortestPaths_*.pkl trong %s' % d)
    acc = {}
    for i, p in enumerate(parts):
        with open(p, 'rb') as f:
            recs = pickle.load(f)
        A = E.records_to_arrays(recs)
        for k, v in A.items():
            acc.setdefault(k, []).append(v)
        if (i + 1) % 50 == 0 or i + 1 == len(parts):
            print('[cmp] P2 %d/%d file' % (i + 1, len(parts)), flush=True)
    return {k: np.concatenate(v) for k, v in acc.items()}, len(parts)


def compare_sample(d2, dh):
    p2 = pickle.load(open(os.path.join(d2, 'shortestPaths_0.pkl'), 'rb'))
    hf = pickle.load(open(os.path.join(dh, 'shortestPaths_0.pkl'), 'rb'))
    res = compare_arrays(E.records_to_arrays(p2), E.records_to_arrays(hf))
    # thu tu record (bat buoc) va path so truc tiep (bao cao)
    res['order_equal'] = [(r[0], r[1]) for r in p2] == [(r[0], r[1]) for r in hf]
    res['exact_list_equal'] = (p2 == hf)
    mp = {(r[0], r[1]): r[4] for r in p2}
    res['path_diff_direct'] = sum(1 for r in hf if (r[0], r[1]) in mp and mp[(r[0], r[1])] != r[4])
    res['n_path'] = sum(1 for r in p2 if r[5] == -2)
    res['n_walk'] = sum(1 for r in p2 if r[5] == -1)
    # so transfer cua path (bat buoc): path_metrics.npz cua moi ben, theo thu tu record cua ben do
    m2 = np.load(os.path.join(d2, 'path_metrics.npz'))
    mh = np.load(os.path.join(dh, 'path_metrics.npz'))
    t2 = {(int(a), int(b)): int(c) for a, b, c in zip(m2['stopFr'], m2['stopTo'], m2['n_transfers'])}
    th = {(int(a), int(b)): int(c) for a, b, c in zip(mh['stopFr'], mh['stopTo'], mh['n_transfers'])}
    res['n_transfers_diff'] = sum(1 for k, v in t2.items() if th.get(k) != v) + sum(1 for k in th if k not in t2)
    vals, cnts = np.unique(np.fromiter((v for v in t2.values() if v >= 0), dtype=np.int64), return_counts=True)
    res['n_transfers_hist_p2'] = {str(int(v)): int(c) for v, c in zip(vals, cnts)}
    # do lech dem betweenness / route usage tren mau (bao cao)
    c2 = E.load_json(os.path.join(d2, 'counts.json'))
    ch = E.load_json(os.path.join(dh, 'counts.json'))
    res['betweenness_counts'] = E.count_deviation(c2['bc'], ch['bc'])
    res['route_counts'] = E.count_deviation(c2['rc'], ch['rc'])
    res['required_ok'] = bool(res['required_ok'] and res['order_equal'] and res['n_transfers_diff'] == 0)
    return res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--run-id', required=True)
    ap.add_argument('--test-id', required=True, choices=E.TEST_IDS)
    ap.add_argument('--p2-rep', type=int, required=True)
    ap.add_argument('--hf-rep', type=int, required=True)
    ap.add_argument('--other-root', required=True, help='thu muc goc cua repo kia (chi doc)')
    a = ap.parse_args()
    E.check_run_id(a.run_id)
    me = E.repo_identity()
    other_root = E.read_only_other_repo(a.other_root, '--other-root')
    other = E.repo_identity(root=other_root, allow_dirty=True)
    roots = {me['repo']: E.REPO_ROOT, other['repo']: other_root}
    if set(roots) != {'hb_runnable_v2', 'hb_fast_python'}:
        raise SystemExit('ERROR: can mot repo hb_runnable_v2 va mot repo hb_fast_python')
    d2 = run_path(roots['hb_runnable_v2'], 'hb_runnable_v2', a.run_id, a.test_id, 'P2', a.p2_rep)
    dh = run_path(roots['hb_fast_python'], 'hb_fast_python', a.run_id, a.test_id, 'HF', a.hf_rep)
    res = {'experiment': E.EXPERIMENT, 'run_id': a.run_id, 'test_id': a.test_id, 'p2_rep': a.p2_rep,
           'hf_rep': a.hf_rep, 'p2_dir': d2, 'hf_dir': dh}
    out = os.path.join(E.OUT_ROOT, a.run_id, 'compare_%s_P2r%d_HFr%d.json' % (a.test_id, a.p2_rep, a.hf_rep))
    E.require_inside(out, 'out')
    for d in (d2, dh):
        if not os.path.isfile(os.path.join(d, 'manifest.json')):
            res.update({'match': False, 'error': 'thieu manifest.json trong %s' % d})
            E.save_json(res, out)
            print('KET QUA: KHONG SO - %s' % res['error'])
            sys.exit(3)
    m2, mh = E.load_json(os.path.join(d2, 'manifest.json')), E.load_json(os.path.join(dh, 'manifest.json'))
    errs = check_manifests(m2, mh)
    if errs:
        res.update({'match': False, 'manifest_errors': errs})
        E.save_json(res, out)
        print('KET QUA: KHONG SO (manifest) - ' + '; '.join(errs))
        sys.exit(3)
    res['hf_sp_algo'] = mh.get('sp_algo')
    res['hf_dial_order'] = mh.get('dial_order')
    res['n_search_p2'] = m2.get('n_search')
    res['n_search_hf'] = mh.get('n_search')

    if a.test_id in E.SAMPLE_TESTS:
        res.update(compare_sample(d2, dh))
    else:
        A, nfiles = load_p2_full(d2)
        Z = np.load(os.path.join(dh, 'records.npz'))
        res['p2_files'] = nfiles
        res.update(compare_arrays(A, {k: Z[k] for k in Z.files}))
        res['n_path'] = int((A['flag'] == -2).sum())
        res['n_walk'] = int((A['flag'] == -1).sum())
    res['match'] = res['required_ok']
    E.save_json(res, out)
    print('[cmp] %s P2 r%d vs HF(%s) r%d: P2 %d, HF %d record; chi P2 %d, chi HF %d; truong bat buoc lech %s; '
          'path trung %.4f (%d/%d)' % (a.test_id, a.p2_rep, res['hf_sp_algo'], a.hf_rep, res['n_p2'], res['n_hf'],
                                       res['only_p2'], res['only_hf'], res['required_field_diff'],
                                       res['paths']['share_identical'], res['paths']['n_identical_hash'],
                                       res['paths']['n_sp_records']))
    if 'betweenness_counts' in res:
        print('[cmp] n_transfers lech %d; betweenness L1 rel %.4f (rho %s); route usage L1 rel %.4f' %
              (res['n_transfers_diff'], res['betweenness_counts']['l1_rel'],
               res['betweenness_counts'].get('spearman_rho'), res['route_counts']['l1_rel']))
    print('KET QUA: %s' % ('DAT HOP DONG (truong bat buoc trung 100%)' if res['match'] else 'SAI KHAC TRUONG BAT BUOC'))
    sys.exit(0 if res['match'] else 1)


if __name__ == '__main__':
    main()
