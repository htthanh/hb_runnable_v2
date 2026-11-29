#!/usr/bin/env bash
# C-tests (EXP-HB-006) - Buoc 0: kiem input cua CA HAI repo nam trong chinh repo (copy, khong symlink) va trung sha256
# voi nguon golden (chi doc). Neu thieu thi copy tu GOLD; khong ghi de file da co. FILE NAY GIONG HET o 2 repo.
#   hb_runnable_v2 : myPy/outputs/pickles/{GttTransit_v2,dfNdDetails_v2,dfAllTransfers,stopPairsDist}.pkl (artifact buoc 4)
#   hb_fast_python : data/pickles/{dfRoutes,stopPairsDist,G_wNdAttribs}.pkl (artifact buoc 1-2)
# stopPairsDist.pkl cua 2 repo phai cung sha256.
set -euo pipefail
GOLD=${GOLD:-$HOME/htthanhdata/src/busnet-master-original}
V2=${V2:-$HOME/hb_runnable_v2}
HF=${HF:-$HOME/hb_fast_python}
SHA=$(command -v sha256sum >/dev/null && echo "sha256sum" || echo "shasum -a 256")
SRC=$GOLD/myPy/outputs/pickles

check() {  # check <dest dir> <out dir> <files...>
  local D=$1 O=$2; shift 2
  mkdir -p "$D" "$O"
  for f in "$@"; do
    [ -f "$SRC/$f" ] || { echo "ERROR: thieu $SRC/$f"; exit 1; }
    if [ -L "$D/$f" ]; then echo "ERROR: $D/$f la symlink"; exit 1; fi
    if [ -e "$D/$f" ]; then echo "[keep] $D/$f"; else echo "[copy] $SRC/$f -> $D/"; cp -p "$SRC/$f" "$D/"; fi
  done
  (cd "$SRC" && $SHA "$@") > "$O/inputs_sha256_gold.txt"
  (cd "$D" && $SHA "$@") > "$O/inputs_sha256.txt"
  if diff -q "$O/inputs_sha256_gold.txt" "$O/inputs_sha256.txt" >/dev/null; then
    echo "[ok] $D: $# file trung sha256 voi GOLD"
  else
    echo "ERROR: $D: sha256 khac GOLD"; diff "$O/inputs_sha256_gold.txt" "$O/inputs_sha256.txt" || true; exit 1
  fi
}
check "$V2/myPy/outputs/pickles" "$V2/myPy/tests_c/out" GttTransit_v2.pkl dfNdDetails_v2.pkl dfAllTransfers.pkl stopPairsDist.pkl
check "$HF/data/pickles" "$HF/tests_vs_v2/out" dfRoutes.pkl stopPairsDist.pkl G_wNdAttribs.pkl
a=$(grep " stopPairsDist.pkl" "$V2/myPy/tests_c/out/inputs_sha256.txt" | cut -d' ' -f1)
b=$(grep " stopPairsDist.pkl" "$HF/tests_vs_v2/out/inputs_sha256.txt" | cut -d' ' -f1)
[ "$a" = "$b" ] && echo "[ok] stopPairsDist.pkl cua 2 repo cung sha256" || { echo "ERROR: stopPairsDist.pkl cua 2 repo khac nhau"; exit 1; }
echo "XONG: input cua 2 repo nam trong chinh repo, trung GOLD."
