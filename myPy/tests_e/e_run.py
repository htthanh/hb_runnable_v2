"""E-tests (EXP-HB-008) - phia hb_runnable_v2: chay P2 (calcShortestPathsSubset_v4) cua CHINH repo nay, doi chieu
voi hb_fast_python moi (kernel dial). Chi co o hb_runnable_v2/myPy/tests_e/ (phia hb_fast_python co e_run.py rieng,
cung giao dien dong lenh, them --sp-algo / --dial-order). Khong doi code P2.

  python e_run.py sample --run-id E-... --test-id E1 --window 7,10 --n-stopfr 10 --n-stopto 0 --seed 59
  python e_run.py run    --run-id E-... --test-id E1 --rep 1                    # 1 process
  python e_run.py run    --run-id E-... --test-id E3 --rep 1 --workers 40 --sched dynamic --chunk 10

Input : <repo>/myPy/outputs/pickles/ (GttTransit_v2, dfNdDetails_v2, dfAllTransfers, stopPairsDist).
Output: <repo>/myPy/tests_e/out/<RUN_ID>/<test>_P2_r<rep>/ (shortestPaths_*.pkl, manifest.json, run.log;
        E1/E2/Ex them path_metrics.npz + counts.json)

Cac thanh phan thoi gian (doi ung voi phia HF):
  load_s   : doc 4 pickle (do thi transit + dfNdDetails + transfers + stopPairsDist)
  prep_s   : addTransferEdgesAllStops (them canh chuyen tiep cua khung vao do thi)
  kernel_s : ham calcShortestPathsSubset_v4 TRU thoi gian pickle.dump output ben trong ham (dump_s)
  per_stopfr: thoi gian tung stopFr (moc thoi gian ngay sau moi stopFr, qua hook utils.printMemoryUsage)
             + so loi goi igraph gop (nSpCalls trong log)
Hook chi do thoi gian, khong doi logic cua P2.
So lieu phu (E1/E2/Ex, SAU kernel, khong tinh thoi gian): e_shared.path_metrics tren dfNdDetails cua repo nay
  -> path_metrics.npz (so transfer tung record) + counts.json (dem betweenness, route usage tren mau).
"""
import argparse
import multiprocessing as mp
import os
import pickle
import random
import re
import resource
import sys
import time

import e_shared as C

MYPY_DIR = os.path.dirname(C.TESTS_DIR)
if MYPY_DIR not in sys.path:
    sys.path.insert(0, MYPY_DIR)
PICKLES_DIR = os.path.join(MYPY_DIR, 'outputs', 'pickles')
PICKLE_FILES = ['GttTransit_v2.pkl', 'dfNdDetails_v2.pkl', 'dfAllTransfers.pkl', 'stopPairsDist.pkl']
LABEL = 'P2'

_G = {}          # trang thai chia se voi worker (fork)
_DUMP = [0.0]    # thoi gian pickle.dump trong process hien tai


def check_repo():
    ident = C.repo_identity()
    if ident['repo'] != 'hb_runnable_v2':
        raise SystemExit('ERROR: e_run.py nay chi chay trong hb_runnable_v2')
    return ident


def all_stops(dfNd, window):
    """Giong calcShortestPathsMultip: stop co node trong window."""
    import constants as const
    stn, tm = const.dfNdDetailsCols.StationId.name, const.dfNdDetailsCols.time.name
    return list(set(dfNd[stn].loc[(dfNd[tm] >= window[0]) & (dfNd[tm] <= window[1])].values.tolist()))


# ---------------------------------------------------------------------------------------------------------------------
def cmd_sample(a):
    check_repo()
    window = C.parse_window(a.window)
    p = C.input_files(PICKLES_DIR, ['dfNdDetails_v2.pkl'])
    dfNd = pickle.load(open(p['dfNdDetails_v2.pkl'], 'rb'))
    stops = all_stops(dfNd, window)
    s = C.make_sample_obj(a.run_id, a.test_id, window, stops, a.n_stopfr, a.n_stopto, a.seed, 'hb_runnable_v2')
    d = os.path.join(C.OUT_ROOT, a.run_id)
    C.require_inside(d, 'out')
    os.makedirs(d, exist_ok=True)
    out = os.path.join(d, 'sample_%s.json' % a.test_id)
    if os.path.exists(out):
        raise SystemExit('ERROR: %s da ton tai' % out)
    C.save_json(s, out)
    print('[E] sample %s: %d stopFr x %d stopTo (allStops %d, sha %s) -> %s' %
          (a.test_id, s['n_stopfr'], s['n_stopto'], s['n_allstops'], s['allstops_sha256'][:12], out))


# ---------------------------------------------------------------------------------------------------------------------
class _PickleShim:
    """Thay module pickle trong ttgAnalysisMultip_v2: do thoi gian pickle.dump (ghi output), giu nguyen ket qua."""
    def __getattr__(self, name):
        return getattr(pickle, name)

    @staticmethod
    def dump(obj, f, *args, **kw):
        t = time.perf_counter()
        pickle.dump(obj, f, *args, **kw)
        _DUMP[0] += time.perf_counter() - t


def _install_hooks(ttg, stamps):
    ttg.pickle = _PickleShim()
    orig = ttg.utils.printMemoryUsage

    def hooked(part):
        stamps.append(time.perf_counter())
        return orig(part)
    ttg.utils.printMemoryUsage = hooked


def _chunk_worker(args):
    """E3: mot worker xu ly mot nhom stopFr (dynamic) hoac mot partition (static)."""
    idx, chunk = args
    ttg = _G['ttg']
    _DUMP[0] = 0.0
    t = time.perf_counter()
    ttg.calcShortestPathsSubset_v4(_G['gtt'], chunk, _G['stopTo'], _G['window'], _G['dfNd'], _G['spd'], idx,
                                   _G['out'])
    return idx, len(chunk), time.perf_counter() - t, _DUMP[0], os.getpid()


def cmd_run(a):
    t_proc0 = time.perf_counter()
    ident = check_repo()
    smp = C.load_sample(os.path.join(C.OUT_ROOT, a.run_id, 'sample_%s.json' % a.test_id), a.run_id, a.test_id)
    out = C.run_dir(a.run_id, a.test_id, LABEL, a.rep)
    sys.stdout = C.Tee(os.path.join(out, 'run.log'))
    print('[E] %s %s %s r%d repo=%s@%s' % (a.run_id, a.test_id, LABEL, a.rep, ident['repo'], ident['commit_short']),
          flush=True)
    t = time.perf_counter()
    files = C.input_files(PICKLES_DIR, PICKLE_FILES)
    in_sha = {fn: C.sha256_file(p) for fn, p in files.items()}
    sample_sha = C.sha256_file(os.path.join(C.OUT_ROOT, a.run_id, 'sample_%s.json' % a.test_id))
    sha_s = time.perf_counter() - t
    print('[E] sha256 inputs + sample - %.1f s' % sha_s, flush=True)

    import ttgAnalysisMultip_v2 as ttg
    window = smp['window']
    t_wall0 = time.perf_counter()
    t = time.perf_counter()
    gtt = pickle.load(open(files['GttTransit_v2.pkl'], 'rb'))
    dfNd = pickle.load(open(files['dfNdDetails_v2.pkl'], 'rb'))
    dfTr = pickle.load(open(files['dfAllTransfers.pkl'], 'rb'))
    spd = pickle.load(open(files['stopPairsDist.pkl'], 'rb'))
    load_s = time.perf_counter() - t
    t = time.perf_counter()
    ttg.addTransferEdgesAllStops(gtt, dfTr, window)
    prep_s = time.perf_counter() - t
    del dfTr
    stops = all_stops(dfNd, window)
    if C.sha256_obj(sorted(int(s) for s in stops)) != smp['allstops_sha256']:
        raise SystemExit('ERROR: allStops cua repo nay khac allStops cua mau')
    print('[E] load %.1f s, prep (addTransferEdgesAllStops) %.1f s, |V|=%d |E|=%d' %
          (load_s, prep_s, gtt.vcount(), gtt.ecount()), flush=True)

    stamps = []
    _install_hooks(ttg, stamps)
    man = {'experiment': C.EXPERIMENT, 'test_id': a.test_id, 'run_id': a.run_id, 'rep': a.rep, 'label': LABEL,
           'function': 'calcShortestPathsSubset_v4', **ident, 'sample_sha256': sample_sha,
           'allstops_sha256': smp['allstops_sha256'], 'seed': smp['seed'], 'window': window,
           'n_stopfr': smp['n_stopfr'], 'n_stopto': smp['n_stopto'], 'inputs_sha256': in_sha, 'sha_s': sha_s,
           'load_s': load_s, 'prep_s': prep_s, 'env': C.env_info()}

    if a.test_id in C.SAMPLE_TESTS:
        _DUMP[0] = 0.0
        t = time.perf_counter()
        ttg.calcShortestPathsSubset_v4(gtt, smp['stopFr'], smp['stopTo'], window, dfNd, spd, 0, out)
        elapsed = time.perf_counter() - t
        kernel = elapsed - _DUMP[0]
        sys.stdout.flush()
        log = open(os.path.join(out, 'run.log')).read()
        warned = set(int(x) for x in re.findall(r'WARNING: process \d+ - stopFr (\d+) has no nodes', log))
        calls = [int(x) for x in re.findall(r'stopFr completed .*? nSpCalls (\d+)', log)]
        done = [s for s in smp['stopFr'] if s not in warned]
        if len(done) != len(stamps) or len(calls) != len(stamps):
            raise SystemExit('ERROR: khong khop so stopFr (%d) / moc thoi gian (%d) / nSpCalls (%d)' %
                             (len(done), len(stamps), len(calls)))
        per, prev, prevc = [], t, 0
        for s, st, c in zip(done, stamps, calls):
            per.append({'stopFr': s, 's': st - prev, 'n_search': c - prevc})
            prev, prevc = st, c
        man.update({'mode': 'sample', 'workers': 1, 'elapsed_s': elapsed, 'dump_s': _DUMP[0], 'kernel_s': kernel,
                    'kernel_per_stopfr_s': kernel / max(1, len(done)), 'n_search': calls[-1] if calls else 0,
                    'n_stopfr_no_nodes': len(warned), 'per_stopfr': per, 'max_rss_mib': C.max_rss_mib()})
        # so lieu phu, cung ham voi phia HF (khong tinh thoi gian)
        import numpy as np
        with open(os.path.join(out, 'shortestPaths_0.pkl'), 'rb') as fh:
            records = pickle.load(fh)
        node_stop, node_dr, dr_names = C.node_maps(dfNd)
        ntr, bcc, rcc = C.path_metrics(records, node_stop, node_dr, dr_names)
        np.savez(os.path.join(out, 'path_metrics.npz'), stopFr=np.array([r[0] for r in records], dtype=np.int64),
                 stopTo=np.array([r[1] for r in records], dtype=np.int64), n_transfers=ntr)
        C.save_json({'bc': {str(k): v for k, v in bcc.items()}, 'rc': rcc}, os.path.join(out, 'counts.json'))
    else:
        # E3: toan khung, W worker. dynamic = Pool.imap_unordered theo nhom --chunk stopFr (giong lich dong
        # cua hbfpy); static = W partition co dinh (giong calcShortestPathsMultip: shuffle + round-robin).
        _G.update({'ttg': ttg, 'gtt': gtt, 'dfNd': dfNd, 'spd': spd, 'stopTo': smp['stopTo'], 'window': window,
                   'out': out})
        stopFr = list(smp['stopFr'])
        if a.sched == 'dynamic':
            chunks = [stopFr[i:i + a.chunk] for i in range(0, len(stopFr), a.chunk)]
        else:
            random.Random(smp['seed']).shuffle(stopFr)
            chunks = [stopFr[i::a.workers] for i in range(a.workers)]
        ctx = mp.get_context('fork')
        res = []
        t = time.perf_counter()
        with ctx.Pool(processes=a.workers) as pool:
            it = pool.imap_unordered(_chunk_worker, list(enumerate(chunks)), chunksize=1)
            for r in it:
                res.append(r)
        wall = time.perf_counter() - t
        busy = sum(r[2] for r in res)
        dump = sum(r[3] for r in res)
        man.update({'mode': 'full', 'workers': a.workers, 'sched': a.sched, 'chunk': a.chunk,
                    'n_chunks': len(chunks), 'kernel_s': wall, 'busy_s_sum': busy, 'dump_s_sum': dump,
                    'kernel_busy_excl_dump_s_sum': busy - dump, 'parallel_efficiency': busy / (wall * a.workers),
                    'chunk_s_max': max(r[2] for r in res), 'chunk_s_min': min(r[2] for r in res),
                    'max_rss_mib': C.max_rss_mib(), 'max_rss_children_mib': C.max_rss_mib(resource.RUSAGE_CHILDREN)})
    man['total_wall_s'] = time.perf_counter() - t_wall0     # load + prep + kernel (khong gom sha256)
    man['process_wall_s'] = time.perf_counter() - t_proc0
    man['finished'] = time.strftime('%Y-%m-%dT%H:%M:%S%z')
    C.save_json(man, os.path.join(out, 'manifest.json'))
    print('[E] done %s %s r%d: load %.1f + prep %.1f + kernel %.1f s, maxRSS %.0f MiB' %
          (a.test_id, LABEL, a.rep, load_s, prep_s, man['kernel_s'], man['max_rss_mib']), flush=True)


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest='cmd', required=True)
    s = sub.add_parser('sample')
    r = sub.add_parser('run')
    for p in (s, r):
        p.add_argument('--run-id', required=True)
        p.add_argument('--test-id', required=True, choices=C.TEST_IDS)
    s.add_argument('--window', default='7,10')
    s.add_argument('--n-stopfr', type=int, default=0)
    s.add_argument('--n-stopto', type=int, default=0)
    s.add_argument('--seed', type=int, required=True)
    r.add_argument('--rep', type=int, default=1)
    r.add_argument('--workers', type=int, default=1)
    r.add_argument('--sched', choices=['dynamic', 'static'], default='dynamic')
    r.add_argument('--chunk', type=int, default=10)
    a = ap.parse_args()
    C.check_run_id(a.run_id)
    if a.cmd == 'run' and a.test_id in C.FULL_TESTS and a.workers < 2:
        raise SystemExit('ERROR: E3 can --workers >= 2')
    if a.cmd == 'run' and a.test_id in C.SAMPLE_TESTS and a.workers != 1:
        raise SystemExit('ERROR: E1/E2/Ex chay 1 process (--workers 1)')
    cmd_sample(a) if a.cmd == 'sample' else cmd_run(a)


if __name__ == '__main__':
    main()
