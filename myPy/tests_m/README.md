# M-tests (EXP-HB-010; lần đầu EXP-HB-009): hb_runnable_v2 (P2) so với hb_my_python (MY, pipeline v6-2026), bước 5 và metric

**EXP-HB-010 (từ 2026-11-30).** MY chạy kernel Numba K5 (cùng heap, cùng thứ tự phá hoà với kernel Python K1, chỉ khác ngôn ngữ cài đặt), chọn bằng `MY_KERNEL` (mặc định `numba`; `python` = như EXP-HB-009). Thay đổi so với EXP-HB-009:
- seed mới 97, 101, 103, 107 (kiểm kernel 109); seed 73, 79, 83, 89 của EXP-HB-009 bị chặn trong code;
- ngay sau `prep`, `m_kernel_check.py` (chỉ có ở MY) so kernel Numba với kernel Python trên 300 đồ thị tổng hợp và `KC_NSRC` nguồn của đồ thị thật: `dist[]`, `parent[]`, thứ tự đỉnh được chạm và path phải trùng từng phần tử, nếu không `run_m.sh` dừng trước mọi test;
- manifest của MY ghi `kernel`, `jit_s` (thời gian biên dịch JIT, nằm trong `load_s`) và phiên bản numba; `m_summary.md` ghi kernel của hai bên và kết quả kiểm kernel;
- đồ thị của MY có thể dùng lại từ `M-20261130` (EXP-HB-009) qua `MY_PREP_FROM`, vì bộ sinh cạnh và bộ dựng đồ thị không đổi (vẫn kiểm cửa sổ, sha256 input, git blob và sha256 đồ thị).

Điều kiện công bằng bổ sung: kernel Numba chạy một luồng (không `parallel=True`), như igraph `get_shortest_paths` của P2; thời gian JIT được đo và cộng vào `load_s`. Hai bên đều điều phối bằng Python và chạy kernel đã biên dịch (P2: igraph viết bằng C; MY: Numba/LLVM). Mọi mức tăng tốc so với EXP-HB-009 là đóng góp cài đặt, không phải thuật toán: độ phức tạp mỗi lần tìm kiếm vẫn là O((V + E) log V).

Bộ test so sánh trực tiếp bản P2 của `hb_runnable_v2` (`calcShortestPathsSubset_v4`) với pipeline v6-2026 của `hb_my_python`. Pipeline v6 gồm bốn bước:
1. `htthanh_generate_edges_bytype.py`: xuất cạnh ra CSV;
2. `29_part_b591a_v6-2026_build_graph.py`: dựng đồ thị;
3. `29_part_b591b1_..._v6-2026.py`: tìm đường và đếm metric;
4. `29_part_b591c_v6-2026_postproc.py`: chuẩn hoá metric.

Cách chạy pipeline được ghi trong `hb_my_python/docs/PIPELINE_v6.md`.
- P2 đã được kiểm định khớp golden qua T2 (EXP-HB-004), và khớp hb_fast_python kernel `heap` qua C3 (EXP-HB-006).

Mục tiêu:
1. **Tính đúng.** MY dùng kernel mô phỏng heap của igraph, nên mọi trường của record, kể cả path, đều phải trùng P2. Ngoài ra, metric do code v6 tính (ProxDens, avgDist, betweenness) phải trùng metric do chính các hàm của `hb_runnable` tính trên record của P2.
2. **Thời gian và bộ nhớ.** So P2 với MY trong điều kiện công bằng, đo cùng cách với C-tests/E-tests (EXP-HB-006/008).

Thư mục `myPy/tests_m/` (hb_runnable_v2) và `tests_m/` (hb_my_python) chứa các file dùng chung sau, giống hệt nhau và được `run_m.sh` kiểm bằng `cmp`:
- `m_shared.py`, `m_compare.py`, `m_summary.py`, `run_m.sh`, `m_setup_inputs.sh`, `README.md`.

Riêng `m_run.py` khác nhau giữa hai repo, vì mỗi repo chỉ chạy code của chính nó. Phía MY có thêm lệnh `prep`.

## Hợp đồng tính đúng (mọi mục đều bắt buộc; exit 1 nếu sai)
| Mã | Đại lượng | Test |
|---|---|---|
| R1 | Cùng tập khoá (stopFr, stopTo), không trùng khoá; timeFr, timeTo, flag, nodeFr, nodeTo, len(path), pathHash trùng theo từng khoá | M1, M2, M3, Mx |
| R1 | List record giống hệt, kể cả thứ tự và path; số transfer của path trùng; đếm betweenness và route usage tính từ path trùng | M1, M2, Mx |
| R2 | So với kết quả của các hàm `hb_runnable` trên record của P2 (xem chi tiết bên dưới) | M1, M2, Mx (cặp rep 1) |
| R3 | Số đếm ProxDens và tổng `stopPairsDist` suy từ record P2 so với `stop_attribs` của MY: `n_frV_*`, `n_toV_*` bằng nhau; `avgDist_*` sai số tương đối ≤ 1e-9 | M3 |

**Chi tiết R2.** Các hàm `consolidateOutputFiles`, `calcProxDensity`, `calcBetwCentral` được đọc nguyên văn từ `myPy/ttgPostprocMultip.py`. Yêu cầu:
- `frV_*`, `toV_*` (6 danh mục) và số trạm mỗi danh mục bằng nhau tuyệt đối;
- số path qua stop bằng nhau, và `normBetwCentral` bằng nhau;
- `avgDist_*` sai số tương đối ≤ 1e-9;
- N bằng nhau.

**Tham chiếu metric (R2).** `m_run.py` phía P2, ở rep 1 và sau kernel (không tính vào thời gian):
- Đọc **nguyên văn** từ mã nguồn `myPy/ttgPostprocMultip.py` (bằng `ast`, không import module để tránh phụ thuộc folium/seaborn) các hàm `getPathStops`, `consolidateOutputFiles`, `isStopInPath`, `calcProxDensity`, `calcBetwCentral`, rồi chạy chúng trên record của P2.
- `allStops` = các trạm của `stopPairsDist.pkl` (= `G.nodes`, N = 4350).
- `calcBetwCentral` được gọi với `normalisedFactor = 1`, nên giá trị trả về chính là số path qua trạm.
- `avgDist` = trung bình `stopPairsDist × 1e-3` trên các danh sách `stopsFrV`/`stopsToV` do `calcProxDensity` trả về; đây là định nghĩa của `calcDistanceDistrib`.
  - Không gọi trực tiếp `calcDistanceDistrib`, vì hàm này nối DataFrame trong vòng lặp với chi phí gần bậc hai (suy luận).
  - Sai số cho phép 1e-9 chỉ để bù khác biệt thứ tự cộng giữa pandas groupby mean và sum/count; không bù sai khác về định nghĩa.

**Betweenness ở M3** không được so trực tiếp, vì phải duyệt 17,66 triệu path. Kết luận cho M3 được suy ra bắc cầu từ R1 (pathHash trùng toàn khung) và R2 (cùng code đếm của v6 đã được so với hàm của `hb_runnable` ở M1/M2). `m_compare` ghi rõ đây là suy luận.

## Chống nhầm và chống dùng lại sai kết quả cũ
- **Độ mới của output:** RUN_ID bắt buộc bắt đầu bằng `M-`; thư mục `out/<RUN_ID>` đã tồn tại thì preflight dừng; một thư mục run đã có `manifest.json` hoặc không rỗng thì không ghi đè.
- **Băm output:** mỗi lần chạy băm sha256 mọi file output (record, `path_metrics`, `counts`, `metrics_ref`, `stop_attribs`, các CSV của v6) và ghi vào `manifest.json`. `m_compare.py` băm lại trước khi so; nếu có file thiếu hoặc đã đổi thì trả exit 3 và **không so**.
- **Manifest hai bên phải khớp:** run_id, test_id, seed, cửa sổ, sha256 của mẫu, allStops, số stop, môi trường (host, platform, python, numpy, pandas, cpu_count), sha256 của 5 input chung (bản copy của P2 so với golden mà MY đọc). Không repo nào được có file đã track bị sửa.
- **Đồ thị MY được dựng lại từ đầu** trong mỗi RUN_ID (`m_run.py prep`). Chỉ được dùng lại đồ thị của một RUN_ID `M-` khác (`MY_PREP_FROM`) khi trùng tất cả các điều kiện sau:
  - cửa sổ;
  - sha256 của 5 input;
  - git blob của bộ sinh cạnh và bộ dựng đồ thị;
  - sha256 của hai file đồ thị.

  File đồ thị được copy, không symlink, và `prep_reused_from` được ghi trong manifest. Mỗi lần `run`, sha256 của đồ thị và git blob của hai script được kiểm lại.
- **Mẫu được sinh độc lập ở mỗi repo:** P2 lấy từ `dfNdDetails`, MY lấy từ `win_stops` của đồ thị v6. `run_m.sh` dừng nếu hai file mẫu khác nhau dù chỉ một byte. Điều này cũng kiểm rằng tập trạm của khung trong đồ thị v6 trùng `allStops` của HB.
- **Tóm tắt chỉ đọc đúng RUN_ID:** `m_summary.py` chỉ đọc manifest và compare của chính RUN_ID và kiểm `run_id`/`experiment` của từng manifest. Không có số liệu nào được lấy từ T/F/C/D/E.

## Độc lập dữ liệu và độc lập với các test khác
- **Input:**
  - **P2** đọc bản copy trong chính repo, theo quy tắc cô lập của `hb_runnable_v2`: `myPy/outputs/pickles/` gồm 4 pickle của E-tests cộng `ndIDict_v2.pkl`. File thứ năm chỉ được thêm vào, các file cũ không đổi, nên E-tests không bị ảnh hưởng.
  - **MY** đọc **trực tiếp** từ golden, không copy (quyết định của Thanh ngày 2026-11-30): `<GOLD>/myPy/outputs/pickles/` (5 pickle) và `<GOLD>/data/stopSeq/`, với `GOLD` mặc định là `~/htthanhdata/src/busnet-master-original`. Golden chỉ được đọc:
    - bước 1 và bước 2 chỉ ghi vào `tests_m/out/<RUN_ID>/prep/`;
    - `m_run.py prep` dừng nếu golden nằm trong repo hoặc chứa thư mục output;
    - sha256 của 5 pickle và của `stopSeq` được tính trước và sau `prep`; nếu khác nhau thì dừng với lỗi.
  - `m_setup_inputs.sh` copy file còn thiếu vào phía P2 và kiểm 5 pickle của P2 trùng sha256 với golden. `m_compare.py` kiểm lại 5 sha256 này giữa hai manifest.

| | T | F | C | D | E | **M** |
|---|---|---|---|---|---|---|
| RUN_ID | `T2-` | `F-` | `C-` | `D-` | `E-` | **`M-`** (bắt buộc) |
| Seed | 2026, 7, 11, 13 | 17, 19, 23 | 29, 31, 37, 41 | 43, 47, 53 | 59, 61, 67, 71 | EXP-HB-009: 73, 79, 83, 89; **EXP-HB-010: 97, 101, 103, 107, kiểm kernel 109**; seed cũ bị chặn trong code |
| Output | `tests*/out` | `tests_vs_runnable/out` | `tests_c/out`, `tests_vs_v2/out` | `tests_dial/out` | `tests_e/out` | **`myPy/tests_m/out/<RUN_ID>`**, **`hb_my_python/tests_m/out/<RUN_ID>`** |
| tmux | `t01`, `t2` | `f` | `c` | `d` | `e` | **`m`** |

Các ràng buộc kèm theo:
- `require_inside()` chặn đường dẫn nằm ngoài repo và đường dẫn thuộc output của T/F/C/D/E.
- Preflight dừng nếu đang có tiến trình test khác chạy (kể cả `e_run.py` và các script của v6).
- Không file nào của các bộ test cũ bị sửa.

## Công bằng khi so sánh
Các điều kiện giống C-tests và E-tests:
- **M1, M2:**
  - 1 process, ghim CPU (`taskset -c $PIN_CPU`).
  - Hai bản chạy xen kẽ, đổi thứ tự ở mỗi lần lặp; mỗi lần chạy là một tiến trình mới.
  - Page cache của input (pickle của P2, đồ thị của MY) được làm nóng trước khi chạy.
- **M3:** hai bản dùng cùng số worker và cùng lịch (`dynamic`, nhóm 10 stopFr). Bộ nhớ khả dụng được ghi mỗi 5 s.

**Các thành phần thời gian.**

| Thành phần | P2 | MY |
|---|---|---|
| `load_s` | đọc 4 pickle | `v6.load_graph`, gồm biên dịch JIT nếu kernel Numba (`jit_s`, báo riêng) |
| `prep_s` | `addTransferEdgesAllStops`, mỗi lần chạy | bước 1 + bước 2, một lần cho mỗi RUN_ID, báo cáo riêng (có thể lên tới hàng giờ, chưa đo) |
| `kernel_s` ở M1/M2/Mx | `calcShortestPathsSubset_v4`, trừ thời gian ghi output | tổng thời gian tìm đường theo từng stopFr của v6 (chọn ứng viên, đi bộ, tìm kiếm, chọn nodeTo, dựng path) |
| `kernel_s` ở M3 | wall của Pool | wall của Pool, **gồm cả** phần cộng metric và ghi file của v6; tổng thời gian tìm đường thuần được báo riêng (`search_s_sum`) |
| `metric_s`, `postproc_s` | — | báo riêng; P2 không có phần tương ứng trong bước 5 |

**Bất đối xứng không tránh được:**
- P2 dùng artifact bước 4 có sẵn, còn MY chuyển đổi chúng sang CSV rồi sang đồ thị mảng. Vì vậy `prep` được báo riêng và không gộp vào tỉ số kernel.
- Phép so chỉ bao gồm bước 6 của HB ở mức metric (ProxDens, avgDist, betweenness), không gồm route usage hay biểu đồ.

## Thiết kế test
| Test | Mẫu | Lần chạy | Mục đích |
|---|---|---|---|
| **M1** | 10 stopFr × toàn bộ stopTo, seed 97 (EXP-HB-009: 73) | mỗi bên 3 lần, 1 process, xen kẽ | thời gian kernel (mean ± std); R1; R2 ở cặp rep 1 |
| **M2** | 40 stopFr × toàn bộ stopTo, seed 101 (EXP-HB-009: 79) | mỗi bên 2 lần, 1 process, xen kẽ | phân bố theo stopFr; hồi quy s = a + b·n_search; R1; R2 ở cặp rep 1 |
| **M3** | toàn khung (4.350 × 4.350), seed 103 (EXP-HB-009: 83) | mỗi bên 1 lần, 40 worker | thời gian toàn khung; R1 theo khoá (khoảng 17,66 triệu record); R3 |
| Mx | 2 × 50, seed 107 (EXP-HB-009: 89) | mỗi bên 1 lần | tự kiểm nhanh (smoke); R1 và R2 |

Số đo của EXP-HB-009 (RUN_ID `M-20261130`, kernel Python): prep của MY 10.142 s (bước sinh `type34` 9.820 s); kernel MY/P2 1,13× (M1), 0,91× (M2), 1,40× (M3). Các ước lượng viết trước lần chạy đó (giữ để đối chiếu):
- `prep` của MY tốn nhiều thời gian nhất. Bước 1 duyệt 75.151.032 dòng `dfAllTransfers` (số đo trong `generate_edges_timing.json` của RUN_ID `M-20261130-smoke`) bằng `iterrows` và giữ khoảng 9 GB CSV trong bộ nhớ.
- Kernel của MY viết bằng Python thuần. Theo C-tests, kernel `heap` của hb_fast_python chậm hơn P2 khoảng 2,2–2,4 lần cho mỗi lần tìm kiếm, nên M3 phía MY có thể vượt 30 phút.
- Preflight của M3 yêu cầu `MemAvailable` ≥ 100 GB.

## Lệnh trên server (chỉ chạy khi Thanh ra lệnh)
```bash
cd ~/hb_runnable_v2 && git pull
cd ~ && [ -d hb_my_python ] || git clone https://github.com/htthanh/hb_my_python.git; cd ~/hb_my_python && git pull
bash ~/hb_runnable_v2/myPy/tests_m/m_setup_inputs.sh                 # Bước 0: kiểm input (copy phần còn thiếu cho P2; MY đọc thẳng golden)
tmux new -s m
conda activate htt_env          # cần numpy, pandas, igraph, pyproj (bước 1 của MY), numba (kernel K5 của MY)
cd ~/hb_runnable_v2/myPy/tests_m
TESTS="Mx" RUN_ID=M-$(date +%Y%m%d)-smoke bash run_m.sh               # tự kiểm nhanh (gồm prep của MY)
MY_PREP_FROM=M-$(date +%Y%m%d)-smoke RUN_ID=M-$(date +%Y%m%d) bash run_m.sh   # M1 M2 M3, dùng lại đồ thị đã kiểm
```

EXP-HB-010 (kernel Numba), dùng lại đồ thị của `M-20261130`, không cần chạy lại bước 1 (khoảng 2,8 giờ):
```bash
TESTS="Mx" MY_PREP_FROM=M-20261130 RUN_ID=M-$(date +%Y%m%d)-nb-smoke bash run_m.sh   # gồm kiểm kernel
MY_PREP_FROM=M-20261130 RUN_ID=M-$(date +%Y%m%d)-nb bash run_m.sh                     # M1 M2 M3
```

Kết quả: `myPy/tests_m/out/<RUN_ID>/m_summary.md` (bản sao ở `hb_my_python/tests_m/out/<RUN_ID>/`), `compare_*.json`, `run_m.log`. Mã thoát của `run_m.sh`: 0 nếu mọi phép so đạt, 1 nếu có sai khác hoặc một lần chạy thất bại, 2 nếu preflight dừng.
