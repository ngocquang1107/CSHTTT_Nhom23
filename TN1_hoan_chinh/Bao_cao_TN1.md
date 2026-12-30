# Thực nghiệm 1. Tái chấm ngoại tuyến và phân tích lỗi gọi hàm của Explainability Assistant

## Mục tiêu và câu hỏi nghiên cứu

Thực nghiệm kiểm tra ảnh hưởng của phương pháp so khớp lời gọi hàm đối với kết quả đánh giá khả năng phân tích ý định của mô hình ngôn ngữ lớn. Hai câu hỏi chính: (i) phương pháp khớp chuỗi tuyệt đối bỏ sót bao nhiêu trường hợp có cùng cấu trúc lời gọi; (ii) các mô hình khác nhau ở những loại sai sót nào sau khi chuẩn hóa biểu diễn. Nhóm không thay đổi mô hình hoặc sinh lại đầu ra trong đợt thực nghiệm này.

## Dữ liệu, công cụ và quy trình

Bài báo *Explainability Assistant: A Conversational XAI Interface for Interpreting Energy Consumption Models*, mục 4.1 và Bảng 2, công bố ba tập chuẩn A (20), B (80), C (80), với 20 hàm của hệ thống. Hai tập B và C được tạo tự động và hiệu đính thủ công. Từng mẫu gồm câu hỏi, lịch sử hội thoại và lời gọi chuẩn. Nguồn: https://github.com/krkv/llm-evaluation. Kết quả công bố gồm bốn mô hình GPT-5-mini, Llama-3.3-70B, Gemini-2.0-Flash, Gemini-2.5-Flash. Nhóm bổ sung hai bộ log đã sinh trong giữa kỳ, được đặt tên Gemini-3.1-Flash-Lite và Gemini-3.5-Flash-Lite.

Thực nghiệm sử dụng 18 CSV đầu ra và 3 CSV nhãn; tổng cộng 1.080 đầu ra trên 180 tình huống cơ sở, mỗi mô hình có đủ 180 mẫu với khóa (mô hình, tập, ID) duy nhất. Tệp ZIP tác giả có comment `d885fa95eb8872718b5714babc9a7deb609b2303`, được lưu như dấu vết phiên bản, chưa xác minh độc lập commit qua GitHub. Ba CSV nhãn của project giữa kỳ trùng byte với nguồn tác giả. Tất cả 360 dòng dùng chấm hai mô hình ở đợt trước trùng các trường chấm đã xác minh. Tất cả lịch sử khớp khi phân tích danh sách; 8 khác biệt văn bản câu hỏi là cách ghi 22 và 22.0 ở C11/C52 trong log bốn mô hình tác giả. Có 11 khác biệt văn bản nhãn giữa log và tập chuẩn; xem `reference_audit.csv`, không âm thầm sửa nhãn.

Mã Python dùng thư viện chuẩn `ast`, `decimal` và `collections.Counter`. Bộ chấm M0–M2 giống bản đầu tiên, vượt qua 28 kiểm thử đơn vị. M0 so sánh trực tiếp hai chuỗi như `calculate_accuracy.py` của tác giả; M1 phân tích cấu trúc danh sách các lời gọi, chuẩn hóa khoảng trắng, thứ tự tham số đặt tên và biểu diễn số đặc trưng (ví dụ 22 và 22.0), giữ nguyên kiểu ID và thứ tự lời gọi. M2 mở rộng M1 bằng hoán vị giới hạn cho danh sách chỉ chứa các hàm thông tin không tham số trong allowlist, giữ số lần xuất hiện bằng Counter. Không tự sửa tên hàm, giá trị, ID, thiếu/thừa lời gọi hoặc danh sách bị đóng gói sai. Chỉ so khớp cấu trúc, không thực thi hàm và không chứng minh tính tương đương nghiệp vụ. Nhãn chính lấy từ từng log, bao gồm nhãn có vấn đề và gắn cờ riêng.

Với mỗi thước đo, độ chính xác = số mẫu khớp / tổng số mẫu × 100%. Tổng hợp theo A, B, C, A+B, A+C, A+B+C. A+B và A+C có chung A nên khi tổng hợp dùng 180 mẫu riêng biệt, không cộng thành 200. Các nhóm lỗi chính loại trừ nhau theo thứ tự ưu tiên của mã chấm; một lỗi nhãn có thể đồng thời tồn tại với lỗi đầu ra.

## Kết quả

**Bảng 1. Độ chính xác theo từng phương pháp trên hai tập kết hợp.**

| Mô hình | Tập | Bài báo (%) | M0 (%) | M1 (%) | M2 (%) |
|---|---|---:|---:|---:|---:|
| Gemini-2.0-Flash | A+B | 88 | 86,00 | 86,00 | 86,00 |
| Gemini-2.0-Flash | A+C | 91 | 89,00 | 89,00 | 89,00 |
| Gemini-2.5-Flash | A+B | 94 | 89,00 | 94,00 | 94,00 |
| Gemini-2.5-Flash | A+C | 93 | 82,00 | 93,00 | 93,00 |
| Llama-3.3-70B-Instruct | A+B | 78 | 77,00 | 77,00 | 77,00 |
| Llama-3.3-70B-Instruct | A+C | 74 | 72,00 | 72,00 | 72,00 |
| GPT-5-mini | A+B | 74 | 72,00 | 74,00 | 74,00 |
| GPT-5-mini | A+C | 79 | 76,00 | 78,00 | 79,00 |
| Gemini-3.1-Flash-Lite | A+B | — | 57,00 | 94,00 | 94,00 |
| Gemini-3.1-Flash-Lite | A+C | — | 51,00 | 95,00 | 95,00 |
| Gemini-3.5-Flash-Lite | A+B | — | 57,00 | 94,00 | 94,00 |
| Gemini-3.5-Flash-Lite | A+C | — | 51,00 | 96,00 | 96,00 |

**Bảng 2. Kết quả trên 180 mẫu riêng biệt mỗi mô hình.**

| Mô hình | M0 đúng/180 | M1 đúng/180 | M2 đúng/180 | M2 (%) | Δ M2−M0 (đpt) |
|---|---:|---:|---:|---:|---:|
| Gemini-2.0-Flash | 162 | 162 | 162 | 90,00 | 0,00 |
| Gemini-2.5-Flash | 153 | 169 | 169 | 93,89 | 8,89 |
| Llama-3.3-70B-Instruct | 137 | 137 | 137 | 76,11 | 0,00 |
| GPT-5-mini | 139 | 141 | 142 | 78,89 | 1,67 |
| Gemini-3.1-Flash-Lite | 97 | 173 | 173 | 96,11 | 42,22 |
| Gemini-3.5-Flash-Lite | 97 | 173 | 173 | 96,11 | 42,22 |

Tổng cộng M0 khớp 785/1.080 (72,69%), M1 khớp 955/1.080 (88,43%) và M2 khớp 956/1.080 (88,52%). Có 170 trường hợp được công nhận lại nhờ chuẩn hóa hình thức và một trường hợp nhờ hoán vị giới hạn. Hai Flash-Lite đều tăng từ 97/180 lên 173/180, tức 42,22 điểm phần trăm; chênh lệch này đến từ thước đo, không phải mô hình được cải tiến. Kết quả 94–96% của báo cáo giữa kỳ trùng với M1/M2, không trùng M0; chưa xác định chính xác cách chấm giữa kỳ tạo ra những số đó. Hai mô hình Flash-Lite cùng đạt 96,11% trên 180 mẫu. Chúng có 161/180 đầu ra chuỗi giống nhau và chỉ khác trạng thái M2 ở A16 và B74 (mỗi mô hình đúng một mẫu mà mô hình kia sai); không có bằng chứng về ưu thế tổng thể hoặc sự độc lập của các lần sinh chỉ từ log này.

Gemini-2.5-Flash và GPT-5-mini đạt điểm M2 trùng số liệu công bố. Gemini-2.0-Flash vẫn thấp hơn bài báo 2 điểm phần trăm ở cả A+B và A+C; Llama thấp hơn lần lượt 1 và 2 điểm. Không có đủ bằng chứng xác định nguyên nhân, và không được ép kết quả khớp với bài báo. Sự trùng khớp ở hai mô hình khác không chứng minh tác giả đã dùng đúng bộ chấm M2.

## Phân tích lỗi

| Nhóm khác biệt M0 | G2.0 | G2.5 | Llama | GPT | G3.1 Lite | G3.5 Lite | Tổng |
|---|---:|---:|---:|---:|---:|---:|---:|
| Khác biểu diễn | 0 | 16 | 0 | 2 | 76 | 76 | 170 |
| Hoán vị được phép | 0 | 0 | 0 | 1 | 0 | 0 | 1 |
| Sai cấu trúc | 0 | 0 | 11 | 23 | 0 | 0 | 34 |
| Sai lược đồ | 0 | 0 | 4 | 0 | 0 | 0 | 4 |
| Sai tham số | 9 | 3 | 3 | 0 | 1 | 1 | 17 |
| Sai tên hàm | 2 | 1 | 4 | 0 | 0 | 0 | 7 |
| Thiếu toàn bộ | 1 | 4 | 5 | 1 | 1 | 1 | 13 |
| Thiếu một phần | 1 | 1 | 1 | 2 | 0 | 0 | 5 |
| Thừa lời gọi | 1 | 1 | 11 | 5 | 1 | 1 | 20 |
| Gọi khi không yêu cầu | 3 | 0 | 3 | 5 | 2 | 2 | 15 |
| Vấn đề nhãn | 1 | 1 | 1 | 2 | 2 | 2 | 9 |

Ví dụ A06 của Flash-Lite: nhãn `mistake_group(indoor_temperature_min=27, indoor_temperature_max=29)` và lời gọi sinh `mistake_group(indoor_temperature_min=27.0, indoor_temperature_max=29.0)` tương đương theo quy tắc tham số số. A16 của Gemini-3.1 dùng `indoor_temperature_min=30.0` thay vì `outdoor_temperature_min=30`, là sai đặc trưng, vẫn bị chấm sai. B74 của Gemini-3.5 thêm `outdoor_temperature_min=15.0` vào cả hai lời gọi, không trùng nhãn. B18 của cả hai không sinh lời gọi what-if cần thiết. C46 sinh thừa `count_all()`. A05 và A17 là các ca cần kiểm tra nhãn: A05 có tên `what_if` thay vì `what_if_one`; A17 gộp hai lời gọi trong một chuỗi. Phân tích độ nhạy common_gold_v2 sửa riêng hai nhãn này và cho hai Flash-Lite cùng 174/180 (96,67%); không thay kết quả chính. GPT-5-mini có 23 ca lỗi cấu trúc là nhóm lỗi chính, 24 đầu ra không hợp lệ theo kiểm tra parser/schema; Llama có 16 đầu ra không hợp lệ. Hai chỉ số có thể khác nhau do thứ tự ưu tiên phân loại lỗi.

## Thảo luận và hạn chế

M1 giải quyết phần lớn khác biệt biểu diễn, M2 chỉ bổ sung một ca trên toàn bộ dữ liệu. Bộ chấm đề xuất có lợi khi đầu ra dùng biểu diễn số khác nhau, đặc biệt là Flash-Lite. Tuy vậy, phép so khớp nhãn không đo được độ chính xác thực thi cuối-cuối, tính hữu ích SHAP/DiCE hoặc độ tin cậy trong vận hành. Các nhãn có lỗi, khác biệt phiên bản, quy mô 180 tình huống và việc hai tập kết hợp dùng chung A giới hạn diễn giải. Chỉ có một tập log trên mỗi tên mô hình; chưa xác minh model ID ở phản hồi API, prompt, cấu hình sinh và thời điểm của từng lần chạy, chưa đo độ trễ, token/chi phí, chưa có lần lặp độc lập. Hai log Flash-Lite có độ giống nhau cao; cần giữ log gốc và xác minh cách sinh nếu muốn so sánh thế hệ mô hình. Các kết quả tái chấm không chứng minh năng lực tăng hoặc giảm giữa các phiên bản. Đóng góp của nhóm là bộ chấm cấu trúc, đối chiếu nguồn, phân tích định lượng và phân loại sai sót, không phải huấn luyện hay cải tiến LLM.
