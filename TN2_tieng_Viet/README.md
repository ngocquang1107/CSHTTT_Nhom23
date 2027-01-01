# Thực nghiệm 2 — Tiếng Việt và ngữ cảnh hội thoại

## Phạm vi
Bộ kiểm thử đã thiết kế, chưa gọi API. Không có số liệu độ chính xác LLM mới trong gói.
Tái sử dụng `scorer.py` của TN1. Đây là nghiên cứu về ánh xạ câu hỏi thành lời gọi hàm, không thực thi XAI và không đánh giá chất lượng văn bản trả lời.

- TN2a: 30 tình huống gốc được chọn có chủ đích từ A/B/C, 5 tình huống cho mỗi nhóm (một lời gọi, nhiều lời gọi, tham chiếu lịch sử, lọc, what-if/dự đoán mới, không gọi hàm). Mỗi tình huống có bản tiếng Anh gốc, bản tiếng Việt dịch thủ công, bản tiếng Việt bỏ dấu tự động. Dịch cả câu hỏi và lịch sử, giữ nguyên nhãn chuẩn. `source_records.json` chứa nội dung gốc để rà soát. Không lấy các nhãn có lỗi lược đồ đã biết. Cần sinh viên thứ hai rà soát bản dịch trước khi chốt dữ liệu.
- TN2b: 12 tình huống mới bằng tiếng Việt, mỗi tình huống có lịch sử ngắn, lịch sử dài có lượt không liên quan, lịch sử dài chuyển ID. Hai lịch sử dài có cùng số lượt; câu hỏi cuối giữ nguyên trong bộ ba; nhãn thay ID trong điều kiện chuyển ID. Chỉ kiểm tra các lịch sử câu hỏi được cung cấp cho bộ phân tích, không phải hội thoại đầu-cuối tự sinh.
- 126 lượt/mô hình/cấu hình. Mỗi lượt độc lập, thứ tự ngẫu nhiên cố định seed 42. Một lần sinh mỗi lượt. Không khẳng định 126 tình huống độc lập (42 tình huống cơ sở).
- Cấu hình base dùng `get_system_prompt(history)` từ project giữa kỳ của nhóm và schema JSON như tác giả. Nhiệt độ sinh đặt 0, ghi lại `model_version` nếu API trả. Cấu hình guided tùy chọn chỉ thêm chỉ dẫn thuật ngữ và tham chiếu lịch sử, chưa tinh chỉnh theo đầu ra test. So sánh guided là khảo sát thăm dò trên cùng tập; không được gọi là kiểm chứng ngoài mẫu.
- M2 là chỉ số chính (giữ kiểu ID, chuẩn hóa số thực của đặc trưng, chỉ cho hoán vị danh sách hàm thông tin không tham số theo TN1, kiểm tra lược đồ). M0 và M1 là đối chứng.
- `[]` đúng chỉ có nghĩa không gọi hàm đúng nhãn; không chứng minh văn bản trả lời phù hợp. Các yêu cầu thiếu ID không được đưa vào tập chính vì nhãn `[]` không phân biệt từ chối, hỏi lại và trả lời tự do.
- Lỗi API được ghi riêng, không chấm như dự đoán sai; phản hồi sai JSON/schema được chấm sai. Báo cáo số đã chấm / số dự kiến và dùng cặp đủ dữ liệu để so sánh. Không dùng điểm từ lượt chạy thử khi prompt/model đã thay đổi. Kết quả chỉ có giá trị với tập và cấu hình đã kiểm thử.
- Nguồn: https://github.com/krkv/llm-evaluation (CSV A, B, C đã dùng TN1); mã bộ chấm TN1.

## Chạy trên Windows (PowerShell)
Mở thư mục TN2 bằng VS Code. Đặt `$repo` là đường dẫn THƯ MỤC project giữa kỳ có file `instances/energy/prompt.py` (không phải thư mục TN1 hoặc ZIP).
Ví dụ:
```powershell
$repo = "C:\Users\ngocq\Downloads\thuc_nghiem_giua_ki\llm-evaluation"
Test-Path "$repo\instances\energy\prompt.py"
```
Nếu False, tìm đường dẫn đúng trong project giữa kỳ. Giữ `.env` cục bộ, tuyệt đối không gửi khóa API. Dùng Python của môi trường giữa kỳ đã có google-genai, pydantic, python-dotenv và các phụ thuộc của prompt. Nếu môi trường chưa có ba thư viện này, cài vào môi trường phù hợp: `python -m pip install google-genai pydantic python-dotenv`. Các phụ thuộc riêng của prompt cần giữ như giữa kỳ.

```powershell
python -m unittest -v test_tn2
python run_tn2.py --repo "$repo" --model gemini-3.5-flash-lite --out runs/base_lite35 --dry-run
```
`--dry-run` không gọi API. Chọn ID model mà tài khoản của bạn thực sự truy cập được; tên trên lấy từ log giữa kỳ, không phải xác nhận khả dụng hiện tại. Nếu ID không còn truy cập được, đổi `--model` và `--out` tương ứng. Có thể dùng Python trong venv cũ thay cho `python` nếu cần, ví dụ `& "$repo\.venv\Scripts\python.exe"`.

Sau khi rà soát bản dịch, chạy thử 3 lượt (có gọi API):
```powershell
python run_tn2.py --repo "$repo" --model gemini-3.5-flash-lite --out runs/base_lite35 --limit 3
```
Nếu ba lượt trả về status ok và nội dung JSON phù hợp, chạy tiếp:
```powershell
python run_tn2.py --repo "$repo" --model gemini-3.5-flash-lite --out runs/base_lite35
python analyze_tn2.py --runs runs/base_lite35 --out analysis/base_lite35
```
Runner tự bỏ qua các lượt đã có phản hồi hợp lệ hoặc sai cấu trúc; API error có thể chạy lại. Mỗi lượt lưu ngay JSONL. Nếu gặp lỗi API, chương trình dừng để tránh gọi lặp. Nếu sửa file cases hoặc prompt hoặc cấu hình, dùng thư mục `--out` mới. Không chỉnh dữ liệu dựa vào kết quả test.

Tùy chọn chạy cấu hình có hướng dẫn (126 lượt nữa):
```powershell
python run_tn2.py --repo "$repo" --model gemini-3.5-flash-lite --variant guided --out runs/guided_lite35
python analyze_tn2.py --runs runs/base_lite35 runs/guided_lite35 --out analysis/compare_lite35
```
Muốn so sánh mô hình thứ hai, chọn ID thực sự truy cập được và thư mục đầu ra riêng.

## File cần gửi lại
Nén `runs` và `analysis` (sau khi kiểm tra không có thông tin nhạy cảm). Không gửi `.env`, API key, thư mục `.venv`. `responses.jsonl` chứa nội dung phản hồi, thời gian, metadata token và tên phiên bản nếu có; `manifest.json` ghi hash cấu hình. `summary.csv` có độ chính xác theo điều kiện và nhóm tác vụ; `paired.csv` có số cặp cùng đúng/cùng sai/chỉ đúng một bên và chênh lệch điểm phần trăm; `per_case.csv` dùng phân tích lỗi; `prompt_comparison.csv` chỉ có khi so sánh hai cấu hình.
Gói này đã kiểm thử ngoại tuyến dữ liệu và bộ phân tích với dữ liệu mô phỏng trong thư mục tạm; không bao gồm log mô phỏng. Chưa kiểm thử tích hợp API hoặc import prompt giữa kỳ thực tế.
