# Hướng dẫn sử dụng FinReport Intelligence

Giao diện của ứng dụng bằng tiếng Việt. Tài liệu này mô tả từng màn hình và trợ lý hỏi đáp.
Cài đặt và chạy: xem [README](../README.md#quick-start).

## 1. Chạy ứng dụng
- Windows: nháy đúp `run_app.bat` (lần đầu tự tạo `.venv` và cài thư viện).
- Mọi hệ điều hành: `streamlit run app/streamlit_app.py`, hoặc `python app/launcher.py` (tự chọn cổng trống 8501–8520,
  chỉ nghe ở 127.0.0.1, tự mở trình duyệt).
- Không cần Internet và không cần tài khoản. Riêng Trợ lý mở rộng (Gemini) cần Internet và API key.

## 2. Các màn hình
| Màn hình | Dùng để |
|---|---|
| Trang chủ | Giới thiệu quy trình Calculate → Verify → Explain và các số liệu chính tính trên bộ dữ liệu đang mở; lối tắt tới Tổng quan, hồ sơ doanh nghiệp ưu tiên số 1 hoặc trợ lý. |
| Tổng quan ngành | Bản đồ mức cảnh báo 5 năm, số doanh nghiệp theo sức khỏe, bảng ưu tiên, không gian rủi ro 3D. Chọn một dòng để mở hồ sơ hoặc cảnh báo. |
| Hồ sơ doanh nghiệp | Lý do cảnh báo, 6 chỉ số chính, biểu đồ so trung vị ngành, tín hiệu, bảng 18 chỉ tiêu và **Truy vết một chỉ tiêu** (ô dữ liệu gốc → công thức → kết quả, đối chiếu metrics mẫu nếu có). |
| Trung tâm cảnh báo | Danh sách theo hạng ưu tiên; mỗi cảnh báo có nhận xét, trạng thái 3 bước, ô bằng chứng kèm giá trị; chấp nhận/bác bỏ (bác bỏ bắt buộc ghi lý do) và nhật ký quyết định. |
| What-if vốn lưu động | Đặt DSO và số ngày tồn kho mục tiêu → tiền giải phóng, CFO và FCF sau điều chỉnh, mặt cong FCF 3D. |
| Kiểm chứng | ① Đổi ngưỡng luật rồi chạy lại engine (10 ngưỡng chính, khối «Tất cả 34 ngưỡng» cho phần còn lại); ② sửa số liệu đầu vào của một doanh nghiệp-năm hoặc **xóa trống một ô** để giả lập dữ liệu thiếu. Ô trống không bao giờ được tự điền: Verify báo lỗi dòng đó và confidence bị hạ. Bộ dữ liệu gốc không bị đổi. |
| KPI & xuất file | Chấm lại KPI trên bộ dữ liệu đang chọn, so với 3 baseline, kiểm định độ vững, bộ câu hỏi mẫu đối chiếu đáp án; tải các tệp CSV kết quả và `audit_trail`. |

Năm tài chính chọn chung ở thanh bên; doanh nghiệp đang chọn dùng chung giữa Hồ sơ, Cảnh báo, What-if và Kiểm chứng.
Công tắc **Hiện chi tiết kỹ thuật** (mục **Cài đặt** ở thanh bên, mặc định tắt) hiện thêm Verify, number-guard, mã kịch bản và
tên trường gốc. Mục **Nguồn dữ liệu** cho phép mở bộ dữ liệu khác (thư mục hoặc tệp `.zip` cùng cấu trúc).
Nút **Tiếng Việt / English** ở đầu thanh bên đổi ngôn ngữ giao diện, nhận xét của engine và kiểu số (`12.345,6` hoặc `12,345.6`); mở thẳng bản tiếng Anh bằng `?lang=en`. Nhận xét tiếng Anh cũng qua number-guard. Trợ lý hỏi đáp hiện chỉ hiểu và trả lời tiếng Việt.

Sửa số ở màn hình Kiểm chứng: bấm vào ô ở cột **Giá trị mới**, gõ số, nhấn Enter, rồi bấm **Chạy lại engine với số liệu đã sửa**.
Muốn xóa một dữ kiện: chọn ô rồi nhấn Delete.

## 3. Trợ lý hỏi đáp (nút tròn góc phải dưới, có ở mọi màn hình)
Trợ lý trả lời bằng luật trên số liệu của engine, nhớ ngữ cảnh câu trước nên hỏi nối tiếp được:
- «tình hình tài chính C012» → «điểm mạnh và điểm yếu» → «nên làm gì để cải thiện?» → «nếu giảm DSO xuống 60 ngày thì sao»
- «DSO của C003» → «còn năm 2023?» → «so với C001 thì sao» → «vì sao?»
- «doanh nghiệp nào rủi ro nhất», «công ty nào lỗ năm 2024», «doanh nghiệp nào có ICR dưới 1»
- «DSO là gì», «ngưỡng cảnh báo ICR», «App có những màn hình nào?», «Xuất file kết quả ở đâu?»

Ghi được mã (C001), tên (Tân Khải) hoặc mã chứng khoán giả lập (TKB); không ghi năm thì dùng năm gần nhất. Gõ không dấu hoặc
sai một hai chữ vẫn nhận, và câu trả lời ghi rõ trợ lý đã hiểu thành gì. Câu ngoài phạm vi dữ liệu (khuyến nghị đầu tư, dự báo,
giá cổ phiếu) được trả lời là hệ thống không có thông tin đó, không đoán.

## 4. Trợ lý mở rộng (tùy chọn, cần Internet)
Mở mục **Cài đặt** ở thanh bên, bật «Trợ lý mở rộng (Gemini, cần Internet)», dán API key Gemini (tạo miễn phí ở
aistudio.google.com) rồi nhấn Enter, hoặc đặt biến môi trường `GEMINI_API_KEY` trước khi mở app.
«Ghi nhớ trên máy này» lưu key ở `%LOCALAPPDATA%\FinReport\gemini.json` (ngoài thư mục project). Mô hình không tự tính số:
nó gọi hàm của engine để lấy số, và mọi con số trong câu trả lời được đối chiếu với engine. Có số lạ, mất mạng, sai key hoặc hết
hạn mức thì trợ lý luật trả lời thay, kèm ghi chú lý do.
