"""M-tests (EXP-HB-009) - phia hb_runnable_v2: chay P2 (calcShortestPathsSubset_v4) cua CHINH repo nay, doi chieu
voi pipeline v6-2026 cua hb_my_python (MY). Chi co o hb_runnable_v2/myPy/tests_m/ (phia hb_my_python co m_run.py
rieng, cung giao dien sample/run). Khong doi code P2.

  python m_run.py sample --run-id M-... --test-id M1 --window 7,10 --n-stopfr 10 --n-stopto 0 --seed 73
  python m_run.py run    --run-id M-... --test-id M1 --rep 1                    # 1 process
  python m_run.py run    --run-id M-... --test-id M3 --rep 1 --workers 40 --sched dynamic --chunk 10

Input : <repo>/myPy/outputs/pickles/ (GttTransit_v2, dfNdDetails_v2, dfAllTransfers, stopPairsDist; ndIDict_v2 chi
        dung cho tham chieu metric, sau kernel).
Output: <repo>/myPy/tests_m/out/<RUN_ID>/<test>_P2_r<rep>/ (shortestPaths_*.pkl, manifest.json, run.log;
        M1/M2/Mx them path_metrics.npz + counts.json; rep 1 them metrics_ref.json + ttgBC_0.csv)

Thoi gian (giong E-tests de so duoc voi EXP-HB-006/008):
  load_s   : doc 4 pickle;  prep_s : addTransferEdgesAllStops;
  kernel_s : calcShortestPathsSubset_v4 TRU thoi gian pickle.dump output (dump_s);
  per_stopfr: moc thoi gian sau moi stopFr (hook utils.printMemoryUsage) + nSpCalls trong log.
Tham chieu metric (M1/M2/Mx, rep 1, SAU kernel, khong tinh thoi gian): cac ham consolidateOutputFiles,
  getPathStops, calcProxDensity, isStopInPath, calcBetwCentral cua myPy/ttgPostprocMultip.py duoc doc NGUYEN VAN tu
  ma nguon (ast, khong import module de tranh phu thuoc folium/seaborn), chay tren record cua P2:
  ProxDens (6 danh muc) voi allStops = cac stop cua stopPairsDist (= G.nodes, N = 4350), so path qua stop
  (calcBetwCentral voi normalisedFactor = 1), avgDist = trung binh stopPairsDist * 1e-3 tren danh sach
  stopsFrV / stopsToV cua calcProxDensity (dinh nghia cua calcDistanceDistrib).
"""
import argparse
import ast
import multiprocessing as mp
import os
import pickle
import random
import re
import resource
import sys
import time

import m_shared as C

MYPY_DIR = os.path.dirname(C.TESTS_DIR)
if MYPY_DIR not in sys.path:
    sys.path.insert(0, MYPY_DIR)
PICKLES_DIR = os.path.join(MYPY_DIR, 'outputs', 'pickles')
PICKLE_FILES = ['GttTransit_v2.pkl', 'dfNdDetails_v2.pkl', 'dfAllTransfers.pkl', 'stopPairsDist.pkl']
NDIDICT_FILE = 'ndIDict_v2.pkl'
LABEL = 'P2'
HB_METRIC_FUNCS = ('getPathStops', 'consolidateOutputFiles', 'isStopInPath', 'calcProxDensity', 'calcBetwCentral')
PROX_ORDER = ('u30', '3060', '6090', 'u60', 'u90', 'o90')   # thu tu tra ve cua calcProxDensity

_G = {}
_DUMP = [0.0]


def check_repo():
    ident = C.repo_identity()
    if ident['repo'] != 'hb_runnable_v2':
        raise SystemExit('ERROR: m_run.py nay chi chay trong hb_runnable_v2')
    return ident


def all_stops(dfNd, window):
    """Giong calcShortestPathsMultip: stop co node trong window."""
    import constants as const
    stn, tm = const.dfNdDetailsCols.StationId.name, const.dfNdDetailsCols.time.name
    return list(set(dfNd[stn].loc[(dfNd[tm] >= window[0]) & (dfNd[tm] <= window[1])].values.tolist()))


def cmd_sample(a):
    check_repo()
    window = C.parse_window(a.window)
    p = C.input_files(PICKLES_DIR, ['dfNdDetails_v2.pkl'])
    dfNd = pickle.load(open(p['dfNdDetails_v2.pkl'], 'rb'))
    s = C.make_sample_obj(a.run_id, a.test_id, window, all_stops(dfNd, window), a.n_stopfr, a.n_stopto, a.seed)
    C.write_sample(a.run_id, a.test_id, s)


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
    idx, chunk = args
    ttg = _G['ttg']
    _DUMP[0] = 0.0
    t = time.perf_counter()
    ttg.calcShortestPathsSubset_v4(_G['gtt'], chunk, _G['stopTo'], _G['window'], _G['dfNd'], _G['spd'], idx,
                                   _G['out'])
    return idx, len(chunk), time.perf_counter() - t, _DUMP[0], os.getpid()


# ---------------------------------------------------------------------------------------------------------------------
def load_hb_postproc_functions():
    """Doc nguyen van cac ham metric cua myPy/ttgPostprocMultip.py (ast) va thuc thi chung trong mot namespace co
    cac module ma chung dung (pd, pickle, time, multiprocessing, utils, const). Khong import ttgPostprocMultip."""
    import multiprocessing
    import pandas
    import constants
    import utilities
    path = os.path.join(MYPY_DIR, 'ttgPostprocMultip.py')
    src = open(path).read()
    tree = ast.parse(src)
    nodes = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in HB_METRIC_FUNCS]
    found = {n.name for n in nodes}
    if found != set(HB_METRIC_FUNCS):
        raise SystemExit('ERROR: ttgPostprocMultip.py thieu ham %s' % sorted(set(HB_METRIC_FUNCS) - found))
    ns = {'pd': pandas, 'pickle': pickle, 'time': time, 'multiprocessing': multiprocessing, 'utils': utilities,
          'const': constants}
    exec(compile(ast.Module(body=nodes, type_ignores=[]), path, 'exec'), ns)
    return ns, C.sha256_file(path)


def metric_reference(out, rec_file, spd, ndIDict):
    """ProxDens, so path qua stop va avgDist cua hb_runnable tren record cua P2 (xem docstring module)."""
    import numpy as np
    ns, src_sha = load_hb_postproc_functions()
    t = time.perf_counter()
    df = ns['consolidateOutputFiles']([rec_file], dfAllTransfers=None, ndIDict=ndIDict)
    g_nodes = sorted({int(k.split('_')[0]) for k in spd})
    prox = ns['calcProxDensity'](allStops=g_nodes, dfAllShortestPaths=df)
    ns['calcBetwCentral'](g_nodes, 1, df, 0, out)            # -> out/ttgBC_0.csv, normBetwCentral = so path
    bc = {}
    with open(os.path.join(out, 'ttgBC_0.csv')) as f:
        f.readline()
        for line in f:
            s, v = line.rstrip('\n').split(',')
            bc[int(s)] = int(round(float(v)))
    per = {}
    for cat, dfp in zip(PROX_ORDER, prox):
        for row in dfp.itertuples(index=False):
            v = int(row.stopv)
            e = per.setdefault(str(v), {})
            e['frV_%s' % cat] = float(row.normProxDensFrV)
            e['toV_%s' % cat] = float(row.normProxDensToV)
            e['n_frV_%s' % cat] = len(row.stopsFrV)
            e['n_toV_%s' % cat] = len(row.stopsToV)
            for side, lst in (('fr', row.stopsFrV), ('to', row.stopsToV)):
                vals = np.array([spd['%d_%d' % (v, x)] * 1e-3 for x in lst], dtype=float)
                e['avgDist_nd%sV_%s' % (side, cat)] = float(vals.mean()) if len(vals) else float('nan')
    for v in g_nodes:
        per.setdefault(str(v), {})['n_paths_via_stop'] = bc.get(v, 0)
    ref = {'N': len(g_nodes), 'ttgPostprocMultip_sha256': src_sha, 'functions': list(HB_METRIC_FUNCS),
           'n_transit_records': int(len(df)), 'per_stop': per, 'metric_ref_s': time.perf_counter() - t}
    C.save_json(ref, os.path.join(out, 'metrics_ref.json'))
    print('[M] metric reference (ham cua hb_runnable): %d record transit, N = %d - %.1f s' %
          (len(df), len(g_nodes), ref['metric_ref_s']), flush=True)


# ---------------------------------------------------------------------------------------------------------------------
def cmd_run(a):
    t_proc0 = time.perf_counter()
    ident = check_repo()
    smp_path = os.path.join(C.OUT_ROOT, a.run_id, 'sample_%s.json' % a.test_id)
    smp = C.load_sample(smp_path, a.run_id, a.test_id)
    out = C.run_dir(a.run_id, a.test_id, LABEL, a.rep)
    sys.stdout = C.Tee(os.path.join(out, 'run.log'))
    print('[M] %s %s %s r%d repo=%s@%s' % (a.run_id, a.test_id, LABEL, a.rep, ident['repo'], ident['commit_short']),
          flush=True)
    t = time.perf_counter()
    files = C.input_files(PICKLES_DIR, PICKLE_FILES + [NDIDICT_FILE])
    in_sha = {fn: C.sha256_file(p) for fn, p in files.items()}
    sample_sha = C.sha256_file(smp_path)
    sha_s = time.perf_counter() - t
    print('[M] sha256 inputs + sample - %.1f s' % sha_s, flush=True)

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
    print('[M] load %.1f s, prep (addTransferEdgesAllStops) %.1f s, |V|=%d |E|=%d' %
          (load_s, prep_s, gtt.vcount(), gtt.ecount()), flush=True)

    stamps = []
    _install_hooks(ttg, stamps)
    man = {'experiment': C.EXPERIMENT, 'test_id': a.test_id, 'run_id': a.run_id, 'rep': a.rep, 'label': LABEL,
           'function': 'calcShortestPathsSubset_v4', **ident, 'sample_sha256': sample_sha,
           'allstops_sha256': smp['allstops_sha256'], 'seed': smp['seed'], 'window': window,
           'n_stopfr': smp['n_stopfr'], 'n_stopto': smp['n_stopto'], 'inputs_sha256': in_sha, 'sha_s': sha_s,
           'load_s': load_s, 'prep_s': prep_s, 'graph_v': gtt.vcount(), 'graph_e': gtt.ecount(),
           'env': C.env_info()}
    outputs = []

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
        # so lieu phu (khong tinh thoi gian)
        import numpy as np
        rec_file = os.path.join(out, 'shortestPaths_0.pkl')
        with open(rec_file, 'rb') as fh:
            records = pickle.load(fh)
        node_stop, node_dr, dr_names = C.node_maps_from(dfNd['gttNdID'].values, dfNd['StationId'].values,
                                                       dfNd['dirRoute'].values.tolist())
        ntr, bcc, rcc = C.path_metrics(records, node_stop, node_dr, dr_names)
        np.savez(os.path.join(out, 'path_metrics.npz'), stopFr=np.array([r[0] for r in records], dtype=np.int64),
                 stopTo=np.array([r[1] for r in records], dtype=np.int64), n_transfers=ntr)
        C.save_json({'bc': {str(k): v for k, v in bcc.items()}, 'rc': rcc}, os.path.join(out, 'counts.json'))
        outputs = ['shortestPaths_0.pkl', 'path_metrics.npz', 'counts.json']
        if a.rep == 1 and not a.no_metric_ref:
            ndIDict = pickle.load(open(files[NDIDICT_FILE], 'rb'))
            metric_reference(out, rec_file, spd, ndIDict)
            outputs += ['metrics_ref.json', 'ttgBC_0.csv']
            man['metric_ref'] = True
        else:
            man['metric_ref'] = False
    else:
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
            for r in pool.imap_unordered(_chunk_worker, list(enumerate(chunks)), chunksize=1):
                res.append(r)
        wall = time.perf_counter() - t
        busy = sum(r[2] for r in res)
        dump = sum(r[3] for r in res)
        man.update({'mode': 'full', 'workers': a.workers, 'sched': a.sched, 'chunk': a.chunk,
                    'n_chunks': len(chunks), 'kernel_s': wall, 'busy_s_sum': busy, 'dump_s_sum': dump,
                    'kernel_busy_excl_dump_s_sum': busy - dump, 'parallel_efficiency': busy / (wall * a.workers),
                    'chunk_s_max': max(r[2] for r in res), 'chunk_s_min': min(r[2] for r in res),
                    'max_rss_mib': C.max_rss_mib(), 'max_rss_children_mib': C.max_rss_mib(resource.RUSAGE_CHILDREN),
                    'metric_ref': False})
        outputs = ['shortestPaths_%d.pkl' % i for i in range(len(chunks))]
    man['total_wall_s'] = time.perf_counter() - t_wall0
    man['process_wall_s'] = time.perf_counter() - t_proc0
    man['outputs_sha256'] = C.outputs_sha256(out, outputs)
    man['finished'] = time.strftime('%Y-%m-%dT%H:%M:%S%z')
    C.save_json(man, os.path.join(out, 'manifest.json'))
    print('[M] done %s %s r%d: load %.1f + prep %.1f + kernel %.1f s, maxRSS %.0f MiB' %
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
    r.add_argument('--no-metric-ref', action='store_true', help='khong tinh tham chieu metric o rep 1')
    a = ap.parse_args()
    C.check_run_id(a.run_id)
    if a.cmd == 'run' and a.test_id in C.FULL_TESTS and a.workers < 2:
        raise SystemExit('ERROR: M3 can --workers >= 2')
    if a.cmd == 'run' and a.test_id in C.SAMPLE_TESTS and a.workers != 1:
        raise SystemExit('ERROR: M1/M2/Mx chay 1 process (--workers 1)')
    cmd_sample(a) if a.cmd == 'sample' else cmd_run(a)


if __name__ == '__main__':
    main()
