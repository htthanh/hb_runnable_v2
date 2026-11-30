"""M-tests (EXP-HB-010; lan dau EXP-HB-009 = kernel Python): hb_runnable_v2 (P2, calcShortestPathsSubset_v4) so voi
hb_my_python (MY, pipeline v6-2026, kernel Numba K5 mac dinh:
htthanh_generate_edges_bytype.py -> 29_part_b591a_v6-2026_build_graph.py -> 29_part_b591b1_..._v6-2026.py ->
29_part_b591c_v6-2026_postproc.py), buoc 5 va metric ProxDens / avgDist / betweenness - helpers dung chung.
FILE NAY GIONG HET o hb_runnable_v2/myPy/tests_m/ va hb_my_python/tests_m/ (run_m.sh kiem bang cmp).

Khung giong E-tests (EXP-HB-008), khac o:
- hop dong tinh dung: MY dung kernel mo phong heap cua igraph, nen MOI truong cua record (ke ca path) la BAT BUOC;
- them so sanh metric: P2 -> ham metric cua hb_runnable (ttgPostprocMultip, ma nguon doc nguyen van, khong import
  module) tren record cua P2; MY -> code metric cua v6 + postproc tren record cua MY.

Nguyen tac chong nham / chong "muon" ket qua:
- RUN_ID bat buoc 'M-'; seed cua T0/T1/T2/F/C/D/E bi cam; output chi ghi vao <tests_dir>/out/<RUN_ID>/; thu muc
  run da co manifest.json thi khong ghi de; khong doc output cua test khac (FOREIGN_OUT_DIRS).
- Input: P2 doc ban copy trong chinh repo (quy tac co lap cua hb_runnable_v2); MY doc TRUC TIEP tu golden, chi doc
  (sha256 truoc va sau prep phai giong nhau). sha256 5 input ghi trong manifest; m_compare doi chieu hai ben.
- Moi file output (record, metric) duoc bam sha256 khi ket thuc lan chay va ghi vao manifest; m_compare.py bam lai
  truoc khi so va tu choi (exit 3) neu file da bi thay doi hoac thieu.
- Do thi cua MY duoc dung lai tu dau trong moi RUN_ID (m_run.py prep); chi duoc dung lai cua RUN_ID 'M-' khac khi
  trung: cua so, sha256 cac input, git blob cua bo sinh canh va bo dung do thi, sha256 file do thi.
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

EXPERIMENT = 'EXP-HB-010'
# Do thi cua MY (buoc prep) duoc dung lai tu cac experiment nay khi qua du kiem (bo sinh canh / bo dung do thi
# khong doi giua EXP-HB-009 va EXP-HB-010; kernel chi o buoc 3).
PREP_REUSE_EXPERIMENTS = ('EXP-HB-009', 'EXP-HB-010')
TESTS_DIR = os.path.dirname(os.path.abspath(__file__))
# v2: <root>/myPy/tests_m ; MY: <root>/tests_m
_PARENT = os.path.dirname(TESTS_DIR)
REPO_ROOT = os.path.realpath(os.path.dirname(_PARENT) if os.path.basename(_PARENT) == 'myPy' else _PARENT)
OUT_ROOT = os.path.join(TESTS_DIR, 'out')

REPO_LABEL = {'hb_runnable_v2': 'P2', 'hb_my_python': 'MY'}
LABEL_REPO = {v: k for k, v in REPO_LABEL.items()}
TESTS_SUBDIR = {'hb_runnable_v2': os.path.join('myPy', 'tests_m'), 'hb_my_python': 'tests_m'}
TEST_IDS = ('M1', 'M2', 'M3', 'Mx')     # Mx: chi dung de tu kiem (smoke)
SAMPLE_TESTS = ('M1', 'M2', 'Mx')       # 1 process tren mau
FULL_TESTS = ('M3',)                    # toan khung, nhieu worker
# Seed da dung: T0/T1 (2026, 7), T2 (11, 13), F (17, 19, 23), C (29, 31, 37, 41), D (43, 47, 53), E (59, 61, 67, 71).
# M lan 1 / EXP-HB-009 (73, 79, 83, 89). EXP-HB-010 dung seed moi (mac dinh 97, 101, 103, 107; kiem kernel 109).
FORBIDDEN_SEEDS = {2026, 7, 11, 13, 17, 19, 23, 29, 31, 37, 41, 43, 47, 53, 59, 61, 67, 71, 73, 79, 83, 89}
# Thu muc output cua cac test khac: cam doc/ghi.
FOREIGN_OUT_DIRS = ('tests_t2', os.sep + 'tests' + os.sep, 'tests_vs_runnable', 'trashSite', os.sep + 'tests_c' + os.sep,
                    'tests_vs_v2', 'tests_dial', os.sep + 'tests_e' + os.sep)
# Input dung chung giua 2 repo (cung nguon golden): sha256 phai trung
COMMON_INPUTS = ('GttTransit_v2.pkl', 'dfNdDetails_v2.pkl', 'dfAllTransfers.pkl', 'stopPairsDist.pkl', 'ndIDict_v2.pkl')
HASH_P = 1099511628211
MASK64 = (1 << 64) - 1
# Trip-time bins of calcProxDensity (seconds): u30 (<= 30 min), 3060, 6090, o90 (> 90 min); u60, u90 cumulative
BIN_CATS = ('u30', '3060', '6090', 'o90')
ALL_CATS = ('u30', '3060', '6090', 'u60', 'u90', 'o90')
AVGDIST_REL_TOL = 1e-9   # mean of stopPairsDist: summation order may differ (pandas groupby mean vs sum/count)


# ---------------------------------------------------------------------------------------------------------------------
def require_inside(path, what, root=REPO_ROOT):
    rp = os.path.realpath(path)
    if not (rp == root or rp.startswith(root + os.sep)):
        raise SystemExit('ERROR: %s = %s (realpath %s) nam NGOAI repo %s' % (what, path, rp, root))
    if any(d in rp for d in FOREIGN_OUT_DIRS):
        raise SystemExit('ERROR: %s = %s thuoc output cua test khac (T/F/C/D/E) - M-tests khong dung' % (what, rp))
    return path


def read_only_other_repo(path, what):
    """Output cua repo kia: chi doc (m_compare / m_summary)."""
    rp = os.path.realpath(path)
    if rp == REPO_ROOT or rp.startswith(REPO_ROOT + os.sep):
        raise SystemExit('ERROR: %s = %s nam trong chinh repo nay, phai la repo kia' % (what, rp))
    if not os.path.isdir(rp):
        raise SystemExit('ERROR: %s = %s khong ton tai' % (what, rp))
    return rp


def check_run_id(run_id):
    if not run_id.startswith('M-'):
        raise SystemExit("ERROR: RUN_ID phai bat dau bang 'M-' (nhan %r)" % run_id)


def git(*args, cwd=REPO_ROOT):
    return subprocess.run(['git'] + list(args), cwd=cwd, capture_output=True, text=True).stdout.strip()


def repo_identity(root=REPO_ROOT, allow_dirty=False):
    url = git('remote', 'get-url', 'origin', cwd=root)
    name = os.path.basename(url)
    name = name[:-4] if name.endswith('.git') else name
    if name not in REPO_LABEL:
        raise SystemExit('ERROR: remote origin = %r, khong phai hb_runnable_v2 / hb_my_python' % url)
    dirty = [l for l in git('status', '--porcelain', '--untracked-files=no', cwd=root).splitlines() if l.strip()]
    if dirty and not allow_dirty:
        raise SystemExit('ERROR: repo %s co file da track bi sua chua commit: %s' % (name, dirty))
    return {'repo': name, 'label': REPO_LABEL[name], 'root': root, 'commit': git('rev-parse', 'HEAD', cwd=root),
            'commit_short': git('rev-parse', '--short', 'HEAD', cwd=root), 'dirty_tracked_files': dirty}


def git_blob(relpath, root=REPO_ROOT):
    """git blob hash cua file tai HEAD (de doi chieu code da chay)."""
    return git('rev-parse', 'HEAD:%s' % relpath, cwd=root)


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
            raise SystemExit('ERROR: thieu input %s (chay m_setup_inputs.sh)' % p)
        if os.path.islink(p):
            raise SystemExit('ERROR: %s la symlink - phai copy file that vao repo' % p)
        require_inside(p, 'input')
        out[fn] = p
    return out


# Golden (hb_runnable / busnet-master-original): phia MY doc input TRUC TIEP tu day, CHI DOC (khong copy, khong ghi).
DEFAULT_GOLD = os.path.join(os.path.expanduser('~'), 'htthanhdata', 'src', 'busnet-master-original')


def gold_dirs(gold):
    gold = os.path.realpath(gold)
    return gold, os.path.join(gold, 'myPy', 'outputs', 'pickles'), os.path.join(gold, 'data', 'stopSeq')


def gold_input_files(gold, names):
    """Duong dan input trong golden (chi doc). Golden phai nam NGOAI repo dang chay va ngoai moi thu muc output."""
    root, pickles, _ = gold_dirs(gold)
    if root == REPO_ROOT or root.startswith(REPO_ROOT + os.sep) or OUT_ROOT.startswith(root + os.sep):
        raise SystemExit('ERROR: golden %s trung / chua repo hoac thu muc output' % root)
    out = {}
    for fn in names:
        p = os.path.join(pickles, fn)
        if not os.path.isfile(p):
            raise SystemExit('ERROR: thieu input golden %s' % p)
        out[fn] = p
    return out


def tree_sha256(folder):
    """sha256 cua mot thu muc nho (vd stopSeq): bam danh sach (duong dan tuong doi, sha256 file) da sap xep."""
    items = []
    for dp, _, fns in os.walk(folder):
        for fn in fns:
            p = os.path.join(dp, fn)
            items.append((os.path.relpath(p, folder), sha256_file(p)))
    if not items:
        raise SystemExit('ERROR: thu muc %s rong hoac khong ton tai' % folder)
    return sha256_obj(sorted(items))


def env_info():
    import pandas
    try:
        import igraph
        ig = igraph.__version__
    except ImportError:
        ig = None
    try:
        import numba
        nb = numba.__version__
    except ImportError:
        nb = None
    aff = sorted(os.sched_getaffinity(0)) if hasattr(os, 'sched_getaffinity') else None
    return {'host': socket.gethostname(), 'platform': platform.platform(), 'python': sys.version.split()[0],
            'numpy': np.__version__, 'pandas': pandas.__version__, 'igraph': ig, 'numba': nb,
            'cpu_count': os.cpu_count(),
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
def make_sample_obj(run_id, test_id, window, stops, n_stopfr, n_stopto, seed):
    """Mau tai lap: pool = sorted(allStops); random.Random(seed); stopFr = sample(pool, n_stopfr);
    stopTo = sorted(sample(pool, n_stopto)) hoac toan bo pool (n_stopto <= 0). M3: stopFr = toan bo pool.
    Khong ghi ten repo vao mau => file mau cua 2 repo phai giong het tung byte."""
    check_run_id(run_id)
    if seed in FORBIDDEN_SEEDS:
        raise SystemExit('ERROR: seed %d da dung o T0/T1/T2/F/C/D/E - chon seed khac' % seed)
    pool = sorted(int(s) for s in stops)
    rng = random.Random(seed)
    if test_id in FULL_TESTS:
        stopFr, stopTo = list(pool), list(pool)
    else:
        stopFr = rng.sample(pool, n_stopfr)
        stopTo = sorted(rng.sample(pool, n_stopto)) if n_stopto and n_stopto > 0 else list(pool)
    return {'experiment': EXPERIMENT, 'run_id': run_id, 'test_id': test_id, 'window': list(window), 'seed': seed,
            'n_allstops': len(pool), 'allstops_sha256': sha256_obj(pool), 'n_stopfr': len(stopFr),
            'n_stopto': len(stopTo), 'stopFr': stopFr, 'stopTo': stopTo}


def write_sample(run_id, test_id, sample):
    d = os.path.join(OUT_ROOT, run_id)
    require_inside(d, 'out')
    os.makedirs(d, exist_ok=True)
    out = os.path.join(d, 'sample_%s.json' % test_id)
    if os.path.exists(out):
        raise SystemExit('ERROR: %s da ton tai' % out)
    save_json(sample, out)
    print('[M] sample %s: %d stopFr x %d stopTo (allStops %d, sha %s) -> %s' %
          (test_id, sample['n_stopfr'], sample['n_stopto'], sample['n_allstops'], sample['allstops_sha256'][:12], out))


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
    if os.path.isdir(d) and os.listdir(d):
        raise SystemExit('ERROR: %s khong rong (lan chay truoc bi dung giua chung?) - doi RUN_ID' % d)
    os.makedirs(d, exist_ok=True)
    return d


def outputs_sha256(run_path, relpaths):
    """sha256 cua cac file output (duong dan tuong doi trong thu muc run) - ghi vao manifest."""
    out = {}
    for rp in sorted(relpaths):
        p = os.path.join(run_path, rp)
        if not os.path.isfile(p):
            raise SystemExit('ERROR: thieu output %s' % p)
        out[rp] = sha256_file(p)
    return out


def verify_outputs(run_path, manifest):
    """Bam lai output truoc khi so. Tra ve danh sach loi (rong = dung)."""
    errs = []
    rec = manifest.get('outputs_sha256')
    if not rec:
        return ['manifest %s thieu outputs_sha256' % run_path]
    for rp, h in rec.items():
        p = os.path.join(run_path, rp)
        if not os.path.isfile(p):
            errs.append('thieu %s' % p)
        elif sha256_file(p) != h:
            errs.append('%s da bi thay doi sau lan chay (sha256 khac manifest)' % p)
    return errs


# ---------------------------------------------------------------------------------------------------------------------
def path_hashes(paths):
    """sum_i (node_i + 1) * P^i mod 2^64 (giong hbfpy.engine.path_hash va E-tests); path rong -> 0. Vector hoa."""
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
    np.add.at(h, owner, terms)
    return h, lens


def records_to_arrays(records):
    """List record [stopFr, stopTo, timeFr, timeTo, path, flag] -> dict mang (so theo khoa)."""
    paths = [r[4] for r in records]
    h, lens = path_hashes(paths)
    nodefr = np.fromiter((p[0] if p else -1 for p in paths), dtype=np.int64, count=len(paths))
    nodeto = np.fromiter((p[-1] if p else -1 for p in paths), dtype=np.int64, count=len(paths))
    col = lambda i: np.fromiter((r[i] for r in records), dtype=np.int64, count=len(records))
    return {'stopFr': col(0), 'stopTo': col(1), 'timeFr': col(2), 'timeTo': col(3), 'flag': col(5),
            'pathLen': lens, 'pathHash': h, 'nodeFr': nodefr, 'nodeTo': nodeto}


ARRAY_FIELDS = ('timeFr', 'timeTo', 'flag', 'pathLen', 'pathHash', 'nodeFr', 'nodeTo')
# Hop dong cua M-tests: MY mo phong heap cua igraph => moi truong deu BAT BUOC (ke ca path).
REQUIRED_FIELDS = ARRAY_FIELDS


# ---------------------------------------------------------------------------------------------------------------------
def node_maps_from(node_ids, stations, dirroutes):
    """Mang node -> StationId va node -> ma dirRoute (thu tu sorted cua chuoi dirRoute), cung danh sach ten dirRoute.
    P2: tu dfNdDetails (gttNdID, StationId, dirRoute); MY: tu do thi v6 (node_stop, '%d_%d' % (route, var))."""
    ids = np.asarray(node_ids, dtype=np.int64)
    n = int(ids.max()) + 1 if len(ids) else 0
    node_stop = np.full(n, -1, dtype=np.int64)
    node_stop[ids] = np.asarray(stations, dtype=np.int64)
    names = sorted(set(dirroutes))
    code = {x: i for i, x in enumerate(names)}
    node_dr = np.full(n, -1, dtype=np.int64)
    node_dr[ids] = np.fromiter((code[x] for x in dirroutes), dtype=np.int64, count=len(ids))
    return node_stop, node_dr, names


def path_metrics(records, node_stop, node_dr, dr_names):
    """So lieu phu cua cac path (KHONG tinh vao thoi gian), cung dinh nghia o 2 repo (giong E-tests):
      n_transfers[i] = so lan doi dirRoute giua hai node lien tiep cua path i; path rong -> -1;
      bc[stop]       = so path co stop trong pathStops[1:-1], moi path dem 1 lan;
      rc[dirRoute]   = so path co dirRoute trong tap dirRoute cua moi node."""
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
    """Do lech giua hai bang dem (dict khoa -> so). ref = P2."""
    keys = sorted(set(ref) | set(new), key=str)
    a = np.array([ref.get(k, 0) for k in keys], dtype=float)
    b = np.array([new.get(k, 0) for k in keys], dtype=float)
    d = np.abs(a - b)
    return {'n_keys': len(keys), 'sum_ref': float(a.sum()), 'l1_rel': float(d.sum() / a.sum()) if a.sum() else 0.0,
            'max_abs': float(d.max()) if len(d) else 0.0, 'n_keys_diff': int((d > 0).sum())}


# ---------------------------------------------------------------------------------------------------------------------
def bin_codes(trip_s):
    """trip time (s) -> 0 u30 (<= 1800), 1 3060, 2 6090, 3 o90 (> 5400): bins cua calcProxDensity."""
    t = np.asarray(trip_s, dtype=np.int64)
    return np.where(t <= 1800, 0, np.where(t <= 3600, 1, np.where(t <= 5400, 2, 3)))


def derived_counts_from_arrays(A, stops, spd_matrix):
    """Dem ProxDens va tong stopPairsDist tu mang record (chi record transit, flag -2), dinh nghia cua
    calcProxDensity / calcDistanceDistrib. stops: danh sach stop (chi so cua spd_matrix). Tra ve dict
    {('fr'|'to', cat): (count[n_stops], dist_sum_m[n_stops])} cho cat trong BIN_CATS (u60/u90 cong don sau)."""
    idx = {int(s): i for i, s in enumerate(stops)}
    tr = A['flag'] == -2
    fr = np.fromiter((idx[int(s)] for s in A['stopFr'][tr]), dtype=np.int64, count=int(tr.sum()))
    to = np.fromiter((idx[int(s)] for s in A['stopTo'][tr]), dtype=np.int64, count=int(tr.sum()))
    b = bin_codes(A['timeTo'][tr] - A['timeFr'][tr])
    dist = spd_matrix[fr, to]
    out = {}
    for ci, cat in enumerate(BIN_CATS):
        m = b == ci
        for side, ix in (('fr', fr), ('to', to)):
            out[(side, cat)] = (np.bincount(ix[m], minlength=len(stops)),
                                np.bincount(ix[m], weights=dist[m], minlength=len(stops)))
    for cat, parts in (('u60', ('u30', '3060')), ('u90', ('u30', '3060', '6090'))):
        for side in ('fr', 'to'):
            out[(side, cat)] = (sum(out[(side, p)][0] for p in parts), sum(out[(side, p)][1] for p in parts))
    return out


def read_stop_attribs_csv(path):
    """stop_attribs_*.csv cua 29_part_b591c_v6-2026_postproc.py -> dict cot -> list (StationId int, so float)."""
    with open(path) as f:
        cols = f.readline().rstrip('\n').split(',')
        rows = [line.rstrip('\n').split(',') for line in f]
    out = {c: [] for c in cols}
    for r in rows:
        for c, v in zip(cols, r):
            out[c].append(int(v) if c == 'StationId' else float(v))
    return out


def close_rel(a, b, tol=AVGDIST_REL_TOL):
    if np.isnan(a) and np.isnan(b):
        return True
    if np.isnan(a) or np.isnan(b):
        return False
    return abs(a - b) <= tol * max(abs(a), abs(b), 1e-300)
