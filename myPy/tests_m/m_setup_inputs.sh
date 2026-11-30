#!/usr/bin/env bash
# M-tests (EXP-HB-009) - Buoc 0: kiem input. FILE NAY GIONG HET o 2 repo.
#   hb_runnable_v2 : myPy/outputs/pickles/{GttTransit_v2,dfNdDetails_v2,dfAllTransfers,stopPairsDist,ndIDict_v2}.pkl
#                    COPY trong repo (quy tac co lap cua hb_runnable_v2, 2026-11-27): 4 file dau da co tu E-tests;
#                    file nao thieu (vd ndIDict_v2, chi dung cho tham chieu metric) thi copy tu GOLD; khong ghi de file da co.
#   hb_my_python   : KHONG copy; m_run.py prep doc TRUC TIEP tu GOLD (chi doc) - Thanh quyet dinh 2026-12-01.
#                    Script nay chi kiem GOLD co du 5 pickle + data/stopSeq va ghi sha256 cua GOLD.
# Ca 5 pickle cua hb_runnable_v2 phai trung sha256 voi GOLD (=> cung du lieu voi phia MY).
set -euo pipefail
GOLD=${GOLD:-$HOME/htthanhdata/src/busnet-master-original}
V2=${V2:-$HOME/hb_runnable_v2}
MY=${MY:-$HOME/hb_my_python}
SHA=$(command -v sha256sum >/dev/null && echo "sha256sum" || echo "shasum -a 256")
SRC=$GOLD/myPy/outputs/pickles
FILES="GttTransit_v2.pkl dfNdDetails_v2.pkl dfAllTransfers.pkl stopPairsDist.pkl ndIDict_v2.pkl"
D=$V2/myPy/outputs/pickles
O=$V2/myPy/tests_m/out
mkdir -p "$D" "$O" "$MY/tests_m/out"

for f in $FILES; do [ -f "$SRC/$f" ] || { echo "ERROR: thieu $SRC/$f"; exit 1; }; done
[ -d "$GOLD/data/stopSeq" ] || { echo "ERROR: thieu $GOLD/data/stopSeq"; exit 1; }
for f in $FILES; do
  if [ -L "$D/$f" ]; then echo "ERROR: $D/$f la symlink"; exit 1; fi
  if [ -e "$D/$f" ]; then echo "[keep] $D/$f"; else echo "[copy] $SRC/$f -> $D/"; cp -p "$SRC/$f" "$D/"; fi
done
(cd "$SRC" && $SHA $FILES) > "$O/inputs_sha256_gold.txt"
(cd "$D" && $SHA $FILES) > "$O/inputs_sha256.txt"
if diff -q "$O/inputs_sha256_gold.txt" "$O/inputs_sha256.txt" >/dev/null; then
  echo "[ok] $D: 5 file trung sha256 voi GOLD"
else
  echo "ERROR: $D: sha256 khac GOLD"; diff "$O/inputs_sha256_gold.txt" "$O/inputs_sha256.txt" || true; exit 1
fi
cp -p "$O/inputs_sha256_gold.txt" "$MY/tests_m/out/inputs_sha256_gold.txt"
echo "[ok] hb_my_python doc truc tiep $SRC va $GOLD/data/stopSeq (chi doc, khong copy)"
echo "XONG."
