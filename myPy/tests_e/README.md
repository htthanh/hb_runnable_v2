# E-tests (EXP-HB-008): hb_runnable_v2 (P2) so với hb_fast_python mới (HF, kernel `dial`), bước 5

Bộ test so sánh trực tiếp bản P2 của hb_runnable_v2 với hb_fast_python mới, tức kernel `--sp-algo dial` (0-1 BFS phân tầng; xem `hb_fast_python/docs/DIAL.md`).
- P2 đã được kiểm định khớp golden qua T2 (EXP-HB-004) và khớp HF kernel `heap` qua C3 (EXP-HB-006).

Mục tiêu:
1. **Tính đúng theo hợp đồng của kernel `dial`.** Các trường không phụ thuộc cách chọn path khi hoà phải trùng 100%. Phần path chỉ được báo cáo, vì `dial` không bảo đảm chọn cùng path với igraph khi có nhiều path cùng số transfer.
2. **Thời gian và bộ nhớ.** So P2 với HF mới trong điều kiện công bằng, cùng cách đo với C-tests để so được với EXP-HB-006 (HF kernel `heap`).

Khung test giống C-tests. Thư mục `myPy/tests_e/` (hb_runnable_v2) và `tests_e/` (hb_fast_python) chứa các file dùng chung sau, giống hệt nhau và được `run_e.sh` kiểm bằng `cmp`:
- `e_shared.py`, `e_compare.py`, `e_summary.py`, `run_e.sh`, `e_setup_inputs.sh`, `README.md`.

Riêng `e_run.py` khác nhau giữa hai repo, vì mỗi repo chỉ chạy code của chính nó. Phía HF có thêm `--sp-algo` (mặc định `dial`) và `--dial-order` (mặc định `lifo`).

## Hợp đồng tính đúng
| Mức | Đại lượng | Test |
|---|---|---|
| **Bắt buộc** (exit 1 nếu sai) | cùng tập khoá (stopFr, stopTo), không trùng khoá; timeFr, timeTo, flag, nodeFr, nodeTo trùng theo từng khoá | E1, E2, E3, Ex |
| **Bắt buộc** | thứ tự record trùng; số transfer của mỗi path trùng | E1, E2, Ex |
| Báo cáo | tỉ lệ path trùng (E1/E2/Ex so trực tiếp list node; E3 so `pathHash`); phân bố chênh lệch độ dài path | E1, E2, E3, Ex |
| Báo cáo | độ lệch đếm betweenness và route usage trên mẫu: L1 tương đối, lệch lớn nhất, Spearman ρ, giao top-k | E1, E2, Ex |

**Cách tính số liệu phụ.** Số transfer, đếm betweenness và đếm route usage được tính **sau kernel** và không tính vào thời gian. Cả hai repo dùng cùng hàm `e_shared.path_metrics` trên `dfNdDetails` của chính repo; hai bản `dfNdDetails` giống hệt nhau (F0). Các định nghĩa:
- **Số transfer:** số lần đổi dirRoute giữa hai node liên tiếp. Cạnh transit giữ nguyên dirRoute; cạnh wait/walk luôn đổi dirRoute.
- **Betweenness:** số path có stop nằm trong `pathStops[1:-1]`, mỗi path đếm một lần.
- **Route usage:** số path có dirRoute trong tập dirRoute của path.

**Lưu ý về E3.** Ở E3 không tính số liệu phụ cho P2, vì phải xử lý 17,66 triệu path. Độ lệch betweenness và route usage toàn khung được đo ở D2 (`tests_dial/`, HF `dial` so với HF `heap`). Lập luận bắc cầu: HF `heap` trùng P2 toàn khung theo C3, nên độ lệch đo ở D2 cũng là độ lệch so với P2.

## Độc lập dữ liệu và độc lập với các test khác
- **Input:** mỗi repo chỉ đọc input trong chính nó, dưới dạng bản copy, không dùng symlink.
  - P2 đọc 4 pickle bước 4 trong `myPy/outputs/pickles/`.
  - HF đọc 3 pickle bước 1–2 trong `data/pickles/`.
  - `e_setup_inputs.sh` kiểm sha256 của input với nguồn golden (chỉ đọc).
- **Cache:** HF dựng cache riêng trong thư mục output của từng lần chạy và xoá sau khi chạy xong.
- **Mẫu:** mỗi repo tự sinh mẫu từ `(sorted(allStops), seed)`. `run_e.sh` dừng nếu hai file mẫu khác nhau dù chỉ một byte.

| | T | F | C | D | **E** |
|---|---|---|---|---|---|
| RUN_ID | `T2-` | `F-` | `C-` | `D-` | **`E-`** (bắt buộc) |
| Seed | 2026, 7, 11, 13 | 17, 19, 23 | 29, 31, 37, 41 | 43, 47, 53 | **59, 61, 67, 71**; seed cũ bị chặn trong code |
| Output | `tests*/out` | `tests_vs_runnable/out` | `tests_c/out`, `tests_vs_v2/out` | `tests_dial/out` | **`myPy/tests_e/out/<RUN_ID>`**, **`tests_e/out/<RUN_ID>`** |
| tmux | `t01`, `t2` | `f` | `c` | `d` | **`e`** |

Các ràng buộc kèm theo:
- `require_inside()` chặn đường dẫn nằm ngoài repo và đường dẫn thuộc output của T/F/C/D.
- Preflight dừng nếu đang có tiến trình test khác chạy, hoặc nếu HF chưa có `hbfpy/dial.py`.
- `e_compare.py` trả exit 3 và không so nếu hai manifest lệch nhau ở run_id, test_id, seed, sha256 mẫu, allStops, host, python, numpy hoặc pandas, nếu repo có file đã track bị sửa, hoặc nếu manifest HF thiếu `sp_algo`.

## Công bằng khi so sánh
Các điều kiện giống C-tests:
- **E1, E2:**
  - 1 process, ghim CPU (`taskset -c $PIN_CPU`).
  - Hai bản chạy xen kẽ, đổi thứ tự ở mỗi lần lặp; mỗi lần chạy là một tiến trình mới.
  - Page cache của input được làm nóng trước khi chạy.
- **E3:** hai bản dùng cùng số worker và cùng kiểu lịch động. Bộ nhớ khả dụng được ghi mỗi 5 s.
- **Thành phần thời gian:**
  - load, prep và kernel như C-tests.
  - Phía HF có thêm `kernel_adj = kernel − extra_s`. `extra_s` là thời gian của `path_hash` và đếm betweenness, route usage, tức phần việc P2 để lại cho bước 6.
- **Bất đối xứng không tránh được:**
  - P2 dùng artifact bước 4 mà golden mất khoảng 38 giờ để tạo ra; HF dựng lại tương đương từ artifact bước 1–2. Vì vậy load và prep được báo riêng.
  - Không gồm bước 6.

## Thiết kế test
| Test | Mẫu | Lần chạy | Mục đích |
|---|---|---|---|
| **E1** | 10 stopFr × toàn bộ stopTo, seed 59 | mỗi bên 3 lần, 1 process, xen kẽ | thời gian kernel (mean ± std); tính đúng, gồm thứ tự và số transfer; tỉ lệ path trùng |
| **E2** | 40 stopFr × toàn bộ stopTo, seed 61 | mỗi bên 2 lần, 1 process, xen kẽ | phân bố theo stopFr; hồi quy s = a + b·n_search (so b(HF dial) với b(P2) = 0,86–0,93 s và b(HF heap) = 2,16–2,43 s của C2); độ lệch betweenness và route usage trên mẫu |
| **E3** | toàn khung (4.350 × 4.350), seed 67 | mỗi bên 1 lần, 40 worker | thời gian toàn khung; tính đúng theo khoá (17,66 triệu record); tỉ lệ `pathHash` trùng |
| Ex | 2 × 50, seed 71 | mỗi bên 1 lần | tự kiểm nhanh (smoke) |

[Suy luận, chưa đo] Ước lượng thời gian tương tự C-tests: E1 khoảng 15 phút, E2 khoảng 20 phút, E3 khoảng 30 phút cộng thời gian so sánh. Thời gian phía HF phụ thuộc mức tăng tốc của kernel `dial`, hiện chưa được đo. Preflight của E3 yêu cầu `MemAvailable` ≥ 100 GB.

## Lệnh trên server (chỉ chạy khi Thanh ra lệnh)
```bash
cd ~/hb_runnable_v2 && git pull
cd ~/hb_fast_python && git fetch && git checkout dial && git pull
bash ~/hb_runnable_v2/myPy/tests_e/e_setup_inputs.sh                 # Bước 0: kiểm input 2 repo
tmux new -s e
conda activate htt_env
cd ~/hb_runnable_v2/myPy/tests_e
TESTS="Ex" RUN_ID=E-$(date +%Y%m%d)-smoke bash run_e.sh               # tự kiểm nhanh (vài phút)
RUN_ID=E-$(date +%Y%m%d) bash run_e.sh                                # E1 E2 E3
# tuỳ chọn: HF_DIAL_ORDER=fifo RUN_ID=E-$(date +%Y%m%d)-fifo TESTS="E1" bash run_e.sh
```

Kết quả: `myPy/tests_e/out/<RUN_ID>/e_summary.md` (bản sao ở `tests_e/out/<RUN_ID>/`), `compare_*.json`, `run_e.log`.
