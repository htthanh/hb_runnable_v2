"""E-tests (EXP-HB-008): hb_runnable_v2 (P2) so voi hb_fast_python MOI (HF, kernel --sp-algo dial), buoc 5 -
helpers dung chung. FILE NAY GIONG HET o hb_runnable_v2/myPy/tests_e/ va hb_fast_python/tests_e/ (run_e.sh kiem
bang cmp). Khung giong C-tests (EXP-HB-006); khac o hop dong tinh dung: kernel dial khong bao dam path trung igraph
khi co nhieu path cung so transfer (hb_fast_python/docs/DIAL.md), nen path chi duoc BAO CAO, khong bat buoc.

Nguyen tac:
- Doc lap input: moi repo chi doc input trong CHINH no (v2: myPy/outputs/pickles, 4 pickle; HF: data/pickles,
  3 pickle; COPY, khong symlink). Khong dung cache cua F-tests: HF dung cache rieng, tao moi trong thu muc
  output cua tung lan chay (build lai tu dfRoutes moi lan).
- So lieu phu (so transfer tung path, dem betweenness / route usage) tinh SAU kernel, khong tinh vao thoi gian, bang
  CUNG mot ham (path_metrics) tren dfNdDetails cua chinh repo (hai repo co dfNdDetails giong het, F0).
- Doc lap voi cac test khac: RUN_ID bat buoc 'E-'; seed cua T0/T1/T2/F/C/D bi cam; output chi ghi vao
  <tests_dir>/out/<RUN_ID>/; moi lan chay co manifest.json; e_compare.py tu choi so khi thieu/lech manifest.
- Mau: moi repo TU sinh allStops tu input cua minh va TU sinh mau tu (sorted(allStops), seed); run_c.sh kiem
  hai file mau giong het nhau (khong copy file giua 2 repo).
"""
import hashlib
import itertools
import json
import os
import platform
import random
import resource
import socket
import subprocess
import sys

import numpy as np

EXPERIMENT = 'EXP-HB-008'
TESTS_DIR = os.path.dirname(os.path.abspath(__file__))
# v2: <root>/myPy/tests_e ; HF: <root>/tests_e
_PARENT = os.path.dirname(TESTS_DIR)
REPO_ROOT = os.path.realpath(os.path.dirname(_PARENT) if os.path.basename(_PARENT) == 'myPy' else _PARENT)
OUT_ROOT = os.path.join(TESTS_DIR, 'out')

REPO_LABEL = {'hb_runnable_v2': 'P2', 'hb_fast_python': 'HF'}
LABEL_REPO = {v: k for k, v in REPO_LABEL.items()}
TEST_IDS = ('E1', 'E2', 'E3', 'Ex')     # Ex: chi dung de tu kiem (smoke)
SAMPLE_TESTS = ('E1', 'E2', 'Ex')       # 1 process tren mau
FULL_TESTS = ('E3',)                    # toan khung, nhieu worker
# Seed da dung: T0/T1 (2026, 7), T2 (11, 13), F (17, 19, 23), C (29, 31, 37, 41), D (43, 47, 53).
# E dung seed moi (mac dinh 59, 61, 67, 71).
FORBIDDEN_SEEDS = {2026, 7, 11, 13, 17, 19, 23, 29, 31, 37, 41, 43, 47, 53}
# Thu muc output cua cac test khac: cam doc/ghi (tranh nham ket qua).
FOREIGN_OUT_DIRS = ('tests_t2', os.sep + 'tests' + os.sep, 'tests_vs_runnable', 'trashSite', os.sep + 'tests_c' + os.sep,
                    'tests_vs_v2', 'tests_dial')
HASH_P = 1099511628211
MASK64 = (1 << 64) - 1


# ---------------------------------------------------------------------------------------------------------------------
def require_inside(path, what, root=REPO_ROOT):
    rp = os.path.realpath(path)
    if not (rp == root or rp.startswith(root + os.sep)):
        raise SystemExit('ERROR: %s = %s (realpath %s) nam NGOAI repo %s' % (what, path, rp, root))
    if any(d in rp for d in FOREIGN_OUT_DIRS):
        raise SystemExit('ERROR: %s = %s thuoc output cua test khac (T/F/C/D) - E-tests khong dung' % (what, rp))
    return path


def read_only_other_repo(path, what):
    """Output cua repo kia: chi doc (e_compare / e_summary)."""
    rp = os.path.realpath(path)
    if rp == REPO_ROOT or rp.startswith(REPO_ROOT + os.sep):
        raise SystemExit('ERROR: %s = %s nam trong chinh repo nay, phai la repo kia' % (what, rp))
    if not os.path.isdir(rp):
        raise SystemExit('ERROR: %s = %s khong ton tai' % (what, rp))
    return rp


def check_run_id(run_id):
    if not run_id.startswith('E-'):
        raise SystemExit("ERROR: RUN_ID phai bat dau bang 'E-' (nhan %r)" % run_id)


def git(*args, cwd=REPO_ROOT):
    return subprocess.run(['git'] + list(args), cwd=cwd, capture_output=True, text=True).stdout.strip()


def repo_identity(root=REPO_ROOT, allow_dirty=False):
    url = git('remote', 'get-url', 'origin', cwd=root)
    name = os.path.basename(url)
    name = name[:-4] if name.endswith('.git') else name
    if name not in REPO_LABEL:
        raise SystemExit('ERROR: remote origin = %r, khong phai hb_runnable_v2 / hb_fast_python' % url)
    dirty = [l for l in git('status', '--porcelain', '--untracked-files=no', cwd=root).splitlines() if l.strip()]
    if dirty and not allow_dirty:
        raise SystemExit('ERROR: repo %s co file da track bi sua chua commit: %s' % (name, dirty))
    return {'repo': name, 'label': REPO_LABEL[name], 'root': root, 'commit': git('rev-parse', 'HEAD', cwd=root),
            'commit_short': git('rev-parse', '--short', 'HEAD', cwd=root), 'dirty_tracked_files': dirty}


def sha256_file(path, bufsize=1 << 24):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for b in iter(lambda: f.read(bufsize), b''):
            h.update(b)
    return h.hexdigest()


def sha256_obj(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True).encode()).hexdigest()


def input_files(data_dir, names):
    out = {}
    for fn in names:
        p = os.path.join(data_dir, fn)
        if not os.path.isfile(p):
            raise SystemExit('ERROR: thieu input %s (chay e_setup_inputs.sh)' % p)
        if os.path.islink(p):
            raise SystemExit('ERROR: %s la symlink - phai copy file that vao repo' % p)
        require_inside(p, 'input')
        out[fn] = p
    return out


def env_info():
    import pandas
    try:
        import igraph
        ig = igraph.__version__
    except ImportError:
        ig = None
    aff = sorted(os.sched_getaffinity(0)) if hasattr(os, 'sched_getaffinity') else None
    return {'host': socket.gethostname(), 'platform': platform.platform(), 'python': sys.version.split()[0],
            'numpy': np.__version__, 'pandas': pandas.__version__, 'igraph': ig, 'cpu_count': os.cpu_count(),
            'cpu_affinity': aff if aff is None or len(aff) <= 8 else '%d cpus' % len(aff),
            'loadavg_at_start': list(os.getloadavg())}


ENV_KEYS_MUST_MATCH = ('host', 'platform', 'python', 'numpy', 'pandas', 'cpu_count')


def max_rss_mib(who=resource.RUSAGE_SELF):
    r = resource.getrusage(who).ru_maxrss
    return r / 1024.0 if sys.platform.startswith('linux') else r / (1024.0 * 1024.0)


def parse_window(s):
    a, b = [int(x) for x in s.split(',')]
    return [a * 3600, b * 3600]


def save_json(obj, path):
    with open(path, 'w') as f:
        json.dump(obj, f, indent=2, default=str)


def load_json(path):
    with open(path) as f:
        return json.load(f)


class Tee:
    def __init__(self, path):
        self.f = open(path, 'a')
        self.s = sys.stdout

    def write(self, x):
        self.s.write(x)
        self.f.write(x)

    def flush(self):
        self.s.flush()
        self.f.flush()


# ---------------------------------------------------------------------------------------------------------------------
def make_sample_obj(run_id, test_id, window, stops, n_stopfr, n_stopto, seed, repo):
    """Mau tai lap: pool = sorted(allStops); random.Random(seed); stopFr = sample(pool, n_stopfr);
    stopTo = sorted(sample(pool, n_stopto)) hoac toan bo pool (n_stopto <= 0). E3: stopFr = toan bo pool."""
    check_run_id(run_id)
    if seed in FORBIDDEN_SEEDS:
        raise SystemExit('ERROR: seed %d da dung o T0/T1/T2/F/C/D - chon seed khac' % seed)
    pool = sorted(int(s) for s in stops)
    rng = random.Random(seed)
    if test_id in FULL_TESTS:
        stopFr, stopTo = list(pool), list(pool)
    else:
        stopFr = rng.sample(pool, n_stopfr)
        stopTo = sorted(rng.sample(pool, n_stopto)) if n_stopto and n_stopto > 0 else list(pool)
    # khong ghi repo vao file mau => file mau cua 2 repo phai giong het tung byte
    return {'experiment': EXPERIMENT, 'run_id': run_id, 'test_id': test_id, 'window': list(window), 'seed': seed,
            'n_allstops': len(pool), 'allstops_sha256': sha256_obj(pool), 'n_stopfr': len(stopFr),
            'n_stopto': len(stopTo), 'stopFr': stopFr, 'stopTo': stopTo}


def load_sample(path, run_id, test_id):
    require_inside(path, '--sample')
    s = load_json(path)
    if s.get('experiment') != EXPERIMENT or s.get('run_id') != run_id or s.get('test_id') != test_id:
        raise SystemExit('ERROR: sample %s thuoc %s/%s/%s, khong khop' % (path, s.get('experiment'), s.get('run_id'),
                                                                        s.get('test_id')))
    if s['seed'] in FORBIDDEN_SEEDS:
        raise SystemExit('ERROR: sample dung seed cam')
    return s


def run_dir(run_id, test_id, label, rep):
    d = os.path.join(OUT_ROOT, run_id, '%s_%s_r%d' % (test_id, label, rep))
    require_inside(d, 'out')
    if os.path.exists(os.path.join(d, 'manifest.json')):
        raise SystemExit('ERROR: %s da co manifest.json - khong ghi de (doi RUN_ID)' % d)
    os.makedirs(d, exist_ok=True)
    return d


# ---------------------------------------------------------------------------------------------------------------------
def path_hashes(paths):
    """sum_i (node_i + 1) * P^i mod 2^64 (giong hbfpy.engine.path_hash); path rong -> 0. Vector hoa."""
    n = len(paths)
    lens = np.fromiter((len(p) for p in paths), dtype=np.int64, count=n)
    total = int(lens.sum())
    h = np.zeros(n, dtype=np.uint64)
    if total == 0:
        return h, lens
    flat = np.fromiter(itertools.chain.from_iterable(paths), dtype=np.uint64, count=total)
    starts = np.zeros(n, dtype=np.int64)
    starts[1:] = np.cumsum(lens)[:-1]
    pos = np.arange(total, dtype=np.int64) - np.repeat(starts, lens)
    maxlen = int(lens.max())
    pw = np.empty(maxlen, dtype=np.uint64)
    acc = 1
    for i in range(maxlen):
        pw[i] = acc
        acc = (acc * HASH_P) & MASK64
    with np.errstate(over='ignore'):
        terms = (flat + np.uint64(1)) * pw[pos]
    owner = np.repeat(np.arange(n), lens)
    # cong mod 2^64 theo nhom (uint64 tu tran)
    np.add.at(h, owner, terms)
    return h, lens


def records_to_arrays(records):
    """List record golden [stopFr, stopTo, timeFr, timeTo, path, flag] -> dict mang (so theo khoa)."""
    paths = [r[4] for r in records]
    h, lens = path_hashes(paths)
    nodefr = np.fromiter((p[0] if p else -1 for p in paths), dtype=np.int64, count=len(paths))
    nodeto = np.fromiter((p[-1] if p else -1 for p in paths), dtype=np.int64, count=len(paths))
    col = lambda i: np.fromiter((r[i] for r in records), dtype=np.int64, count=len(records))
    return {'stopFr': col(0), 'stopTo': col(1), 'timeFr': col(2), 'timeTo': col(3), 'flag': col(5),
            'pathLen': lens, 'pathHash': h, 'nodeFr': nodefr, 'nodeTo': nodeto}


ARRAY_FIELDS = ('timeFr', 'timeTo', 'flag', 'pathLen', 'pathHash', 'nodeFr', 'nodeTo')
# Hop dong tinh dung cua E-tests (docs/DIAL.md muc 4): REQUIRED phai trung 100%; REPORTED chi bao cao.
REQUIRED_FIELDS = ('timeFr', 'timeTo', 'flag', 'nodeFr', 'nodeTo')
REPORTED_FIELDS = ('pathLen', 'pathHash')


# ---------------------------------------------------------------------------------------------------------------------
def node_maps(dfNd):
    """Tu dfNdDetails (cot gttNdID, StationId, dirRoute; giong het o 2 repo): mang node -> StationId va
    node -> ma dirRoute (thu tu sorted cua chuoi dirRoute), cung danh sach ten dirRoute."""
    ids = np.asarray(dfNd['gttNdID'].values, dtype=np.int64)
    n = int(ids.max()) + 1 if len(ids) else 0
    node_stop = np.full(n, -1, dtype=np.int64)
    node_stop[ids] = np.asarray(dfNd['StationId'].values, dtype=np.int64)
    names = sorted(set(dfNd['dirRoute'].values.tolist()))
    code = {x: i for i, x in enumerate(names)}
    node_dr = np.full(n, -1, dtype=np.int64)
    node_dr[ids] = np.fromiter((code[x] for x in dfNd['dirRoute'].values), dtype=np.int64, count=len(ids))
    return node_stop, node_dr, names


def path_metrics(records, node_stop, node_dr, dr_names):
    """So lieu phu cua cac path (KHONG tinh vao thoi gian kernel), cung dinh nghia o 2 repo:
      n_transfers[i] = so lan doi dirRoute giua hai node lien tiep cua path i (canh transit giu dirRoute, canh
                       wait/walk luon doi dirRoute) = so canh co trong so transfer = 1; path rong -> -1;
      bc[stop]       = so path co stop trong pathStops[1:-1], moi path dem 1 lan (calcBetwCentral / isStopInPath);
      rc[dirRoute]   = so path co dirRoute trong tap dirRoute cua moi node (getPathDirRouteIDs).
    Tra ve (n_transfers np.int32 theo thu tu record, bc {stop: dem}, rc {dirRoute: dem})."""
    ntr = np.full(len(records), -1, dtype=np.int32)
    bc, rc = {}, {}
    for i, r in enumerate(records):
        p = r[4]
        if not p:
            continue
        drs = [int(node_dr[v]) for v in p]
        ntr[i] = sum(1 for a, b in zip(drs, drs[1:]) if a != b)
        seen = set()
        for v in p[1:-1]:
            st = int(node_stop[v])
            if st not in seen:
                seen.add(st)
                bc[st] = bc.get(st, 0) + 1
        for x in set(drs):
            name = dr_names[x]
            rc[name] = rc.get(name, 0) + 1
    return ntr, bc, rc


def count_deviation(ref, new):
    """Do lech giua hai bang dem (dict khoa -> so): L1 tuong doi, lech lon nhat, Spearman rho (hang trung binh),
    giao top-k. ref = P2."""
    keys = sorted(set(ref) | set(new), key=str)
    a = np.array([ref.get(k, 0) for k in keys], dtype=float)
    b = np.array([new.get(k, 0) for k in keys], dtype=float)
    d = np.abs(a - b)
    out = {'n_keys': len(keys), 'sum_ref': float(a.sum()), 'l1_rel': float(d.sum() / a.sum()) if a.sum() else 0.0,
           'max_abs': float(d.max()) if len(d) else 0.0, 'n_keys_diff': int((d > 0).sum())}
    if len(keys) > 2:
        import pandas as pd
        ra, rb = pd.Series(a).rank().values, pd.Series(b).rank().values
        out['spearman_rho'] = float(np.corrcoef(ra, rb)[0, 1]) if ra.std() > 0 and rb.std() > 0 else None
        for k in (10, 50, 100):
            if len(keys) >= k:
                ta = set(np.argsort(-a, kind='stable')[:k].tolist())
                tb = set(np.argsort(-b, kind='stable')[:k].tolist())
                out['top%d_overlap' % k] = len(ta & tb) / k
    return out
