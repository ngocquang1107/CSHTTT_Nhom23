# Thực nghiệm 1 — bản mở rộng đã kiểm chứng

Chạy lại bằng Python 3.10+ (chỉ thư viện chuẩn), từ thư mục này:

```bash
python verify_sources.py
python -m unittest discover -s tests -v
python evaluate.py
```

Không gọi API, không cần Internet. `sources/` chứa 21 CSV nguyên byte lấy từ 2 ZIP người dùng cung cấp; `source_manifest.csv` ghi SHA-256 từng CSV. `provenance.json` ghi SHA-256 hai ZIP, chuỗi comment của ZIP GitHub và mapping tên file; không xác minh độc lập commit từ server. `alignment.csv` đối chiếu ID, câu hỏi, lịch sử, nhãn gốc. `data/` chứa snapshot 1.080 dòng và 180 nhãn. `results/` chứa bảng tổng hợp, kết quả từng mẫu, phân loại lỗi, kiểm toán nhãn và phân tích độ nhạy. Không sao chép môi trường ảo, mã gọi API hay thông tin xác thực từ project giữa kỳ.

Bộ chấm giữ nguyên `scorer.py` và 28 kiểm thử từ bản trước; bổ sung số bài báo cho hai mô hình trong `evaluate.py`. Phép chấm chính dùng nhãn lưu kèm log; M1 chuẩn hóa AST, M2 chỉ cho hoán vị nhóm hàm thông tin không tham số đã định nghĩa. Không thực thi lời gọi. Cột common_gold_v2 là phân tích độ nhạy riêng, không thay thế nhãn chính. Kết quả là tái chấm log, không phải lần sinh LLM mới.

Xem `Bao_cao_TN1.md` để tích hợp nội dung vào tiểu luận. Biểu đồ nếu có ở `figures/`. Không coi A+B và A+C là hai tập độc lập. Các mô hình có ID theo tên log, không có bằng chứng xác minh model ID từ API response của từng lần chạy. Số liệu Gemini-2.0 và Llama không tái lập hoàn toàn bảng bài báo; không hiệu chỉnh để ép khớp.
