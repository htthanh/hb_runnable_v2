#!/usr/bin/env bash
# M-tests (EXP-HB-010; lan dau EXP-HB-009): hb_runnable_v2 (P2) so voi hb_my_python (MY, pipeline v6-2026, kernel
# Numba K5 mac dinh), buoc 5 + metric - tinh dung
# (moi truong, ke ca path, va metric ProxDens / avgDist / betweenness) va thoi gian. FILE NAY GIONG HET o
# hb_runnable_v2/myPy/tests_m/ va hb_my_python/tests_m/. Chay trong tmux (session 'm'), sau m_setup_inputs.sh.
# Chi chay khi Thanh ra lenh.
#
#   RUN_ID=M-$(date +%Y%m%d) bash run_m.sh                 # mac dinh: M1 M2 M3
#   TESTS="Mx" RUN_ID=M-...-smoke bash run_m.sh             # tu kiem nhanh (2 stopFr x 50 stopTo)
#   MY_PREP_FROM=M-...-smoke RUN_ID=M-... bash run_m.sh     # dung lai do thi MY cua RUN_ID khac (co kiem)
#   MY_PREP_FROM=M-20261130 ...                              # dung lai do thi cua EXP-HB-009 (bo sinh canh/do thi khong doi)
#
# Bien moi truong (mac dinh):
#   V2 ($HOME/hb_runnable_v2)  MY ($HOME/hb_my_python)  PY (python)  WINDOW (7,10)
#   GOLD ($HOME/htthanhdata/src/busnet-master-original) -- MY doc input TRUC TIEP tu day (chi doc, khong copy)
#   MAX_LOAD (1.0)  PIN_CPU (2; de trong = khong ghim CPU)  MIN_MEM_GB_M3 (100)  MY_PREP_FROM (rong = dung moi)
#   MY_KERNEL (numba; 'python' = kernel K1 nhu EXP-HB-009)
#   KC_SEED (109) KC_NSRC (6) -- kiem kernel Numba == kernel Python (m_kernel_check.py) ngay sau prep, truoc moi test
#   M1: M1_NFR (10)  M1_SEED (97)  M1_REPS (3)  -- 10 stopFr x toan bo stopTo, 1 process, moi ben 3 lan
#   M2: M2_NFR (40)  M2_SEED (101) M2_REPS (2)  -- 40 stopFr x toan bo stopTo, 1 process, moi ben 2 lan
#   M3: M3_WORKERS (40) M3_SCHED (dynamic) M3_CHUNK (10) M3_SEED (103) -- toan khung, cung so worker, moi ben 1 lan
#   Mx: MX_NFR (2) MX_NTO (50) MX_SEED (107)
#   (seed cua EXP-HB-009: 73, 79, 83, 89 - bi cam trong m_shared.py)
set -uo pipefail
V2=${V2:-$HOME/hb_runnable_v2}
MY=${MY:-$HOME/hb_my_python}
GOLD=${GOLD:-$HOME/htthanhdata/src/busnet-master-original}
PY=${PY:-python}
RUN_ID=${RUN_ID:?dat RUN_ID, vd RUN_ID=M-20261201}
TESTS=${TESTS:-"M1 M2 M3"}
WINDOW=${WINDOW:-7,10}
MAX_LOAD=${MAX_LOAD:-1.0}
PIN_CPU=${PIN_CPU-2}
MIN_MEM_GB_M3=${MIN_MEM_GB_M3:-100}
MY_PREP_FROM=${MY_PREP_FROM:-}
MY_KERNEL=${MY_KERNEL:-numba}
KC_SEED=${KC_SEED:-109}; KC_NSRC=${KC_NSRC:-6}
M1_NFR=${M1_NFR:-10}; M1_SEED=${M1_SEED:-97}; M1_REPS=${M1_REPS:-3}
M2_NFR=${M2_NFR:-40}; M2_SEED=${M2_SEED:-101}; M2_REPS=${M2_REPS:-2}
M3_WORKERS=${M3_WORKERS:-40}; M3_SCHED=${M3_SCHED:-dynamic}; M3_CHUNK=${M3_CHUNK:-10}; M3_SEED=${M3_SEED:-103}
MX_NFR=${MX_NFR:-2}; MX_NTO=${MX_NTO:-50}; MX_SEED=${MX_SEED:-107}
D2=$V2/myPy/tests_m; DM=$MY/tests_m
O2=$D2/out/$RUN_ID; OM=$DM/out/$RUN_ID
SHARED="m_shared.py m_compare.py m_summary.py run_m.sh m_setup_inputs.sh README.md"
export MPLBACKEND=Agg

die() { echo "PREFLIGHT ERROR: $*"; exit 2; }
ts() { date '+%Y-%m-%d %H:%M:%S'; }

# ---------- preflight ----------
case "$RUN_ID" in M-*) ;; *) die "RUN_ID phai bat dau bang 'M-' (tranh nham voi T/F/C/D/E)";; esac
[ "$(basename "$(git -C "$V2" remote get-url origin)" .git)" = hb_runnable_v2 ] || die "$V2 khong phai hb_runnable_v2"
[ "$(basename "$(git -C "$MY" remote get-url origin)" .git)" = hb_my_python ] || die "$MY khong phai hb_my_python"
for R in "$V2" "$MY"; do
  [ -z "$(git -C "$R" status --porcelain --untracked-files=no)" ] || die "$R co file da track bi sua chua commit"
done
for f in $SHARED; do cmp -s "$D2/$f" "$DM/$f" || die "$f o 2 repo khac nhau (git pull ca 2 repo)"; done
grep -q "def calcShortestPathsSubset_v4" "$V2/myPy/ttgAnalysisMultip_v2.py" || die "V2 chua co P2"
grep -q "class HeapSearch" "$MY"/29_part_b591b1_*_v6-2026.py 2>/dev/null || die "MY chua co v6 ban K1 (git pull hb_my_python)"
[ -f "$MY/29_part_b591a_v6-2026_build_graph.py" ] && [ -f "$MY/29_part_b591c_v6-2026_postproc.py" ] || die "MY thieu builder/postproc"
case "$MY_KERNEL" in numba|python) ;; *) die "MY_KERNEL phai la numba hoac python";; esac
grep -q "def compile_numba_kernel" "$MY"/29_part_b591b1_*_v6-2026.py 2>/dev/null || die "MY chua co kernel Numba K5 (git pull hb_my_python)"
[ -f "$DM/m_kernel_check.py" ] || die "MY thieu tests_m/m_kernel_check.py"
if [ "$MY_KERNEL" = numba ]; then $PY -c "import numba" 2>/dev/null || die "moi truong thieu numba (pip install numba)"; fi
for f in GttTransit_v2.pkl dfNdDetails_v2.pkl dfAllTransfers.pkl stopPairsDist.pkl ndIDict_v2.pkl; do
  p=$V2/myPy/outputs/pickles/$f; [ -f "$p" ] && [ ! -L "$p" ] || die "thieu $p hoac la symlink (chay m_setup_inputs.sh)"
  p=$GOLD/myPy/outputs/pickles/$f; [ -f "$p" ] || die "thieu input golden $p"
done
[ -d "$GOLD/data/stopSeq" ] || die "thieu $GOLD/data/stopSeq"
$PY -c "import numpy, pandas, igraph, pyproj" 2>/dev/null || die "moi truong thieu numpy/pandas/igraph/pyproj (buoc 1 cua MY can igraph + pyproj)"
[ -e "$O2" ] && die "$O2 da ton tai - doi RUN_ID"
[ -e "$OM" ] && die "$OM da ton tai - doi RUN_ID"
OTHER=$(ps -eo pid=,args= | grep -E "t2_run.py|f_run.py|t1_run.py|t0_target_set.py|c_run.py|d_run.py|e_run.py|m_run.py|hbfpy run|python main.py|_v6-2026|htthanh_generate_edges_bytype" \
        | grep -v -E "grep|run_m.sh" || true)
[ -z "$OTHER" ] || die "dang co tien trinh test khac: $OTHER"
LOAD=$(cut -d' ' -f1 /proc/loadavg 2>/dev/null || sysctl -n vm.loadavg | awk '{print $2}')
awk -v l="$LOAD" -v m="$MAX_LOAD" 'BEGIN{exit !(l<=m)}' || die "load average $LOAD > $MAX_LOAD"
PIN=""
if [ -n "$PIN_CPU" ]; then command -v taskset >/dev/null && PIN="taskset -c $PIN_CPU" || echo "WARN: khong co taskset, khong ghim CPU"; fi
case " $TESTS " in *" M3 "*)
  MEMG=$(awk '/MemAvailable/{printf "%d", $2/1048576}' /proc/meminfo 2>/dev/null || echo 999)
  [ "$MEMG" -ge "$MIN_MEM_GB_M3" ] || die "M3 can >= $MIN_MEM_GB_M3 GB RAM trong (con $MEMG GB)";;
esac

mkdir -p "$O2" "$OM"
exec > >(tee -a "$O2/run_m.log") 2>&1
echo "[$(ts)] ===== run_m START RUN_ID=$RUN_ID TESTS=$TESTS WINDOW=$WINDOW MY_PREP_FROM=${MY_PREP_FROM:-<moi>} MY_KERNEL=$MY_KERNEL"
echo "V2=$V2 @ $(git -C "$V2" rev-parse --short HEAD)   MY=$MY @ $(git -C "$MY" rev-parse --short HEAD)   load=$LOAD   pin='${PIN}'"
(lscpu 2>/dev/null | grep -E "Model name|^CPU\(s\)|Thread|MHz" || sysctl -n machdep.cpu.brand_string) | sed 's/^/  /'
cp -p "$0" "$O2/run_m.sh.used" 2>/dev/null || true
FAIL=0

# ---------- MY: buoc 1 + 2 (do thi v6), mot lan cho RUN_ID ----------
echo "[$(ts)] START prep MY"
if [ -n "$MY_PREP_FROM" ]; then
  (cd "$DM" && $PY m_run.py prep --run-id "$RUN_ID" --window "$WINDOW" --gold "$GOLD" --reuse-from "$MY_PREP_FROM") || die "MY prep (reuse) that bai"
else
  (cd "$DM" && $PY m_run.py prep --run-id "$RUN_ID" --window "$WINDOW" --gold "$GOLD") || die "MY prep that bai"
fi
echo "[$(ts)] END   prep MY"

# ---------- MY: kernel Numba (K5) phai trung tung phan tu voi kernel Python (K1), truoc moi test ----------
if [ "$MY_KERNEL" = numba ]; then
  echo "[$(ts)] START kernel check (seed $KC_SEED, $KC_NSRC nguon tren do thi that)"
  (cd "$DM" && $PIN $PY m_kernel_check.py --out "$OM/kernel_check.json" --graph "$OM/prep/graph.npz" \
      --n-sources "$KC_NSRC" --seed "$KC_SEED") || die "kernel Numba KHAC kernel Python (xem $OM/kernel_check.json)"
  echo "[$(ts)] END   kernel check"
fi

# Lam nong page cache cho input cua CA HAI ben (cong bang)
t0=$(date +%s); cat "$V2"/myPy/outputs/pickles/*.pkl "$OM"/prep/graph*.np* > /dev/null; echo "[$(ts)] warm page cache $(( $(date +%s) - t0 )) s"

sample() {  # sample <test> <nfr> <nto> <seed>: moi repo tu sinh mau tu input cua minh; 2 file phai giong het
  (cd "$D2" && $PY m_run.py sample --run-id "$RUN_ID" --test-id "$1" --window "$WINDOW" --n-stopfr "$2" --n-stopto "$3" --seed "$4") || die "V2 khong sinh duoc mau $1"
  (cd "$DM" && $PY m_run.py sample --run-id "$RUN_ID" --test-id "$1" --window "$WINDOW" --n-stopfr "$2" --n-stopto "$3" --seed "$4") || die "MY khong sinh duoc mau $1"
  cmp -s "$O2/sample_$1.json" "$OM/sample_$1.json" || die "mau $1 cua 2 repo KHAC NHAU (allStops cua do thi v6 khac allStops cua P2?)"
  echo "[$(ts)] sample $1: 2 repo giong het ($(sha256sum "$O2/sample_$1.json" 2>/dev/null | cut -c1-12))"
}
run1() {  # run1 <P2|MY> <test> <rep> [extra args]
  local who=$1 t=$2 r=$3; shift 3
  local dir=$D2
  [ "$who" = MY ] && dir=$DM
  echo "[$(ts)] START $t $who r$r"
  [ "$who" = MY ] && set -- "$@" --kernel "$MY_KERNEL"
  (cd "$dir" && $PIN_CMD $PY m_run.py run --run-id "$RUN_ID" --test-id "$t" --rep "$r" "$@") || { echo "RUN FAILED $t $who r$r"; FAIL=1; }
  echo "[$(ts)] END   $t $who r$r"
}
cmpr() {  # cmpr <test> <p2 rep> <my rep>
  (cd "$D2" && $PY m_compare.py --run-id "$RUN_ID" --test-id "$1" --p2-rep "$2" --my-rep "$3" --other-root "$MY")
  local rc=$?; echo "[$(ts)] COMPARE $1 P2 r$2 vs MY r$3 EXIT=$rc"; [ $rc -eq 0 ] || FAIL=1
}
interleaved() {  # interleaved <test> <reps>: lan le P2 truoc, lan chan MY truoc (can bang thu tu)
  for r in $(seq 1 "$2"); do
    if [ $((r % 2)) -eq 1 ]; then run1 P2 "$1" "$r"; run1 MY "$1" "$r"; else run1 MY "$1" "$r"; run1 P2 "$1" "$r"; fi
  done
  for r in $(seq 1 "$2"); do cmpr "$1" "$r" "$r"; done
}

for T in $TESTS; do
  case $T in
    M1) PIN_CMD=$PIN; sample M1 "$M1_NFR" 0 "$M1_SEED"; interleaved M1 "$M1_REPS" ;;
    M2) PIN_CMD=$PIN; sample M2 "$M2_NFR" 0 "$M2_SEED"; interleaved M2 "$M2_REPS" ;;
    Mx) PIN_CMD=$PIN; sample Mx "$MX_NFR" "$MX_NTO" "$MX_SEED"; interleaved Mx 1 ;;
    M3) PIN_CMD=""
        sample M3 0 0 "$M3_SEED"
        ( while :; do echo "$(date +%T) $(grep MemAvailable /proc/meminfo 2>/dev/null)"; sleep 5; done ) > "$O2/memlog_M3.txt" 2>&1 &
        MEMPID=$!
        run1 P2 M3 1 --workers "$M3_WORKERS" --sched "$M3_SCHED" --chunk "$M3_CHUNK"
        run1 MY M3 1 --workers "$M3_WORKERS" --sched "$M3_SCHED" --chunk "$M3_CHUNK"
        kill $MEMPID 2>/dev/null
        cmpr M3 1 1 ;;
    *) echo "TESTS khong hop le: $T"; FAIL=1 ;;
  esac
done

(cd "$D2" && $PY m_summary.py --run-id "$RUN_ID" --other-root "$MY") || FAIL=1
cp -p "$O2/m_summary.md" "$O2/m_summary.json" "$OM/" 2>/dev/null || true
echo "[$(ts)] ===== run_m XONG"
echo "EXIT=$FAIL"
exit $FAIL
