# C-tests (EXP-HB-006): hb_runnable_v2 (P2) so với hb_fast_python (HF), bước 5

Bộ test so sánh trực tiếp hai bản tối ưu của bước 5 đã được kiểm định riêng với golden: P2 qua T2 (EXP-HB-004), HF qua F0–F2 (EXP-HB-005). Mục tiêu:
1. **Tính đúng:** output bước 5 của P2 và HF giống hệt nhau trên cùng mẫu (C1, C2: cả thứ tự record) và trên toàn khung 07–10 (C3: theo khoá).
2. **Thời gian và bộ nhớ:** so P2 với HF trong điều kiện công bằng, tách rõ các thành phần load, prep, kernel.
3. **Cơ chế:** ước lượng thời gian của mỗi stopFr theo số lần tìm kiếm, `s = a + b × n_search`, riêng cho từng bản. Mục đích là kiểm chứng lý giải ở `08_chat/2026-11-29_1400_review-code-v2-vs-hbfpy-ly-giai-toc-do.md`.

Thư mục `myPy/tests_c/` (hb_runnable_v2) và `tests_vs_v2/` (hb_fast_python) chứa cùng các file dùng chung sau, giống hệt nhau và được `run_c.sh` kiểm bằng `cmp`: `c_shared.py`, `c_compare.py`, `c_summary.py`, `run_c.sh`, `c_setup_inputs.sh`, `README.md`. Riêng `c_run.py` khác nhau giữa hai repo vì mỗi repo chỉ chạy code của chính nó; giao diện dòng lệnh của hai bản giống nhau.

## Độc lập dữ liệu input
- **Mỗi repo chỉ đọc input nằm trong chính nó**, dưới dạng bản copy, không dùng symlink:
  - P2 đọc `myPy/outputs/pickles/`: 4 pickle bước 4.
  - HF đọc `data/pickles/`: 3 pickle bước 1–2.
- `c_setup_inputs.sh` kiểm sha256 của input cả hai repo với nguồn golden (chỉ đọc), và kiểm `stopPairsDist.pkl` của hai repo cùng sha256.
- **HF không dùng cache của F-tests.** Mỗi lần chạy, HF tạo cache riêng trong thư mục output, dựng lại từ `dfRoutes.pkl`, rồi xoá cache sau khi chạy xong.
- **Mẫu được sinh độc lập ở mỗi repo.** Mỗi repo tự tính allStops từ input của mình, rồi tự sinh mẫu từ `(sorted(allStops), seed)`. `run_c.sh` dừng nếu hai file mẫu không giống hệt nhau từng byte. Không có file nào được copy giữa hai repo.

## Độc lập với các test khác
| | T0/T1/T2 | F0–F2 | C (EXP-HB-006) |
|---|---|---|---|
| RUN_ID | — / `T2-` | `F-` | **`C-`** (bắt buộc) |
| Seed | 2026, 7 / 11, 13 | 17, 19, 23 | **29, 31, 37, 41**; seed cũ bị chặn trong code |
| Output | `tests/out`, `tests_t2/out` | `tests_vs_runnable/out` | **`tests_c/out/<RUN_ID>`**, **`tests_vs_v2/out/<RUN_ID>`** |
| tmux | `t01`, `t2` | `f` | **`c`** |

Các ràng buộc kèm theo:
- `require_inside()` chặn mọi đường dẫn nằm ngoài repo, và chặn đường dẫn thuộc output của T/F.
- Preflight dừng nếu đang có tiến trình test khác chạy.
- Mỗi lần chạy có `manifest.json`. `c_compare.py` trả exit 3 và không so nếu hai manifest lệch nhau ở run_id, test_id, seed, sha256 mẫu, sha256 allStops, host, python, numpy hoặc pandas, hoặc nếu repo có file đã track bị sửa.

## Công bằng khi so sánh
- **Cùng điều kiện chạy:** cùng máy, cùng môi trường `htt_env`, cùng mẫu, cùng khung 07–10.
- **C1, C2 (1 process):**
  - Hai bản chạy xen kẽ và đổi thứ tự ở mỗi lần lặp: lần lẻ P2 chạy trước, lần chẵn HF chạy trước.
  - Cả hai được ghim vào cùng một CPU bằng `taskset -c $PIN_CPU`.
  - Mỗi lần chạy là một tiến trình mới.
  - Page cache của input cả hai repo được làm nóng trước khi chạy.
- **C3 (toàn khung):**
  - Hai bản dùng cùng số worker và cùng kiểu lịch động.
  - HF dùng `imap_unordered` với `chunksize = 1`.
  - P2 dùng `Pool.imap_unordered` theo nhóm `C3_CHUNK` stopFr; tuỳ chọn `C3_SCHED=static` dùng partition cố định như `calcShortestPathsMultip`.
  - Bộ nhớ khả dụng được ghi mỗi 5 s vào `memlog_C3.txt`.
- **Thành phần thời gian được đo tương ứng giữa hai bản:**

| Thành phần | P2 | HF |
|---|---|---|
| load | đọc 4 pickle | Context 4a–4c (dựng từ 3 pickle, không cache) |
| prep | `addTransferEdgesAllStops` | cạnh chuyển tiếp của khung + adjacency |
| kernel | `calcShortestPathsSubset_v4` trừ thời gian `pickle.dump` output | candidates + engine 5.5 |
| kernel_adj | = kernel | kernel trừ `extra_s` |

  - `extra_s` là thời gian của phần việc HF làm thêm mà P2 để lại cho bước 6 (`path_hash`, đếm betweenness, đếm route usage). Phần này được đo bằng cách chạy lại đúng đoạn code đó trên các path đã tìm.
  - Thời gian từng stopFr được đo bằng hook chỉ ghi mốc thời gian, không thay đổi logic: P2 qua `utils.printMemoryUsage`, HF bằng vòng lặp `process_stopfr` tương đương `run_all(workers=1)`.
- **Bất đối xứng không tránh được:** P2 dùng artifact bước 4 mà golden mất khoảng 38 giờ để tạo ra, còn HF dựng lại tương đương từ artifact bước 1–2. Vì vậy load và prep được báo riêng, không gộp vào kernel.
- **Không gồm bước 6.** Bước 6 của P2 là code golden, mất 37,5 giờ mỗi khung; bước 6 của HF chưa được kiểm định (cần F3).

## Thiết kế test
| Test | Mẫu | Lần chạy | Mục đích |
|---|---|---|---|
| **C1** | 10 stopFr × toàn bộ stopTo, seed 29 | mỗi bên 3 lần, 1 process, xen kẽ | thời gian kernel có lặp lại (mean ± std), tính đúng (cả thứ tự) |
| **C2** | 40 stopFr × toàn bộ stopTo, seed 31 | mỗi bên 2 lần, 1 process, xen kẽ | phân bố theo stopFr; hồi quy thời gian theo số lần tìm kiếm |
| **C3** | toàn khung (4.350 × 4.350), seed 37 | mỗi bên 1 lần, 40 worker | thời gian toàn khung cùng điều kiện; tính đúng toàn khung (17,66 triệu record) |
| Cx | 2 × 50, seed 41 | mỗi bên 1 lần | tự kiểm nhanh (smoke) |

[Suy luận, chưa đo] Ước lượng thời gian:
- C1 khoảng 15 phút.
- C2 khoảng 20 phút.
- C3: P2 khoảng 10–15 phút, HF khoảng 17 phút, so sánh khoảng 10 phút.
- Tổng khoảng 75 phút.

Rủi ro bộ nhớ của C3 phía P2: mỗi worker giữ path của nhóm stopFr của mình, và mỗi lời gọi gộp trả về path cho tới khoảng 160 nghìn đích. Preflight yêu cầu `MemAvailable` ≥ 100 GB.

## Lệnh trên server (chỉ chạy khi Thanh ra lệnh)
```bash
cd ~/hb_runnable_v2 && git pull; cd ~/hb_fast_python && git pull
bash ~/hb_runnable_v2/myPy/tests_c/c_setup_inputs.sh                 # Bước 0: kiểm input 2 repo
tmux new -s c
conda activate htt_env
cd ~/hb_runnable_v2/myPy/tests_c
TESTS="Cx" RUN_ID=C-$(date +%Y%m%d)-smoke bash run_c.sh               # tự kiểm nhanh (vài phút)
RUN_ID=C-$(date +%Y%m%d) bash run_c.sh                                # C1 C2 C3
# Ctrl-b d để rời tmux; job vẫn chạy khi ngắt SSH
```
Kết quả nằm ở `~/hb_runnable_v2/myPy/tests_c/out/<RUN_ID>/`, gồm `run_c.log`, `c_summary.md/json`, `compare_*.json`, `memlog_C3.txt` và `<test>_P2_r<k>/`. Output phía HF nằm ở `~/hb_fast_python/tests_vs_v2/out/<RUN_ID>/`. Exit code của mỗi phép so: `0` khớp, `1` sai khác, `3` manifest không khớp (không so).
