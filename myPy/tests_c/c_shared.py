"""C-tests (EXP-HB-006): hb_runnable_v2 (P2) so voi hb_fast_python (HF), buoc 5 - helpers dung chung.
FILE NAY GIONG HET o hb_runnable_v2/myPy/tests_c/ va hb_fast_python/tests_vs_v2/ (run_c.sh kiem bang cmp).

Nguyen tac:
- Doc lap input: moi repo chi doc input trong CHINH no (v2: myPy/outputs/pickles, 4 pickle; HF: data/pickles,
  3 pickle; COPY, khong symlink). Khong dung cache cua F-tests: HF dung cache rieng, tao moi trong thu muc
  output cua tung lan chay (build lai tu dfRoutes moi lan).
- Doc lap voi cac test khac: RUN_ID bat buoc 'C-'; seed cua T0/T1/T2/F bi cam; output chi ghi vao
  <tests_dir>/out/<RUN_ID>/; moi lan chay co manifest.json; c_compare.py tu choi so khi thieu/lech manifest.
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

EXPERIMENT = 'EXP-HB-006'
TESTS_DIR = os.path.dirname(os.path.abspath(__file__))
# v2: <root>/myPy/tests_c ; HF: <root>/tests_vs_v2
_PARENT = os.path.dirname(TESTS_DIR)
REPO_ROOT = os.path.realpath(os.path.dirname(_PARENT) if os.path.basename(_PARENT) == 'myPy' else _PARENT)
OUT_ROOT = os.path.join(TESTS_DIR, 'out')

REPO_LABEL = {'hb_runnable_v2': 'P2', 'hb_fast_python': 'HF'}
LABEL_REPO = {v: k for k, v in REPO_LABEL.items()}
TEST_IDS = ('C1', 'C2', 'C3', 'Cx')     # Cx: chi dung de tu kiem (smoke / du lieu gia lap)
SAMPLE_TESTS = ('C1', 'C2', 'Cx')       # 1 process tren mau
FULL_TESTS = ('C3',)                    # toan khung, nhieu worker
# Seed da dung: T0/T1 (2026, 7), T2 (11, 13), F (17, 19, 23). C dung seed moi (mac dinh 29, 31, 37).
FORBIDDEN_SEEDS = {2026, 7, 11, 13, 17, 19, 23}
# Thu muc output cua cac test khac: cam doc/ghi (tranh nham ket qua).
FOREIGN_OUT_DIRS = ('tests_t2', os.sep + 'tests' + os.sep, 'tests_vs_runnable', 'trashSite')
HASH_P = 1099511628211
MASK64 = (1 << 64) - 1


# ---------------------------------------------------------------------------------------------------------------------
def require_inside(path, what, root=REPO_ROOT):
    rp = os.path.realpath(path)
    if not (rp == root or rp.startswith(root + os.sep)):
        raise SystemExit('ERROR: %s = %s (realpath %s) nam NGOAI repo %s' % (what, path, rp, root))
    if any(d in rp for d in FOREIGN_OUT_DIRS):
        raise SystemExit('ERROR: %s = %s thuoc output cua test khac (T/F) - C-tests khong dung' % (what, rp))
    return path


def read_only_other_repo(path, what):
    """Output cua repo kia: chi doc (c_compare / c_summary)."""
    rp = os.path.realpath(path)
    if rp == REPO_ROOT or rp.startswith(REPO_ROOT + os.sep):
        raise SystemExit('ERROR: %s = %s nam trong chinh repo nay, phai la repo kia' % (what, rp))
    if not os.path.isdir(rp):
        raise SystemExit('ERROR: %s = %s khong ton tai' % (what, rp))
    return rp


def check_run_id(run_id):
    if not run_id.startswith('C-'):
        raise SystemExit("ERROR: RUN_ID phai bat dau bang 'C-' (nhan %r)" % run_id)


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
            raise SystemExit('ERROR: thieu input %s (chay c_setup_inputs.sh)' % p)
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
    stopTo = sorted(sample(pool, n_stopto)) hoac toan bo pool (n_stopto <= 0). C3: stopFr = toan bo pool."""
    check_run_id(run_id)
    if seed in FORBIDDEN_SEEDS:
        raise SystemExit('ERROR: seed %d da dung o T0/T1/T2/F - chon seed khac' % seed)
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
    """List record golden [stopFr, stopTo, timeFr, timeTo, path, flag] -> dict mang (so toan khung C3)."""
    paths = [r[4] for r in records]
    h, lens = path_hashes(paths)
    nodefr = np.fromiter((p[0] if p else -1 for p in paths), dtype=np.int64, count=len(paths))
    nodeto = np.fromiter((p[-1] if p else -1 for p in paths), dtype=np.int64, count=len(paths))
    col = lambda i: np.fromiter((r[i] for r in records), dtype=np.int64, count=len(records))
    return {'stopFr': col(0), 'stopTo': col(1), 'timeFr': col(2), 'timeTo': col(3), 'flag': col(5),
            'pathLen': lens, 'pathHash': h, 'nodeFr': nodefr, 'nodeTo': nodeto}


ARRAY_FIELDS = ('timeFr', 'timeTo', 'flag', 'pathLen', 'pathHash', 'nodeFr', 'nodeTo')
