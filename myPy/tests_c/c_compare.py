"""C-tests (EXP-HB-006) - so output buoc 5 cua P2 (hb_runnable_v2) va HF (hb_fast_python) tren cung mau.
FILE NAY GIONG HET o 2 repo. Doc output cua repo kia o che do chi doc (--other-root); ghi ket qua vao
out/<RUN_ID>/compare_<test>_P2r<i>_HFr<j>.json cua repo dang chay.

  C1/C2/Cx: list record giong het (ca thu tu) + so theo khoa (stopFr, stopTo) tung truong.
  C3      : toan khung; P2 = cac shortestPaths_*.pkl (moi nhom stopFr mot file), HF = records.npz;
            so theo khoa (stopFr, stopTo): timeFr, timeTo, flag, pathLen, pathHash, nodeFr, nodeTo.
Exit: 0 khop, 1 sai khac, 3 manifest khong khop (khong so).
"""
import argparse
import glob
import os
import pickle
import sys

import numpy as np

import c_shared as C

TESTS_SUBDIR = {'hb_runnable_v2': os.path.join('myPy', 'tests_c'), 'hb_fast_python': 'tests_vs_v2'}


def run_path(root, repo, run_id, test_id, label, rep):
    return os.path.join(root, TESTS_SUBDIR[repo], 'out', run_id, '%s_%s_r%d' % (test_id, label, rep))


def check_manifests(mp2, mhf):
    errs = []
    if mp2.get('label') != 'P2' or mp2.get('repo') != 'hb_runnable_v2':
        errs.append('ben P2 khong phai hb_runnable_v2/P2')
    if mhf.get('label') != 'HF' or mhf.get('repo') != 'hb_fast_python':
        errs.append('ben HF khong phai hb_fast_python/HF')
    for k in ('experiment', 'run_id', 'test_id', 'seed', 'window', 'sample_sha256', 'allstops_sha256', 'n_stopfr',
              'n_stopto'):
        if mp2.get(k) != mhf.get(k):
            errs.append('lech %s: %r vs %r' % (k, mp2.get(k), mhf.get(k)))
    for k in C.ENV_KEYS_MUST_MATCH:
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
    return key[o], {k: np.asarray(A[k])[o] for k in C.ARRAY_FIELDS}


def compare_arrays(A, B):
    """A = P2, B = HF. Tra ve dict thong ke sai khac theo khoa."""
    ka, fa = by_key_arrays(A)
    kb, fb = by_key_arrays(B)
    dup_a = int(len(ka) - len(np.unique(ka)))
    dup_b = int(len(kb) - len(np.unique(kb)))
    common, ia, ib = np.intersect1d(ka, kb, assume_unique=False, return_indices=True)
    res = {'n_p2': int(len(ka)), 'n_hf': int(len(kb)), 'dup_p2': dup_a, 'dup_hf': dup_b,
           'only_p2': int(len(ka) - len(common)), 'only_hf': int(len(kb) - len(common)), 'field_diff': {}}
    bad = np.zeros(len(common), dtype=bool)
    for k in C.ARRAY_FIELDS:
        d = fa[k][ia].astype(np.uint64) != fb[k][ib].astype(np.uint64)
        res['field_diff'][k] = int(d.sum())
        bad |= d
    res['n_diff_pairs'] = int(bad.sum())
    if bad.any():
        j = np.nonzero(bad)[0][:10]
        res['examples'] = [{'key': int(common[x]), **{k: [int(fa[k][ia[x]]), int(fb[k][ib[x]])]
                                                     for k in C.ARRAY_FIELDS}} for x in j]
    return res


def load_p2_full(d):
    parts = sorted(glob.glob(os.path.join(d, 'shortestPaths_*.pkl')))
    if not parts:
        raise SystemExit('ERROR: khong co shortestPaths_*.pkl trong %s' % d)
    acc = {}
    for i, p in enumerate(parts):
        with open(p, 'rb') as f:
            recs = pickle.load(f)
        A = C.records_to_arrays(recs)
        for k, v in A.items():
            acc.setdefault(k, []).append(v)
        if (i + 1) % 50 == 0 or i + 1 == len(parts):
            print('[cmp] P2 %d/%d file' % (i + 1, len(parts)), flush=True)
    return {k: np.concatenate(v) for k, v in acc.items()}, len(parts)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--run-id', required=True)
    ap.add_argument('--test-id', required=True, choices=C.TEST_IDS)
    ap.add_argument('--p2-rep', type=int, required=True)
    ap.add_argument('--hf-rep', type=int, required=True)
    ap.add_argument('--other-root', required=True, help='thu muc goc cua repo kia (chi doc)')
    a = ap.parse_args()
    C.check_run_id(a.run_id)
    me = C.repo_identity()
    other_root = C.read_only_other_repo(a.other_root, '--other-root')
    other = C.repo_identity(root=other_root, allow_dirty=True)
    roots = {me['repo']: C.REPO_ROOT, other['repo']: other_root}
    if set(roots) != {'hb_runnable_v2', 'hb_fast_python'}:
        raise SystemExit('ERROR: can mot repo hb_runnable_v2 va mot repo hb_fast_python')
    d2 = run_path(roots['hb_runnable_v2'], 'hb_runnable_v2', a.run_id, a.test_id, 'P2', a.p2_rep)
    dh = run_path(roots['hb_fast_python'], 'hb_fast_python', a.run_id, a.test_id, 'HF', a.hf_rep)
    res = {'experiment': C.EXPERIMENT, 'run_id': a.run_id, 'test_id': a.test_id, 'p2_rep': a.p2_rep,
           'hf_rep': a.hf_rep, 'p2_dir': d2, 'hf_dir': dh}
    out = os.path.join(C.OUT_ROOT, a.run_id, 'compare_%s_P2r%d_HFr%d.json' % (a.test_id, a.p2_rep, a.hf_rep))
    C.require_inside(out, 'out')
    for d in (d2, dh):
        if not os.path.isfile(os.path.join(d, 'manifest.json')):
            res.update({'match': False, 'error': 'thieu manifest.json trong %s' % d})
            C.save_json(res, out)
            print('KET QUA: KHONG SO - %s' % res['error'])
            sys.exit(3)
    m2, mh = C.load_json(os.path.join(d2, 'manifest.json')), C.load_json(os.path.join(dh, 'manifest.json'))
    errs = check_manifests(m2, mh)
    if errs:
        res.update({'match': False, 'manifest_errors': errs})
        C.save_json(res, out)
        print('KET QUA: KHONG SO (manifest) - ' + '; '.join(errs))
        sys.exit(3)

    if a.test_id in C.SAMPLE_TESTS:
        p2 = pickle.load(open(os.path.join(d2, 'shortestPaths_0.pkl'), 'rb'))
        hf = pickle.load(open(os.path.join(dh, 'shortestPaths_0.pkl'), 'rb'))
        res['exact_list_equal'] = (p2 == hf)
        res.update(compare_arrays(C.records_to_arrays(p2), C.records_to_arrays(hf)))
        # path so truc tiep (khong qua hash) theo khoa
        mp = {(r[0], r[1]): r[4] for r in p2}
        res['path_diff_direct'] = sum(1 for r in hf if (r[0], r[1]) in mp and mp[(r[0], r[1])] != r[4])
        res['n_path'] = sum(1 for r in p2 if r[5] == -2)
        res['n_walk'] = sum(1 for r in p2 if r[5] == -1)
        ok = res['exact_list_equal'] and res['path_diff_direct'] == 0
    else:
        A, nfiles = load_p2_full(d2)
        Z = np.load(os.path.join(dh, 'records.npz'))
        B = {k: Z[k] for k in Z.files}
        res['p2_files'] = nfiles
        res.update(compare_arrays(A, B))
        res['n_path'] = int((A['flag'] == -2).sum())
        res['n_walk'] = int((A['flag'] == -1).sum())
        ok = True
    ok = ok and res['dup_p2'] == 0 and res['dup_hf'] == 0 and res['only_p2'] == 0 and res['only_hf'] == 0 \
        and res['n_diff_pairs'] == 0 and res['n_p2'] == res['n_hf']
    res['match'] = bool(ok)
    C.save_json(res, out)
    print('[cmp] %s P2 r%d vs HF r%d: P2 %d, HF %d record; chi P2 %d, chi HF %d, trung %d/%d; khac truong %s' %
          (a.test_id, a.p2_rep, a.hf_rep, res['n_p2'], res['n_hf'], res['only_p2'], res['only_hf'], res['dup_p2'],
           res['dup_hf'], res['field_diff']))
    print('KET QUA: %s' % ('KHOP 100%' if ok else 'SAI KHAC'))
    sys.exit(0 if ok else 1)


if __name__ == '__main__':
    main()
