#!/usr/bin/env bash
# C-tests (EXP-HB-006): hb_runnable_v2 (P2) so voi hb_fast_python (HF), buoc 5 - tinh dung va thoi gian.
# FILE NAY GIONG HET o hb_runnable_v2/myPy/tests_c/ va hb_fast_python/tests_vs_v2/. Chay trong tmux (session 'c'),
# sau c_setup_inputs.sh. Chi chay khi Thanh ra lenh.
#
#   RUN_ID=C-$(date +%Y%m%d) bash run_c.sh                 # mac dinh: C1 C2 C3
#   TESTS="Cx" RUN_ID=C-...-smoke bash run_c.sh             # tu kiem nhanh (2 stopFr x 50 stopTo)
#
# Bien moi truong (mac dinh):
#   V2 ($HOME/hb_runnable_v2)  HF ($HOME/hb_fast_python)  PY (python)  WINDOW (7,10)
#   MAX_LOAD (1.0)  PIN_CPU (2; de trong = khong ghim CPU)  MIN_MEM_GB_C3 (100)
#   C1: C1_NFR (10)  C1_SEED (29) C1_REPS (3)   -- 10 stopFr x toan bo stopTo, 1 process, moi ben 3 lan
#   C2: C2_NFR (40)  C2_SEED (31) C2_REPS (2)   -- 40 stopFr x toan bo stopTo, 1 process, moi ben 2 lan
#   C3: C3_WORKERS (40) C3_SCHED (dynamic) C3_CHUNK (10) C3_SEED (37) -- toan khung, cung so worker, moi ben 1 lan
#   Cx: CX_NFR (2) CX_NTO (50) CX_SEED (41)
set -uo pipefail
V2=${V2:-$HOME/hb_runnable_v2}
HF=${HF:-$HOME/hb_fast_python}
PY=${PY:-python}
RUN_ID=${RUN_ID:?dat RUN_ID, vd RUN_ID=C-20261201}
TESTS=${TESTS:-"C1 C2 C3"}
WINDOW=${WINDOW:-7,10}
MAX_LOAD=${MAX_LOAD:-1.0}
PIN_CPU=${PIN_CPU-2}
MIN_MEM_GB_C3=${MIN_MEM_GB_C3:-100}
C1_NFR=${C1_NFR:-10}; C1_SEED=${C1_SEED:-29}; C1_REPS=${C1_REPS:-3}
C2_NFR=${C2_NFR:-40}; C2_SEED=${C2_SEED:-31}; C2_REPS=${C2_REPS:-2}
C3_WORKERS=${C3_WORKERS:-40}; C3_SCHED=${C3_SCHED:-dynamic}; C3_CHUNK=${C3_CHUNK:-10}; C3_SEED=${C3_SEED:-37}
CX_NFR=${CX_NFR:-2}; CX_NTO=${CX_NTO:-50}; CX_SEED=${CX_SEED:-41}
D2=$V2/myPy/tests_c; DH=$HF/tests_vs_v2
O2=$D2/out/$RUN_ID; OH=$DH/out/$RUN_ID
SHARED="c_shared.py c_compare.py c_summary.py run_c.sh c_setup_inputs.sh README.md"

die() { echo "PREFLIGHT ERROR: $*"; exit 2; }
ts() { date '+%Y-%m-%d %H:%M:%S'; }

# ---------- preflight ----------
case "$RUN_ID" in C-*) ;; *) die "RUN_ID phai bat dau bang 'C-' (tranh nham voi T0/T1/T2/F)";; esac
[ "$(basename "$(git -C "$V2" remote get-url origin)" .git)" = hb_runnable_v2 ] || die "$V2 khong phai hb_runnable_v2"
[ "$(basename "$(git -C "$HF" remote get-url origin)" .git)" = hb_fast_python ] || die "$HF khong phai hb_fast_python"
for R in "$V2" "$HF"; do
  [ -z "$(git -C "$R" status --porcelain --untracked-files=no)" ] || die "$R co file da track bi sua chua commit"
done
for f in $SHARED; do cmp -s "$D2/$f" "$DH/$f" || die "$f o 2 repo khac nhau (git pull ca 2 repo)"; done
grep -q "def calcShortestPathsSubset_v4" "$V2/myPy/ttgAnalysisMultip_v2.py" || die "V2 chua co P2"
for f in GttTransit_v2.pkl dfNdDetails_v2.pkl dfAllTransfers.pkl stopPairsDist.pkl; do
  p=$V2/myPy/outputs/pickles/$f; [ -f "$p" ] && [ ! -L "$p" ] || die "thieu $p hoac la symlink (chay c_setup_inputs.sh)"
done
for f in dfRoutes.pkl stopPairsDist.pkl G_wNdAttribs.pkl; do
  p=$HF/data/pickles/$f; [ -f "$p" ] && [ ! -L "$p" ] || die "thieu $p hoac la symlink (chay c_setup_inputs.sh)"
done
[ -e "$O2" ] && die "$O2 da ton tai - doi RUN_ID"
[ -e "$OH" ] && die "$OH da ton tai - doi RUN_ID"
OTHER=$(ps -eo pid=,args= | grep -E "t2_run.py|f_run.py|t1_run.py|t0_target_set.py|c_run.py|hbfpy run|python main.py" \
        | grep -v -E "grep|run_c.sh" || true)
[ -z "$OTHER" ] || die "dang co tien trinh test khac: $OTHER"
LOAD=$(cut -d' ' -f1 /proc/loadavg 2>/dev/null || sysctl -n vm.loadavg | awk '{print $2}')
awk -v l="$LOAD" -v m="$MAX_LOAD" 'BEGIN{exit !(l<=m)}' || die "load average $LOAD > $MAX_LOAD"
PIN=""
if [ -n "$PIN_CPU" ]; then command -v taskset >/dev/null && PIN="taskset -c $PIN_CPU" || echo "WARN: khong co taskset, khong ghim CPU"; fi
case " $TESTS " in *" C3 "*)
  MEMG=$(awk '/MemAvailable/{printf "%d", $2/1048576}' /proc/meminfo 2>/dev/null || echo 999)
  [ "$MEMG" -ge "$MIN_MEM_GB_C3" ] || die "C3 can >= $MIN_MEM_GB_C3 GB RAM trong (con $MEMG GB)";;
esac

mkdir -p "$O2" "$OH"
exec > >(tee -a "$O2/run_c.log") 2>&1
echo "[$(ts)] ===== run_c START RUN_ID=$RUN_ID TESTS=$TESTS"
echo "V2=$V2 @ $(git -C "$V2" rev-parse --short HEAD)   HF=$HF @ $(git -C "$HF" rev-parse --short HEAD)   load=$LOAD   pin='${PIN}'"
(lscpu 2>/dev/null | grep -E "Model name|^CPU\(s\)|Thread|MHz" || sysctl -n machdep.cpu.brand_string) | sed 's/^/  /'
cp -p "$0" "$O2/run_c.sh.used" 2>/dev/null || true
FAIL=0

# Lam nong page cache cho input cua CA HAI repo (cong bang: khong ben nao doc dia lanh)
t0=$(date +%s); cat "$V2"/myPy/outputs/pickles/*.pkl "$HF"/data/pickles/*.pkl > /dev/null; echo "[$(ts)] warm page cache $(( $(date +%s) - t0 )) s"

sample() {  # sample <test> <nfr> <nto> <seed>: moi repo tu sinh mau tu input cua minh; 2 file phai giong het
  (cd "$D2" && $PY c_run.py sample --run-id "$RUN_ID" --test-id "$1" --window "$WINDOW" --n-stopfr "$2" --n-stopto "$3" --seed "$4") || die "V2 khong sinh duoc mau $1"
  (cd "$DH" && $PY c_run.py sample --run-id "$RUN_ID" --test-id "$1" --window "$WINDOW" --n-stopfr "$2" --n-stopto "$3" --seed "$4") || die "HF khong sinh duoc mau $1"
  cmp -s "$O2/sample_$1.json" "$OH/sample_$1.json" || die "mau $1 cua 2 repo KHAC NHAU (allStops khac?)"
  echo "[$(ts)] sample $1: 2 repo giong het ($(sha256sum "$O2/sample_$1.json" 2>/dev/null | cut -c1-12))"
}
run1() {  # run1 <P2|HF> <test> <rep> [extra args]
  local who=$1 t=$2 r=$3; shift 3
  local dir=$D2; [ "$who" = HF ] && dir=$DH
  echo "[$(ts)] START $t $who r$r"
  (cd "$dir" && $PIN_CMD $PY c_run.py run --run-id "$RUN_ID" --test-id "$t" --rep "$r" "$@") || { echo "RUN FAILED $t $who r$r"; FAIL=1; }
  echo "[$(ts)] END   $t $who r$r"
}
cmpr() {  # cmpr <test> <p2 rep> <hf rep>
  (cd "$D2" && $PY c_compare.py --run-id "$RUN_ID" --test-id "$1" --p2-rep "$2" --hf-rep "$3" --other-root "$HF")
  local rc=$?; echo "[$(ts)] COMPARE $1 P2 r$2 vs HF r$3 EXIT=$rc"; [ $rc -eq 0 ] || FAIL=1
}
interleaved() {  # interleaved <test> <reps>: lan le P2 truoc, lan chan HF truoc (can bang thu tu)
  for r in $(seq 1 "$2"); do
    if [ $((r % 2)) -eq 1 ]; then run1 P2 "$1" "$r"; run1 HF "$1" "$r"; else run1 HF "$1" "$r"; run1 P2 "$1" "$r"; fi
  done
  for r in $(seq 1 "$2"); do cmpr "$1" "$r" "$r"; done
}

for T in $TESTS; do
  case $T in
    C1) PIN_CMD=$PIN; sample C1 "$C1_NFR" 0 "$C1_SEED"; interleaved C1 "$C1_REPS" ;;
    C2) PIN_CMD=$PIN; sample C2 "$C2_NFR" 0 "$C2_SEED"; interleaved C2 "$C2_REPS" ;;
    Cx) PIN_CMD=$PIN; sample Cx "$CX_NFR" "$CX_NTO" "$CX_SEED"; interleaved Cx 1 ;;
    C3) PIN_CMD=""
        sample C3 0 0 "$C3_SEED"
        ( while :; do echo "$(date +%T) $(grep MemAvailable /proc/meminfo 2>/dev/null)"; sleep 5; done ) > "$O2/memlog_C3.txt" 2>&1 &
        MEMPID=$!
        run1 P2 C3 1 --workers "$C3_WORKERS" --sched "$C3_SCHED" --chunk "$C3_CHUNK"
        run1 HF C3 1 --workers "$C3_WORKERS"
        kill $MEMPID 2>/dev/null
        cmpr C3 1 1 ;;
    *) echo "TESTS khong hop le: $T"; FAIL=1 ;;
  esac
done

(cd "$D2" && $PY c_summary.py --run-id "$RUN_ID" --other-root "$HF") || FAIL=1
cp -p "$O2/c_summary.md" "$O2/c_summary.json" "$OH/" 2>/dev/null || true
echo "[$(ts)] ===== run_c XONG"
echo "EXIT=$FAIL"
exit $FAIL
