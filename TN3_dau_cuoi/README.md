# TN3 — Đánh giá đầu-cuối Explainability Assistant

## 1. Phạm vi

Dùng Gemini-3.5-Flash-Lite (tên API đã hoạt động ở TN2), prompt Guided của TN2, cùng Back-end năng lượng từ project giữa kỳ. Kiểm tra chuỗi: câu hỏi + lịch sử các câu hỏi của người dùng → phản hồi LLM JSON → AST/lược đồ → gọi hàm thật của `instances/energy/executive.py` → kiểm tra kết quả HTML bằng đường tính đối chiếu. Không dựng lại Next.js, không sinh thêm phần diễn giải bằng LLM sau thực thi và không đánh giá tính dễ dùng của giao diện. Không gửi kết quả thực thi hoặc dữ liệu từng hàng lên API; prompt gốc vẫn gửi thống kê tổng hợp và lịch sử các câu hỏi. Chỉ chạy tập con các hàm liên quan; lời gọi hợp lệ nhưng ngoài tập con được ghi là `out_of_scope`, không giả lập kết quả.

### Dữ liệu cố định

Nguồn: các tệp từ `thuc_nghiem_giua_ki.zip` người dùng cung cấp. Cặp đúng với Back-end là `instances/energy/data/summer_workday_test.csv` (357 dòng, 3 đặc trưng, nhãn `y`) và `instances/energy/model/custom_gp_model.pkl`. Không dùng `energy_test_data.csv` ở thư mục gốc (71 dòng, cấu trúc cột khác) hoặc `energy_gp_model.pkl` ở thư mục gốc (pickle khác). `source_manifest.json` ghi SHA-256 của dữ liệu, mô hình, executive, prompt và lược đồ hàm. `energy_snapshot.csv` là bản sao CSV gốc, chỉ dùng kiểm tra thiết kế, không thay thế dữ liệu chạy Back-end. Chỉ nạp pickle từ project gốc đã kiểm tra mã băm; không nạp pickle từ nguồn không tin cậy.

ID là chỉ số dòng 0-based của CSV như mã gốc. Xếp 357 dòng theo (y, ID), chia thành 4 nhóm thứ hạng bằng các mốc floor(q*357/4), q=0..4; dùng Python random.Random(42).sample(group,5) lần lượt cho từng nhóm, sắp xếp 5 ID trong nhóm trước khi tạo hội thoại. Không chọn ID dựa vào kết quả LLM. Danh sách 20 ID: `selected_records.csv`. `cases.json` và `cases_review.csv` ghi 120 lượt (20 hội thoại × 6), mỗi lượt có câu hỏi, lịch sử, nhãn và nhóm. Các bản ghi và lượt trong cùng hội thoại không độc lập thống kê. Lượt đếm dữ liệu được lặp với 5 ngưỡng; báo cáo số lượt chứ không gọi đó là 20 điều kiện lọc độc lập.

| Lượt | Tác vụ | Hàm yêu cầu |
|---|---|---|
| 1 | Xem bản ghi | show_one |
| 2 | Dự đoán + SHAP | predict_one, explain_one |
| 3 | Thay một đặc trưng, giữ nguyên đặc trưng khác | what_if_one |
| 4 | Sai số tuyệt đối trên bản ghi gốc | mistake_one |
| 5 | Phương án giảm dự đoán | cfes_one |
| 6 | Đếm dữ liệu theo ngưỡng ngoài trời | count_group |

Mỗi hội thoại chạy theo thứ tự các lượt; lịch sử đưa vào prompt là các câu hỏi trước đó của người dùng, đúng cơ chế prompt gốc, không phải lịch sử đầy đủ gồm câu trả lời công cụ. Câu hỏi ở lượt 4–5 nêu rõ quay lại bản ghi gốc; What-if không chỉnh sửa dữ liệu gốc. Đây là phép thử theo kịch bản định trước, không phải tương tác người dùng tự do.

## 2. Các chế độ

- `preflight`: 6 lượt đối chiếu trên ID 55, không API. Dùng kiểm tra phụ thuộc, pickle và khả năng trả HTML của Back-end. Không tính vào bảng chính.
- `controls`: 3 phép thử biên không API: giả định nhiệt độ 0 (ngoài miền quan sát, chỉ kiểm tra mã), lọc past_electricity < 0, ID 999 không tồn tại. Hai ca số 0 nhằm kiểm chứng nghi vấn từ việc mã gốc dùng `if value` thay vì `if value is not None`. Ca không tồn tại đạt nếu Back-end báo không có dữ liệu. Không trộn với 120 lượt chính.
- `gold`: chạy chính xác lời gọi trong nhãn chuẩn trên 120 lượt (không API), kiểm chứng Back-end ngay cả khi đầu vào hoàn hảo. M0–M2 của gold chỉ là kiểm tra nội bộ, không phải accuracy của LLM.
- `live`: 120 lượt gọi Gemini thực sự với cùng câu hỏi, lịch sử và Back-end. Đầu ra sinh ra được thực thi qua dispatch hạn chế (AST, lược đồ, tên hàm cho phép, tối đa 4 lời gọi mỗi lượt). Không dùng eval/exec. Không dùng nhãn để thay thế đầu ra mô hình. Prompt Guided đã cố định từ TN2; không sửa theo kết quả kiểm thử. Không so sánh Guided với Base trong TN3.

## 3. Đối chiếu và chỉ số

- M0/M1/M2: kế thừa `scorer.py` TN1/TN2.
- `backend_executed`: lượt có ít nhất một lời gọi, mọi lời gọi được thực thi không phát sinh ngoại lệ. Nếu ngoài phạm vi hoặc bị chặn, không tính thành công thực thi; ghi nguyên nhân riêng. Chỉ số không đồng nghĩa kết quả số đúng.
- `all_outputs_verified`: kiểm tra mọi đầu ra trên chính tham số mà LLM gọi. Vì vậy lời gọi sai ID nhưng tính đúng trên ID sai vẫn có thể đạt chỉ số này; phải xem thêm `task_success`.
- `task_success`: tất cả lời gọi cần thiết cho tác vụ xuất hiện (tôn trọng số lần gọi), kết quả được đối chiếu đúng, không có lỗi thực thi hoặc dữ liệu ngoài phạm vi. Cho phép đảo thứ tự hai thao tác đọc độc lập predict/explain và cho phép tối đa một lời gọi show_one thừa trên đúng ID của tác vụ, nếu kết quả cũng đúng. Không cho phép các lời gọi thừa khác hoặc gọi lặp. Đây là tiêu chí vận hành bảo thủ, không phải phép đánh giá ngữ nghĩa toàn diện. Không tự nhận các thao tác khác tên tương đương khi chưa định nghĩa đối chứng.
- Đối chiếu bằng mô hình đã nạp, không huấn luyện mô hình mới: show_one so sánh hàng dữ liệu; predict_one/predict_new tính bằng model.predict trên mảng đúng thứ tự; mistake_one tính |y−prediction|; count_group dùng mặt nạ >/<, áp dụng cả ngưỡng 0; what_if_one sao chép hàng và thay đúng các trường, đối chiếu cả giá trị trước/sau và dự đoán trước/sau. Sai số hiển thị chấp nhận 0,011 đơn vị khi HTML làm tròn 2 chữ số, dữ liệu hàng dùng dung sai 1e-5, đặc trưng What-if 1e-6.
- SHAP: liệt kê 2^3 tập con, tính kỳ vọng có trọng số trên đúng 25 cụm nền đã dùng trong KernelExplainer, tính giá trị Shapley bằng công thức tổ hợp độc lập. So với bảng HTML, kiểm tra tính cộng tính (baseline + tổng đóng góp ≈ dự đoán); dung sai tuyệt đối 1e-4 và tương đối 1e-6 từng đặc trưng. Dùng chung mô hình và nền, không khẳng định kiểm chứng ngoài mô hình.
- DiCE: giữ nguyên lời gọi `cfes_one` gốc (10 phản thực được yêu cầu, tối đa 3 được hiển thị, hai nhiệt độ được phép thay đổi, khoảng mục tiêu [0, dự đoán gốc]). Quan sát ứng viên thô tại `_get_change_string` mà không sửa thuật toán; tính lại dự đoán bằng model.predict, kiểm tra nhiệt độ trong miền dữ liệu, mức tiêu thụ quá khứ giữ nguyên, ít nhất một nhiệt độ thay đổi và dự đoán giảm hơn 0,011. Kiểm tra giá trị làm tròn hiển thị khớp ứng viên thô và tính lại từ phương án hiển thị, kiểm tra phương án vẫn giảm dự đoán. Ghi độ lệch do làm tròn. Thành công nếu có ≥1 phương án hiển thị và tất cả phương án hiển thị hợp lệ theo tiêu chí trên. Không yêu cầu hai lần sinh giống hệt nhau, không kết luận không có phương án nếu DiCE tìm thất bại. Đặt seed Python/NumPy theo case, không đảm bảo DiCE hoàn toàn tất định. Đây là phản thực trên mô hình chứ không phải khuyến nghị can thiệp tiết kiệm điện ngoài thực tế.
- Tách lỗi cấu trúc, sai lược đồ, thiếu hàm, lỗi thực thi/phạm vi, lỗi kết quả, lỗi ý định/thừa hàm; giữ thông tin chi tiết từng lời gọi. Báo cáo tỷ lệ thành công đầu-cuối trên số lượt đã hoàn thành và tỷ lệ hội thoại đủ 6 lượt đúng. Chỉ công bố bảng chính khi đủ 120 lượt mỗi cấu hình. HTTP 503/API error không tính là đầu ra mô hình và được thống kê riêng. Phản hồi sai JSON tính là thất bại; không thay bằng nhãn.

## 4. Chạy trên Windows (PowerShell)

Giải nén ZIP, mở thư mục `TN3_dau_cuoi` trong VS Code. Luôn đứng trong thư mục TN3. Project giữa kỳ: `C:\Big_Assignment\llm-evaluation`.

```powershell
$repo = "C:\Big_Assignment\llm-evaluation"
python run_tn3.py --repo "$repo" --mode preflight --out runs/preflight --dry-run
```

Mong đợi `Source verification OK: 5 files; 6 cases; preflight` và DRY RUN. Nếu tệp thay đổi/mất, không bỏ kiểm tra mã băm, cần xem lại nguồn. Dùng môi trường riêng để không làm hỏng TN2. Các phiên bản trong requirements.txt là cấu hình tương thích dự kiến cho Python 3.12 và mã cũ (gplearn, sklearn); chưa cài và kiểm thử đầy đủ trên máy thực thi này.

```powershell
& "$repo\.venv\Scripts\python.exe" -m venv .venv_tn3
$py = (Resolve-Path ".\.venv_tn3\Scripts\python.exe").Path
& $py -m pip install -r requirements.txt
& $py -m unittest -v test_tn3 test_scorer
```

Dùng `$py` để không cần kích hoạt môi trường PowerShell. Kiểm thử tổng cộng 43: 28 kế thừa và 15 TN3, gồm fixture mô phỏng (không phải kết quả model GP/DiCE thật).

```powershell
& $py run_tn3.py --repo "$repo" --mode preflight --out runs/preflight
```

Kiểm tra 6 lượt; lưu ảnh và gửi log preflight. Một lượt có `task=0` là kết quả cần phân tích, không tự sửa nhãn. Nếu chưa load được pickle hoặc thiếu thư viện, dừng ở đây; chưa gọi API. Tránh cài đặt lại các phụ thuộc vào môi trường TN2. Chỉ sau khi preflight được kiểm tra mới chạy:

```powershell
& $py run_tn3.py --repo "$repo" --mode controls --out runs/controls
& $py run_tn3.py --repo "$repo" --mode gold --out runs/gold
& $py run_tn3.py --repo "$repo" --mode live --model gemini-3.5-flash-lite --variant guided --out runs/live_guided --limit 6
```

Nếu 6 lượt pilot đã được xem xét, tiếp tục 114 lượt còn lại:

```powershell
& $py run_tn3.py --repo "$repo" --mode live --model gemini-3.5-flash-lite --variant guided --out runs/live_guided
& $py analyze_tn3.py --runs runs/gold runs/live_guided runs/controls --out analysis/tn3
```

`live` đọc API key từ file `.env` trong project giữa kỳ hoặc biến môi trường (không in key). Chạy lại lệnh cũ nếu lỗi 503 để tiếp tục, bỏ qua lượt đã có đầu ra (bao gồm JSON sai). Chương trình ghi log từng lượt, kiểm tra manifest trước khi resume. Không đổi môi trường, model, prompt hoặc mã nguồn giữa một lượt chạy. Nếu phải đổi thì dùng thư mục output mới và ghi rõ lý do. Không tải lên `.env`, không gửi `.venv_tn3`, không chia sẻ khóa API.

## 5. Kết quả để gửi

- `runs/preflight/manifest.json`, `runs/preflight/responses.jsonl` và ảnh Terminal preflight;
- sau khi kiểm tra pilot: `runs/gold`, `runs/controls`, `runs/live_guided`, `analysis/tn3`;
- `summary.csv`, `per_case.csv`, `per_call.csv`, `dialogues.csv`, `failure_stages.csv`, `counterfactual_candidates.csv`, `gold_live_pairs.csv`, `run_status.csv` sinh tự động. Log JSONL giữ HTML nguyên gốc để xem lại.

## 6. Tình trạng kiểm thử khi bàn giao

Đã xác minh 5 hash trực tiếp từ ZIP giữa kỳ, kiểm tra thiết kế, dry-run cả 4 chế độ, 43 kiểm thử đơn vị thành công và thử analyzer trên fixture tổng hợp (không đưa kết quả mô phỏng vào gói). Chưa nạp pickle, chạy Back-end thật, SHAP/DiCE thật hay Gemini API tại môi trường tạo gói do thiếu gplearn/dice-ml và không có API key; chưa có kết quả TN3 thực. Kiểm tra tích hợp trên máy nhóm là bắt buộc trước khi chạy API toàn bộ. Sau khi thu được dữ liệu mới, mới lập bảng số liệu, biểu đồ và kết luận.
