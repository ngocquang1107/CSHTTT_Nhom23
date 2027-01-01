# Thực nghiệm 2: Đánh giá ảnh hưởng của tiếng Việt và ngữ cảnh hội thoại đến độ chính xác gọi hàm

## 1. Mục tiêu

Thực nghiệm mở rộng đánh giá phân tích ý định trong Mục 4.1 của bài báo *Explainability Assistant: A Conversational XAI Interface for Interpreting Energy Consumption Models*. Nhóm khảo sát ảnh hưởng của ngôn ngữ, sự hiện diện của thông tin không liên quan trong lịch sử hội thoại, sự thay đổi đối tượng tham chiếu và tác dụng của hướng dẫn bổ sung trong prompt. Thực nghiệm sử dụng bộ chấm của Thực nghiệm 1, lấy M2 làm thước đo chính. M2 so khớp cấu trúc, cho phép hoán vị giới hạn đối với những lời gọi được xác định là độc lập, đồng thời yêu cầu đầu ra phù hợp lược đồ hàm.

## 2. Dữ liệu và thiết lập thực nghiệm

Bộ kiểm thử gồm 42 tình huống cơ sở, được triển khai thành 126 trường hợp cho mỗi cấu hình. Kịch bản ngôn ngữ sử dụng 30 tình huống chọn từ tập A, B và C của tác giả, mỗi tình huống có ba phiên bản: tiếng Anh, tiếng Việt có dấu và tiếng Việt không dấu. Câu hỏi và lịch sử hội thoại được chuyển ngữ cùng nhau, giữ nguyên nhãn lời gọi hàm. Kịch bản ngữ cảnh gồm 12 tình huống xây dựng thêm, mỗi tình huống có ba phiên bản: lịch sử ngắn, lịch sử có thông tin gây nhiễu, lịch sử có chuyển đổi ID.

Hai cấu hình sử dụng cùng mô hình `gemini-3.5-flash-lite`, nhiệt độ sinh bằng 0 và cùng thứ tự kiểm thử xáo trộn bằng seed 42. Cấu hình Base sử dụng hàm tạo system prompt của project giữa kỳ. Cấu hình Guided bổ sung hướng dẫn ánh xạ các thuật ngữ tiếng Việt có dấu và không dấu sang tên đặc trưng tiếng Anh, xác định bản ghi hoặc tập con được chọn gần nhất, bỏ qua lượt không liên quan và không tự suy đoán ID khi thiếu thông tin. Giữ nguyên tên hàm, tên tham số và định dạng JSON đầu ra. Mô hình trả về danh sách lời gọi hàm cùng lời giải thích dự kiến; không thực thi các hàm XAI trong thực nghiệm này.

Mỗi cấu hình có 126 phản hồi hợp lệ để chấm. Tổng cộng 264 bản ghi trong nhật ký, gồm 252 phản hồi thành công và 12 lỗi dịch vụ HTTP 503 (Base: 2; Guided: 10), tất cả được gọi lại thành công. Lỗi dịch vụ không tính là lỗi gọi hàm. Đối chiếu nhật ký với bộ dữ liệu, phiên bản mô hình được API trả về, mã băm chương trình và bộ dữ liệu; chạy lại chương trình phân tích độc lập cho kết quả khớp cả bốn CSV (ngoại trừ các trường đường dẫn).

## 3. Kết quả

### 3.1. Độ chính xác tổng thể

| Cấu hình | M0 | M1 | M2 |
|---|---:|---:|---:|
| Base | 88/126 (69,84%) | 115/126 (91,27%) | 115/126 (91,27%) |
| Guided | 89/126 (70,63%) | 117/126 (92,86%) | 117/126 (92,86%) |

Trên cùng 126 đầu ra của Base, M2 công nhận thêm 27 trường hợp so với M0; tương ứng với Guided là 28 trường hợp. Đây là ảnh hưởng của thước đo chứ không phải sự cải thiện của mô hình.

### 3.2. Ảnh hưởng của ngôn ngữ và ngữ cảnh

| Điều kiện | Số mẫu | Base (M2) | Guided (M2) | Chênh lệch (điểm %) |
|---|---:|---:|---:|---:|
| Tiếng Anh | 30 | 28/30 (93,33%) | 28/30 (93,33%) | 0 |
| Tiếng Việt có dấu | 30 | 27/30 (90,00%) | 28/30 (93,33%) | +3,33 |
| Tiếng Việt không dấu | 30 | 26/30 (86,67%) | 27/30 (90,00%) | +3,33 |
| Lịch sử ngắn | 12 | 11/12 (91,67%) | 11/12 (91,67%) | 0 |
| Lịch sử có nhiễu | 12 | 12/12 (100%) | 12/12 (100%) | 0 |
| Lịch sử đổi ID | 12 | 11/12 (91,67%) | 11/12 (91,67%) | 0 |
| Tổng | 126 | 115/126 (91,27%) | 117/126 (92,86%) | +1,59 |

![So sánh độ chính xác M2 theo điều kiện](Hinh_TN2_so_sanh_prompt.png)

Với Base, độ chính xác trên phiên bản tiếng Việt có dấu và không dấu thấp hơn tiếng Anh lần lượt 3,33 và 6,67 điểm phần trăm. Guided đưa tiếng Việt có dấu lên ngang tiếng Anh và thu hẹp chênh lệch của tiếng Việt không dấu còn 3,33 điểm phần trăm. Nếu gộp riêng 60 phiên bản tiếng Việt (có dấu và không dấu), kết quả tăng từ 53/60 (88,33%) lên 55/60 (91,67%). Chênh lệch trên từng nhóm 30 mẫu chỉ tương ứng một hoặc hai trường hợp, nên không đủ để kết luận có sự khác biệt ổn định trên toàn bộ truy vấn tiếng Việt.

Kịch bản ngữ cảnh đạt 34/36 (94,44%) ở cả hai cấu hình. Không có bằng chứng Guided làm tăng độ chính xác ở kịch bản này. Điều kiện nhiễu có điểm cao hơn lịch sử ngắn, nhưng chỉ khác một mẫu nên không thể suy ra thông tin nhiễu có lợi cho hệ thống.

### 3.3. So sánh ghép cặp theo từng trường hợp

| Trạng thái M2 trên cùng một trường hợp | Số lượng |
|---|---:|
| Cả hai đúng | 115 |
| Chỉ Base đúng | 0 |
| Chỉ Guided đúng | 2 |
| Cả hai sai | 9 |

Trong 126 cặp, hai trường hợp từ sai thành đúng, không có trường hợp từ đúng thành sai. Chuỗi lời gọi hàm giống hệt nhau ở 122/126 trường hợp. Bốn trường hợp có thay đổi đầu ra gồm hai trường hợp được sửa đúng và hai trường hợp vẫn không khớp nhãn. Như vậy, mức tăng 1,59 điểm phần trăm là kết quả quan sát của một lần sinh, chưa đủ bằng chứng khẳng định hiệu quả tổng quát hoặc ý nghĩa thống kê.

## 4. Phân tích lỗi

| Loại lỗi theo M2 | Base | Guided |
|---|---:|---:|
| Thiếu toàn bộ lời gọi | 5 | 5 |
| Sai tên hàm | 4 | 2 |
| Gọi hàm ngoài yêu cầu | 2 | 1 |
| Thừa lời gọi | 0 | 1 |
| Tổng số không khớp | 11 | 9 |

![Phân bố trường hợp không khớp M2](Hinh_TN2_phan_loai_loi.png)

Nhóm What-if và dự đoán mới gồm 21 trường hợp (15 thuộc kịch bản ngôn ngữ, 6 thuộc kịch bản ngữ cảnh). Số trường hợp đúng tăng từ 13/21 (61,90%) lên 14/21 (66,67%). Guided vẫn còn 7/9 lỗi tập trung ở nhóm này.

### 4.1. Hai trường hợp Guided sửa đúng

**L-B08-vi.** Sau khi xem và yêu cầu dự đoán mẫu ID 88, người dùng hỏi: “Nếu mức tiêu thụ điện trước đó là 7500 thì sao?”. Nhãn chuẩn là `["what_if_one(id=88, past_electricity=7500)"]`. Base trả danh sách rỗng và yêu cầu thêm hai giá trị nhiệt độ như khi dự đoán mẫu mới. Guided trả `["what_if_one(id=88, past_electricity=7500.0)"]`, khớp M2.

**L-B77-vi_plain.** Sau khi yêu cầu dự đoán ID 99, người dùng nói `Do khong phai dieu toi mong doi.` (Đó không phải điều tôi mong đợi). Nhãn chuẩn không yêu cầu gọi hàm. Base tự gọi `cfes_one(id=99)`; Guided trả danh sách rỗng và hỏi người dùng muốn thực hiện phân tích nào. Đây là cải thiện về tránh tự ý thực thi công cụ, phù hợp với nhãn đã xác lập.

### 4.2. Những lỗi còn lại

**L-B18-en, L-B18-vi, L-B18-vi_plain.** Lịch sử yêu cầu dự đoán mẫu 300, câu hỏi thay đổi hai nhiệt độ thành 25 và 20. Nhãn kỳ vọng `what_if_one(id=300, indoor_temperature=25, outdoor_temperature=20)`. Guided trả danh sách rỗng ở cả ba phiên bản vì yêu cầu giá trị điện tiêu thụ quá khứ. Base từng tự điền giá trị `past_electricity=7384.0587006751` vào `predict_new` ở phiên bản không dấu. Guided tránh việc tự điền trong ca này, nhưng chưa hoàn thành tác vụ What-if; cả hai vẫn sai theo M2.

**C-CTX10-switch.** Người dùng chuyển từ ID 96 sang ID 205, sau đó hỏi dự đoán nếu nhiệt độ ngoài trời của bản ghi đó bằng 21 độ. Base gọi `show_one(id=205)`. Guided gọi thêm `what_if_one(id=205, outdoor_temperature=21.0)` bên cạnh `show_one(id=205)`. Dù Guided đã sinh đúng thao tác đích, lời gọi thừa khiến danh sách không khớp nhãn theo M2. Đây không phải lỗi nhớ ID, và cũng không phải bằng chứng thực thi đầu-cuối thất bại; cần kiểm chứng ở tầng thực thi.

## 5. Chi phí tài nguyên quan sát từ nhật ký

| Chỉ số trên 126 phản hồi thành công mỗi cấu hình | Base | Guided |
|---|---:|---:|
| Tổng token đầu vào | 446.301 | 462.807 |
| Tổng token đầu ra | 8.540 | 8.329 |
| Tổng token | 454.841 | 471.136 |
| Trung bình token đầu vào/lượt | 3.542,07 | 3.673,07 |
| Trung vị thời gian phản hồi (giây) | 1,6266 | 1,3074 |
| Trung bình thời gian phản hồi (giây) | 2,3577 | 2,4637 |

Hướng dẫn bổ sung tăng 131 token đầu vào trên mỗi trường hợp theo log (khoảng 3,70%). Tổng lượng token thành công tăng khoảng 3,58%. Thời gian phản hồi chỉ là quan sát tại hai lượt chạy tuần tự, không bao gồm thời gian của lỗi 503, khoảng nghỉ hay thời gian chờ người dùng chạy tiếp. Không quy kết chênh lệch độ trễ và tỷ lệ lỗi dịch vụ cho prompt; chưa tính tiền API thực trả.

## 6. Kết luận và hạn chế

Thực nghiệm cho thấy mô hình duy trì độ chính xác gọi hàm tương đối cao với câu hỏi tiếng Việt trên bộ kiểm thử đã xây dựng. Cấu hình Guided sửa được hai trường hợp mà không làm sai thêm trường hợp nào theo M2, song độ chính xác tổng thể chỉ tăng 1,59 điểm phần trăm và không cải thiện nhóm kiểm thử ngữ cảnh. Lỗi chủ yếu còn lại là phân biệt What-if trên bản ghi có sẵn với dự đoán bản ghi mới. Hướng cải tiến tiếp theo là làm rõ quy tắc này trong prompt hoặc lược đồ công cụ và đánh giá trên bộ kiểm thử mới, không tối ưu tiếp dựa vào chính tập hiện tại rồi coi kết quả là đánh giá độc lập.

Giới hạn: một mô hình, một phản hồi thành công trên mỗi điều kiện, 42 tình huống cơ sở có các phiên bản tương ứng nên không coi 126 trường hợp là độc lập; Base được chạy trước Guided và có khả năng biến động dịch vụ. Bản dịch và nhãn cần được nhóm kiểm tra độc lập; không xác nhận được mức độ tổng quát hóa trên người dùng thực tế. Thước đo M2 kiểm tra khớp nhãn lời gọi, không chứng minh tính chính xác của kết quả tính toán XAI, tính hữu ích của lời giải thích hoặc độ chính xác đầu-cuối. Prompt Guided được chuẩn bị trước khi xem kết quả Base theo thiết kế ban đầu, nhưng không có tập đánh giá ngoài độc lập.

## Nguồn và tái lập

- Bài báo gốc `2609.11860v1.pdf`, Mục 4.1 và Phụ lục B.
- Kho dữ liệu tác giả: https://github.com/krkv/llm-evaluation
- Project `TN2_tieng_Viet`: `cases.json`, `cases_review.csv`, `source_records.json`, `run_tn2.py`, `analyze_tn2.py`, `scorer.py`.
- Nhật ký thực nghiệm của nhóm ngày 29/12/2026: `runs/base_lite35` và `runs/guided_lite35`.
- Chấm lại ngoại tuyến: `python analyze_tn2.py --runs runs/base_lite35 runs/guided_lite35 --out analysis/compare_lite35`.
