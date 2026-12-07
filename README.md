# SAT Encodings for Cyclic Bandwidth Minimization Problem (CBMP)

Dự án nghiên cứu và so sánh các phương pháp giải chính xác cho bài toán **Cyclic Bandwidth Minimization Problem (CBMP)**: tìm hoán vị $p: V \to \{0, \dots, n-1\}$ của đồ thị vô hướng đơn $G = (V, E)$ nhằm cực tiểu hóa

$$\max_{\{u, v\} \in E} d_n(p(u), p(v)), \quad d_n(i, j) = \min(|i - j|, n - |i - j|)$$

(quy ước giá trị bằng $0$ khi $E = \emptyset$).

- **Repository:** <https://github.com/NguyenHung2604/BTL-2/>
- **Báo cáo hoàn chỉnh:** [`report/main.pdf`](report/main.pdf)

## Thành viên và phân công

| Thành viên | MSSV | Đóng góp | Phụ trách chính |
| :--- | :---: | :---: | :--- |
| **Nguyễn Minh Hùng** ★ | 24021496 | 40% | Trưởng nhóm; mã hóa Pairwise SAT và quy trình tìm kiếm SAT dùng chung; baseline OR-Tools CP-SAT (identity warm-start & upper bound); tổng hợp và chạy bộ benchmark 60 ma trận Harwell–Boeing; pipeline tự động sinh bảng/biểu đồ và kiểm toán dữ liệu; phân tích độ phức tạp & khả năng mở rộng; tích hợp báo cáo. |
| **Nguyễn Minh Đức** | 24021416 | 30% | Phát triển và tối ưu mã hóa Order SAT (từ giải mã ngưỡng & incremental SAT ablation đến công thức $O(n^2 + mn)$ với ràng buộc khoảng ngưỡng cạnh và Channeled Sequential Counter AMO); chứng minh tính đúng đắn; baseline IBM CP Optimizer; phân tích hành vi SAT/UNSAT theo ngưỡng. |
| **Ninh Ngọc Hưng** | 24021504 | 30% | Mô hình MIP dùng chung (IBM CPLEX MIP & Gurobi MIP); chuẩn hóa đồ thị Harwell–Boeing, bộ kiểm định nghiệm độc lập (`validator.py`) và kiểm tra vét cạn đồ thị nhỏ; hạ tầng benchmark runner (process-tree timeout, trivial-bound closure, license probes) và phân tích kích thước mô hình baseline. |

## Các phương pháp cài đặt

1. **Pairwise SAT (`sat_pairwise`)**: $n^2$ biến, $n + 2n\binom{n}{2} + mn(n - \min(n, 2K+1)) = O(n^3 + mn^2)$ mệnh đề, giải bằng Glucose3.
2. **Order SAT (`sat_order`)**: $3n^2 - 5n$ biến và $5n^2 - 9n + 2m(n - K - 1) = O(n^2 + mn)$ mệnh đề nhờ kết hợp ràng buộc khoảng ngưỡng cho cạnh ($O(mn)$) và Channeled Sequential Counter AMO của Sinz ($O(n^2)$), giải bằng Glucose3.
3. **OR-Tools CP-SAT (`cp_sat`)**: mô hình CP với `AllDifferent`, chặn trên $B_{\text{id}}$ và solution hint là hoán vị đơn vị.
4. **IBM CP Optimizer (`cplex_cp`)**: mô hình CP với `AllDifferent`, chặn trên $B_{\text{id}}$ và fallback là hoán vị đơn vị.
5. **IBM CPLEX MIP (`cplex_mip`)** và **Gurobi MIP (`gurobi_mip`)**: mô hình MIP dùng chung ($n^2 + 1$ biến, $2n + |E|n^2$ ràng buộc).

Mọi nghiệm trả về đều được kiểm định độc lập qua [`src/cbmp/validator.py`](src/cbmp/validator.py). `TIMEOUT`/`UNKNOWN` không bao giờ được coi là `UNSAT`, và chỉ ghi nhận `OPTIMAL` khi có chứng minh `UNSAT` tại $B - 1$ hoặc $B$ bằng cận dưới.

## Cấu trúc thư mục

```text
├── configs/                 # Cấu hình benchmark (30s Harwell-Boeing 60, 300s SAT, smoke)
├── data/
│   ├── harwell_boeing_60_manifest.csv   # Manifest 60 ma trận (58 đồ thị phân biệt, 9 <= n <= 5,005)
│   ├── benchmarks/                      # Đồ thị đã chuẩn hóa (JSON) và dữ liệu gốc
│   └── toy/                             # Đồ thị nhỏ kiểm chứng (path5, cycle6, scrambled_path8)
├── report/
│   ├── main.tex / main.pdf              # Bản thảo LaTeX và PDF báo cáo (12 trang)
│   ├── sections/                        # Các mục báo cáo và bảng LaTeX sinh tự động
│   └── figures/                         # Biểu đồ PDF
├── results/
│   └── raw/                             # Log JSONL gốc của toàn bộ thí nghiệm (v3 30s, 300s, 60s)
├── scripts/                 # Script chạy đơn lẻ, benchmark, kiểm toán dữ liệu và sinh báo cáo
├── src/
│   ├── cbmp/                # Encodings, solvers, models, graph normalization, validator
│   └── core/                # Shared SAT search & CP-SAT
└── tests/                   # Kiểm thử đơn vị và kiểm chứng vét cạn trên đồ thị nhỏ (n <= 7)
```

## Cài đặt và kiểm thử

Yêu cầu Python 3.10+ (thực nghiệm chạy trên Python 3.12.3). Từ thư mục gốc của repo (PowerShell):

```powershell
python -m venv .venv
.\.venv\Scripts\python -m pip install -e ".[dev,engines,plots]"
.\.venv\Scripts\python -m pytest -q
```

Kiểm tra các solver baseline đã sẵn sàng:

```powershell
foreach ($engine in 'cp_sat','cplex_cp','cplex_mip','gurobi_mip') {
    .\.venv\Scripts\python scripts/check_engines.py $engine
}
```

> Lưu ý: IBM CP Optimizer và CPLEX MIP yêu cầu bản cài đặt đầy đủ IBM ILOG CPLEX Optimization Studio (có `cpoptimizer` trên `PATH`); Gurobi MIP yêu cầu academic/full license.

## Chạy thử và tái lập thực nghiệm

### 1. Giải một đồ thị đơn lẻ

```powershell
.\.venv\Scripts\python scripts/solve.py data/toy/cycle6.json --method sat_order --k 1 --time-limit-seconds 10
.\.venv\Scripts\python scripts/solve.py data/toy/scrambled_path8.json --method sat_order --time-limit-seconds 10
.\.venv\Scripts\python scripts/solve.py data/toy/scrambled_path8.json --method cp_sat --time-limit-seconds 10
```

### 2. Chạy benchmark 60 ma trận Harwell–Boeing (30 giây / lượt)

```powershell
.\.venv\Scripts\python scripts/benchmark.py --config configs/harwell_boeing_60_six_methods_30s_v2.json
.\.venv\Scripts\python scripts/benchmark.py --config configs/harwell_boeing_60_sat_order_sinz_30s.json
```

### 3. Chạy so sánh SAT 300 giây trên `BCSSTK01` và `BCSPWR02`

```powershell
.\.venv\Scripts\python scripts/benchmark.py --config configs/order_sinz_300s_rerun.json
```

### 4. Tái sinh bảng, biểu đồ và kiểm toán báo cáo

Toàn bộ bảng và hình trong [`report/main.pdf`](report/main.pdf) được sinh trực tiếp từ các log lưu trữ trong `results/raw/` (chính là `results/raw/harwell_boeing_60_six_methods_30s_v3.jsonl` và các log 300s/60s liệt kê tại Appendix B):

```powershell
.\.venv\Scripts\python scripts/generate_hb60_report.py
.\.venv\Scripts\python scripts/audit_hb60_v3.py
```

## Tóm tắt kết quả chính

- **Giảm kích thước công thức SAT (BCSSTK01, $n=48, m=176$, 300 s):** Order SAT (Sinz AMO, $O(n^2+mn)$) giảm **92.3%** số mệnh đề tại $K=12$ so với Pairwise SAT (`23,408` vs `302,640`), giảm tổng thời gian build từ `3.390 s` xuống `0.328 s` (nhanh hơn 10.3×), và đạt nghiệm băng thông tối ưu `12`.
- **Benchmark đồng nhất 30 giây trên 58 đồ thị Harwell–Boeing phân biệt ($9 \le n \le 5{,}005$, `v3`):**
  - **Order SAT (Sinz AMO):** vượt qua ngưỡng giới hạn $10^6$ mệnh đề trên **21** đồ thị (tới $n=245$, 0 hard-kill), chứng minh **3** nghiệm tối ưu không tầm thường (+ 2 trivial closure) và cải thiện so với hoán vị đơn vị trên **9** đồ thị (so với 2 tối ưu và 8 cải thiện tới $n=72$ của Pairwise SAT).
  - **MIP baselines:** Gurobi MIP cải thiện trên **7** đồ thị so với **3** của CPLEX MIP (0 tối ưu không tầm thường trong 30 s).
  - **CP baselines:** không bị giới hạn kích thước trên cả 58 đồ thị; OR-Tools CP-SAT cải thiện trên **24** đồ thị (**3** tối ưu không tầm thường, tới $n=1{,}104$) và IBM CP Optimizer cải thiện trên **44** đồ thị (**4** tối ưu không tầm thường, tới $n=2{,}003$).
