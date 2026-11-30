#!/usr/bin/env bash
# M-tests (EXP-HB-009) - Buoc 0: kiem input cua CA HAI repo nam trong chinh repo (copy, khong symlink) va trung sha256
# voi nguon golden (chi doc). Neu thieu thi copy tu GOLD; khong ghi de file da co. FILE NAY GIONG HET o 2 repo.
#   hb_runnable_v2 : myPy/outputs/pickles/{GttTransit_v2,dfNdDetails_v2,dfAllTransfers,stopPairsDist,ndIDict_v2}.pkl
#                    (4 file dau giong E-tests; ndIDict_v2 them cho tham chieu metric - khong anh huong E-tests)
#   hb_my_python   : data/pickles/ cung 5 file (input cua buoc 1 v6) + data/stopSeq/ (toa do / thu tu tram cho buoc 1)
# Ca 5 pickle cua 2 repo phai cung sha256 (cung nguon golden).
set -euo pipefail
GOLD=${GOLD:-$HOME/htthanhdata/src/busnet-master-original}
V2=${V2:-$HOME/hb_runnable_v2}
MY=${MY:-$HOME/hb_my_python}
SHA=$(command -v sha256sum >/dev/null && echo "sha256sum" || echo "shasum -a 256")
SRC=$GOLD/myPy/outputs/pickles
FILES="GttTransit_v2.pkl dfNdDetails_v2.pkl dfAllTransfers.pkl stopPairsDist.pkl ndIDict_v2.pkl"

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
check "$V2/myPy/outputs/pickles" "$V2/myPy/tests_m/out" $FILES
check "$MY/data/pickles" "$MY/tests_m/out" $FILES
cmp -s "$V2/myPy/tests_m/out/inputs_sha256.txt" "$MY/tests_m/out/inputs_sha256.txt" \
  && echo "[ok] 5 pickle cua 2 repo cung sha256" || { echo "ERROR: pickle cua 2 repo khac nhau"; exit 1; }

# stopSeq (thu muc JSON nho): copy neu chua co; so danh sach sha256 voi GOLD
[ -d "$GOLD/data/stopSeq" ] || { echo "ERROR: thieu $GOLD/data/stopSeq"; exit 1; }
if [ -L "$MY/data/stopSeq" ]; then echo "ERROR: $MY/data/stopSeq la symlink"; exit 1; fi
if [ -e "$MY/data/stopSeq" ]; then echo "[keep] $MY/data/stopSeq"; else echo "[copy] $GOLD/data/stopSeq -> $MY/data/"; mkdir -p "$MY/data"; cp -rp "$GOLD/data/stopSeq" "$MY/data/"; fi
(cd "$GOLD/data/stopSeq" && find . -type f -print0 | sort -z | xargs -0 $SHA) > "$MY/tests_m/out/stopSeq_sha256_gold.txt"
(cd "$MY/data/stopSeq" && find . -type f -print0 | sort -z | xargs -0 $SHA) > "$MY/tests_m/out/stopSeq_sha256.txt"
diff -q "$MY/tests_m/out/stopSeq_sha256_gold.txt" "$MY/tests_m/out/stopSeq_sha256.txt" >/dev/null \
  && echo "[ok] stopSeq trung GOLD" || { echo "ERROR: stopSeq khac GOLD"; exit 1; }
echo "XONG: input cua 2 repo nam trong chinh repo, trung GOLD."
