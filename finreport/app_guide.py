"""In-app user guide for the Q&A assistants (single source: the offline rule bot and the extended assistant both read it).

Each topic: (key, pattern matched on the normalised accent-free question, title, steps). Button and tab names are written
exactly as in the UI (Vietnamese), so update this file whenever the UI changes.
"""
from __future__ import annotations

TOPICS = [
    ("screens", r"(nhung|cac|may|bao nhieu) man hinh|app (co|gom) (nhung )?(gi|chuc nang)|chuc nang (cua )?(app|ung dung|he thong)|"
                r"tong quan (ve )?(app|ung dung)|su dung app|dung app (the nao|nhu the nao|ra sao)|huong dan su dung",
     "App có 7 màn hình (chọn ở thanh bên) và trợ lý trò chuyện",
     ["Trang chủ: giới thiệu sản phẩm, quy trình Calculate → Verify → Explain và các số liệu chính tính trên bộ dữ liệu đang mở.",
      "Tổng quan ngành: bản đồ mức cảnh báo 5 năm, số doanh nghiệp theo sức khỏe, bảng ưu tiên.",
      "Hồ sơ doanh nghiệp: lý do cảnh báo, chỉ số chính, tab Biểu đồ xu hướng và Tín hiệu & điểm rủi ro; bật «Hiện chi tiết kỹ thuật» "
      "có thêm tab Bảng 18 chỉ tiêu và Truy vết công thức.",
      "Trung tâm cảnh báo: danh sách cảnh báo theo hạng, bằng chứng, chấp nhận hoặc bác bỏ, nhật ký quyết định.",
      "What-if vốn lưu động: kéo DSO và số ngày tồn kho mục tiêu, xem tiền giải phóng, CFO và FCF.",
      "Kiểm chứng: đổi ngưỡng cảnh báo, sửa hoặc xóa số liệu đầu vào rồi chạy lại engine.",
      "KPI & xuất file: KPI chấm lại trên bộ dữ liệu, so với phương án đơn giản, bộ câu hỏi mẫu đối chiếu đáp án, "
      "tải các tệp CSV kết quả.",
      "Trợ lý trò chuyện: nút tròn hình trợ lý ở góc phải dưới, dùng được ở mọi màn hình.",
      "Năm tài chính chọn ở thanh bên và dùng chung cho mọi màn hình.",
      "Công tắc «Âm thanh» trong mục «Cài đặt» ở thanh bên bật/tắt tiếng khi chuyển màn hình, chuyển tab, gửi tin và khi trợ lý trả lời."]),
    ("threshold", r"(doi|thay doi|chinh|sua|thu) .{0,15}nguong|nguong .{0,20}(o dau|the nao|nhu the nao|ra sao)",
     "Đổi ngưỡng cảnh báo",
     ["Vào màn hình Kiểm chứng, tab «Đổi ngưỡng cảnh báo».",
      "Kéo thanh trượt của 10 ngưỡng chính; muốn đổi ngưỡng khác thì mở khối «Tất cả 34 ngưỡng».",
      "Bấm «Chạy lại engine với ngưỡng mới»: app hiện số doanh nghiệp-năm đổi kết quả, số cảnh báo, độ chính xác trên nhãn mẫu "
      "và bảng các dòng thay đổi.",
      "Bấm «Trả về ngưỡng gốc» để quay lại. Ngưỡng mới chỉ áp dụng trong phiên, không ghi đè cấu hình."]),
    ("edit", r"(sua|thay doi|nhap|xoa|bo trong|de trong) .{0,20}(so lieu|du lieu|gia tri|o\b)|du lieu (bi )?thieu|"
             r"tinh huong (moi|ngoai kich ban)",
     "Sửa hoặc xóa số liệu đầu vào",
     ["Vào màn hình Kiểm chứng, tab «Sửa số liệu đầu vào (tình huống ngoài kịch bản)».",
      "Chọn doanh nghiệp và năm.",
      "Bấm vào ô ở cột «Giá trị mới», gõ số rồi nhấn Enter; muốn giả lập dữ liệu thiếu thì chọn ô rồi nhấn Delete.",
      "Để nguyên ô «Tự giữ đẳng thức cơ bản» nếu muốn lợi nhuận gộp tự tính lại theo doanh thu và giá vốn.",
      "Bấm «Chạy lại engine với số liệu đã sửa». Ô bị xóa không được tự điền: Verify báo lỗi dòng đó và độ tin cậy bị hạ. "
      "Bộ dữ liệu gốc không bị thay đổi."]),
    ("export", r"(xuat|tai ve|tai xuong|download|luu) .{0,15}(file|tep|csv|ket qua|bao cao)|\btai (file|tep|csv)|file (nop|ket qua)|"
               r"tep nop|tep xuat|export",
     "Xuất tệp kết quả",
     ["Vào màn hình KPI & xuất file, khung «Xuất file theo template».",
      "«Kết quả phân tích» → alerts_output.csv; «Câu trả lời hỏi đáp» → qa_answers.csv; "
      "«Nhật ký kiểm chứng» → audit_trail.csv.",
      "Nhật ký quyết định chấp nhận/bác bỏ tải ở Trung tâm cảnh báo: «Tải nhật ký quyết định (.csv)»."]),
    ("whatif", r"(dung|su dung|cach) .{0,10}what ?if|what ?if .{0,20}(the nao|nhu the nao|ra sao|o dau|lam gi)|mo phong .{0,10}(o dau|the nao)",
     "Dùng màn hình What-if vốn lưu động",
     ["Chọn doanh nghiệp và năm.",
      "Kéo thanh DSO mục tiêu và số ngày tồn kho mục tiêu (cuối kỳ).",
      "Nút «Về trung vị ngành» đặt cả hai về trung vị ngành; nút «Hiện tại» trả về số thực tế.",
      "App hiện tiền giải phóng, CFO và FCF sau điều chỉnh, kèm mặt cong 3D. Giả định: doanh thu, giá vốn, đầu tư giữ nguyên; "
      "đây là tác động một lần trong năm.",
      "Có thể hỏi trợ lý bằng lời: “Nếu C012 giảm DSO xuống 60 ngày thì sao?”."]),
    ("alerts", r"(chap nhan|bac bo|duyet|xu ly) .{0,10}canh bao|nhat ky quyet dinh|trung tam canh bao .{0,15}(the nao|lam gi|dung)",
     "Xử lý cảnh báo ở Trung tâm cảnh báo",
     ["Chọn mức tối thiểu và chọn doanh nghiệp (ô chọn hoặc bấm vào dòng trong bảng).",
      "Đọc nhận xét, dòng kết quả kiểm chứng (chế độ kỹ thuật: 3 bước Calculate/Verify/Explain) và ô bằng chứng kèm giá trị.",
      "Bấm «Chấp nhận cảnh báo» hoặc «Bác bỏ»; bác bỏ bắt buộc ghi lý do. Có thể ghi tên người phân tích.",
      "Quyết định được ghi vào nhật ký; «Lưu trữ nhật ký, bắt đầu phiên mới» cất nhật ký cũ (không xóa)."]),
    ("trace", r"truy vet|(xem|kiem tra) .{0,10}cong thuc|so (nay|do) (o dau ra|tu dau)|(lay|tinh) tu (o|truong) nao",
     "Truy vết một con số",
     ["Bật «Hiện chi tiết kỹ thuật» trong mục «Cài đặt» ở thanh bên, rồi vào Hồ sơ doanh nghiệp, tab «Truy vết công thức».",
      "Chọn chỉ tiêu: app hiện ô dữ liệu gốc → công thức → kết quả, và đối chiếu với metrics mẫu nếu có.",
      "Ở Trung tâm cảnh báo, mỗi cảnh báo có bảng ô bằng chứng (mở khối «Bằng chứng: … ô dữ liệu gốc»; chế độ kỹ thuật hiện thêm "
      "tệp và tên trường gốc).",
      "Chế độ kỹ thuật còn hiện chi tiết Verify và number-guard."]),
    ("company", r"(chon|doi|thay) .{0,10}(doanh nghiep|cong ty|nam)|(xem|mo) ho so",
     "Chọn doanh nghiệp và năm",
     ["Năm tài chính: ô «Năm tài chính» ở thanh bên, dùng chung cho mọi màn hình.",
      "Doanh nghiệp: ô chọn ở đầu Hồ sơ, Trung tâm cảnh báo, What-if và Kiểm chứng; chọn ở một nơi thì các nơi khác đi theo.",
      "Ở Tổng quan ngành, chọn một dòng rồi bấm «Mở hồ sơ …» hoặc «Xem cảnh báo …»."]),
    ("tech", r"chi tiet ky thuat|che do ky thuat|an hien .{0,10}(ma|ky thuat)|ma kich ban",
     "Công tắc «Hiện chi tiết kỹ thuật»",
     ["Nằm trong mục «Cài đặt» ở thanh bên, mặc định tắt: giao diện tối giản, chỉ giữ kết quả chính, chú thích ngắn, tín hiệu đang bật dạng thẻ màu.",
      "Bật lên để hiện đầy đủ: mã kịch bản, tên trường gốc, 3 bước Calculate/Verify/Explain, number-guard, độ tin cậy, "
      "bảng 18 chỉ tiêu, truy vết công thức, đủ 17 tín hiệu kèm điều kiện, bảng so sánh và kiểm tra toàn vẹn dữ liệu; "
      "dùng khi cần giải thích «làm sao biết số đúng»."]),
    ("datapack", r"(tai|nap|doi|chon|dung) .{0,10}data ?pack|du lieu (khac|moi)|(tai len|upload) .{0,10}(zip|du lieu)",
     "Dùng bộ dữ liệu khác",
     ["Mở mục «Nguồn dữ liệu» ở thanh bên.",
      "Chọn nhập đường dẫn thư mục chứa data/, hoặc tải lên tệp .zip.",
      "App kiểm tra cấu trúc (thiếu cột, thiếu doanh nghiệp) và báo rõ trước khi chạy; mọi số được tính lại trên dữ liệu mới."]),
    ("chat", r"(hoi|dung) (tro ly|chatbot) (the nao|nhu the nao|ra sao)|cach (hoi|dung) (tro ly|chatbot)|tro ly mo rong",
     "Hỏi trợ lý",
     ["Bấm nút tròn hình trợ lý ở góc phải dưới (có ở mọi màn hình) để mở khung trò chuyện; bấm lần nữa hoặc nút «–» để thu nhỏ.",
      "Kéo nút tròn hoặc đầu khung để di chuyển; kéo góc trên trái để đổi cỡ; nút ⤢ hoặc nhấp đúp đầu khung để phóng to.",
      "Gõ câu hỏi tiếng Việt vào ô chat cuối khung, hoặc bấm nút gợi ý; ghi được mã (C001), tên (Tân Khải) hoặc mã chứng khoán.",
      "Hỏi nối tiếp được: “còn năm 2023?”, “so với C001?”, “vì sao?”. Nút «Cuộc trò chuyện mới» xóa lịch sử.",
      "Trợ lý mở rộng (công tắc trong mục «Cài đặt» ở thanh bên, cần Internet và API key Gemini) dùng mô hình Gemini để hiểu câu hỏi khó; số liệu vẫn lấy "
      "từ engine và được đối chiếu trước khi hiển thị. Tắt hoặc mất mạng thì trợ lý luật offline trả lời."]),
]


def as_text() -> str:
    """The whole guide as plain text (added to the extended assistant's system prompt)."""
    out = []
    for _, _, title, steps in TOPICS:
        out.append(f"## {title}\n" + "\n".join(f"- {s}" for s in steps))
    return "\n\n".join(out)
