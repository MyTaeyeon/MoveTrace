# CLAUDE.md — MoveTrace (bộ nhớ dự án cho Agent)

> Đọc file này TRƯỚC khi làm bất cứ việc gì. Phần quan trọng nhất: **§H Current Project State**.
> Quy ước nhãn: `[CONFIRMED]` đã xác nhận · `[PROPOSED]` đề xuất · `[TBD]` chưa quyết định.
> Nguồn thông tin hiện tại: brief P0 của PO (chưa có source code trong repo).

## A. Thông tin dự án
- **Tên:** MoveTrace
- **Mục tiêu sản phẩm:** Hệ thống phân tích cờ vua và giải thích nước đi dựa trên bằng chứng (Evidence-based Chess Analysis). [CONFIRMED]
- **Mục tiêu cốt lõi** [CONFIRMED]:
  1. Phân tích thế cờ hiện tại.
  2. Xác định nước đi tốt nhất.
  3. Tái dựng các vị trí trong từng biến cờ.
  4. Phân tích thay đổi đặc điểm thế cờ trước/sau nước đi.
  5. Nhận diện đòn chiến thuật.
  6. So sánh các biến cờ.
  7. Giải thích nước đi dựa trên bằng chứng phân tích.
- **Giai đoạn hiện tại:** Phase 0 (khởi tạo tài liệu).

## B. Yêu cầu sản phẩm
**Nguyên tắc bất biến [CONFIRMED]:** LLM KHÔNG được bịa nước đi, biến cờ, đánh giá hay đòn chiến thuật. Mọi lời giải thích phải có căn cứ từ dữ liệu phân tích đã kiểm chứng.

| Mục | Trạng thái | Nội dung |
|---|---|---|
| Chức năng dự kiến | CONFIRMED | Các mục tiêu cốt lõi ở §A |
| Input | TBD | Dự kiến là một thế cờ; định dạng (FEN? PGN? khác) chưa xác nhận |
| Output | TBD | Nước đi tốt nhất, biến cờ, đánh giá, đòn chiến thuật, lời giải thích; định dạng/UI chưa xác nhận |
| Yêu cầu chức năng cốt lõi | CONFIRMED | Gồm 7 mục tiêu §A; chi tiết hóa ở Phase 1 |

**Chưa quyết định [TBD]:** loại giao diện (web/CLI/API), người dùng mục tiêu, mức độ chi tiết giải thích, ngôn ngữ giải thích, cấu hình Stockfish (depth/MultiPV), tiêu chí đo "độ chính xác", cách kiểm chứng giải thích của LLM, nhà cung cấp LLM.

## C. Kiến trúc hệ thống
**[PROPOSED] — chưa phải thiết kế kỹ thuật được phê duyệt.** Chi tiết kỹ thuật chưa nêu = TBD. Trạng thái triển khai của cả 6 module: NOT STARTED.

| # | Module | Trách nhiệm | Input dự kiến | Output dự kiến | Phụ thuộc |
|---|---|---|---|---|---|
| 1 | Stockfish Output | Thu thập nước đi tốt nhất, MultiPV, PV, Evaluation | Thế cờ | Best move, các PV (MultiPV), evaluation | Stockfish (cách tích hợp TBD) |
| 2 | Position Reconstructor | Tái dựng từng vị trí trong các biến cờ | Thế cờ gốc + PV từ M1 | Chuỗi vị trí theo từng biến | M1 |
| 3 | Position Delta Analyzer | Phân tích thay đổi đặc điểm thế cờ trước/sau nước đi | Các vị trí từ M2 | Tập thay đổi đặc điểm (danh sách đặc điểm: TBD) | M2 |
| 4 | Tactical Detector | Nhận diện đòn chiến thuật | Vị trí/nước đi từ M2 (và có thể M3) | Danh sách đòn chiến thuật được phát hiện | M2 (M3: TBD) |
| 5 | Variation Analyzer | So sánh các biến cờ và hệ quả | Dữ liệu M1–M4 | So sánh biến cờ + hệ quả | M1, M2, M3, M4 |
| 6 | Evidence-based Explanation | LLM giải thích nước đi chỉ dựa trên dữ liệu/bằng chứng của các module trước | Bằng chứng đã kiểm chứng từ M1–M5 | Lời giải thích có dẫn chiếu bằng chứng | M1–M5, LLM (TBD) |

Luồng dự kiến: M1 → M2 → (M3, M4) → M5 → M6.

## D. Công nghệ sử dụng
Repo trống → không có gì được xác định. Không tự chọn công nghệ; cần PO quyết định.

| Hạng mục | Giá trị |
|---|---|
| Ngôn ngữ | TBD |
| Framework | TBD |
| Thư viện | TBD |
| Tích hợp Stockfish | TBD |
| Database | TBD |
| Infrastructure | TBD |
| Công cụ phát triển (build/test/lint) | TBD |
| LLM / nhà cung cấp | TBD |

## E. Roadmap
Roadmap ban đầu; có thể đề xuất điều chỉnh. Trạng thái: NOT STARTED / IN PROGRESS / BLOCKED / COMPLETED.

| Phase | Mục tiêu | Công việc | Bàn giao | Phụ thuộc | Nghiệm thu | Trạng thái |
|---|---|---|---|---|---|---|
| 0 | Khởi tạo dự án & tài liệu | Tạo CLAUDE.md | CLAUDE.md | — | File đủ mục §A–J; PO duyệt | IN PROGRESS (chờ PO duyệt) |
| 1 | Làm rõ yêu cầu & thiết kế kỹ thuật | Chốt input/output, chọn stack, thiết kế module & schema dữ liệu, tiêu chí chính xác | Tài liệu yêu cầu + thiết kế được duyệt; cập nhật §B/§D | P0 + quyết định PO | PO duyệt thiết kế; TBD §D được giải quyết | NOT STARTED |
| 2 | Tích hợp Stockfish, chuẩn hóa output | Chạy Stockfish, thu best move/MultiPV/PV/eval, định nghĩa schema chuẩn | Module 1 + schema + test | P1 | Output đúng schema trên bộ thế cờ mẫu; test qua | NOT STARTED |
| 3 | Position Reconstructor | Dựng lại vị trí theo từng nước của PV | Module 2 + test | P2 | Vị trí tái dựng khớp tham chiếu độc lập (bộ test) | NOT STARTED |
| 4 | Position Delta Analyzer | Xác định & tính thay đổi đặc điểm thế cờ | Module 3 + danh sách đặc điểm + test | P3, đặc điểm được chốt ở P1 | Delta đúng trên bộ test đã gán nhãn | NOT STARTED |
| 5 | Tactical Detector & Variation Analyzer | Phát hiện đòn chiến thuật; so sánh biến | Module 4, 5 + test | P3 (P4 nếu cần) | Độ chính xác đạt ngưỡng PO định (TBD) | NOT STARTED |
| 6 | Evidence-based Explanation | Prompt/LLM chỉ dùng bằng chứng; kiểm chứng chống bịa | Module 6 + cơ chế kiểm chứng + test | P2–P5, chọn LLM | Không có nước/biến/eval/đòn không có trong dữ liệu | NOT STARTED |
| 7 | Tích hợp, QA, đánh giá độ chính xác | Tích hợp end-to-end, QA, đo độ chính xác | Báo cáo QA + hệ thống tích hợp | P2–P6 | Đạt tiêu chí chính xác do PO chốt (TBD) | NOT STARTED |

## F. Decision Log
| ID | Ngày | Quyết định | Lý do | Phương án đã cân nhắc | Ảnh hưởng |
|---|---|---|---|---|---|
| D-001 | 2026-12-09 | Dùng CLAUDE.md ở thư mục gốc làm bộ nhớ dự án; nhiệm vụ P0 chỉ tạo tài liệu | Chỉ thị PO (brief P0) | — | Mọi Agent đọc/cập nhật file này |
| D-002 | 2026-12-09 | Nguyên tắc: LLM không bịa; giải thích phải dựa trên bằng chứng đã kiểm chứng | Chỉ thị PO | — | Ràng buộc thiết kế Module 6 |

Lưu ý: kiến trúc 6 module là **đề xuất**, chưa có quyết định phê duyệt → chưa ghi vào log như quyết định đã duyệt.

## G. Development Journal
| Ngày | Công việc | Thay đổi / file | Kiểm thử | Kết quả | Tồn đọng |
|---|---|---|---|---|---|
| 2026-12-09 | P0: kiểm tra repo, tạo CLAUDE.md | Thêm `CLAUDE.md` (repo trước đó trống, chưa có commit) | N/A (chỉ tài liệu) | Hoàn tất bản nháp, chờ PO duyệt | Xem §H |

## H. Current Project State
- **Giai đoạn:** Phase 0 — IN PROGRESS (chờ PO duyệt).
- **Milestone hiện tại:** M0 — CLAUDE.md khởi tạo.
- **Đã hoàn thành:** Kiểm tra repo (trống: không code, không tài liệu, không file hướng dẫn Agent); tạo CLAUDE.md.
- **Đang thực hiện:** Không có.
- **Bị chặn:** Phase 1 chờ quyết định PO (xem dưới).
- **Rủi ro đã biết:** (1) Chưa có công nghệ/stack nào → mọi thiết kế kỹ thuật chưa thể bắt đầu; (2) Chưa có tiêu chí "chính xác" để nghiệm thu; (3) Kiến trúc mới ở mức đề xuất; (4) Rủi ro LLM bịa nội dung — cần cơ chế kiểm chứng.
- **Cần PO quyết định:** ngôn ngữ/framework; cách tích hợp Stockfish (binary/thư viện/dịch vụ); định dạng input (FEN/PGN) và output; loại giao diện; nhà cung cấp LLM; database (có cần không); hạ tầng/triển khai; tiêu chí đo độ chính xác; phê duyệt/chỉnh sửa kiến trúc 6 module.
- **Việc tiếp theo đề xuất (cần PO duyệt trước khi làm):** Bắt đầu Phase 1 — thu thập quyết định PO ở trên, rồi viết tài liệu yêu cầu & thiết kế kỹ thuật (tách file riêng, ví dụ `docs/`).

## I. Agent Operating Instructions
1. Đọc CLAUDE.md trước khi làm việc.
2. Kiểm tra source code liên quan trước khi sửa.
3. Tuân thủ kiến trúc/quyết định đã được phê duyệt.
4. Không làm lại việc đã hoàn thành.
5. Không biến giả định thành yêu cầu chính thức; ghi giả định là `[PROPOSED]`/`[TBD]`.
6. Cập nhật roadmap (§E) khi trạng thái đổi.
7. Ghi quyết định kỹ thuật quan trọng vào §F.
8. Cập nhật §G sau mỗi nhiệm vụ đáng kể.
9. Cập nhật §H trước khi kết thúc nhiệm vụ.
10. Báo cáo: file đã đổi, kết quả kiểm thử, vấn đề tồn đọng.
- Tài liệu mâu thuẫn với source code → báo cáo + đề xuất cách xử lý; không tự sửa quyết định quan trọng.
- Không chuyển sang nhiệm vụ triển khai khi chưa có phê duyệt của PO.

## J. Nguyên tắc tiết kiệm token
Giữ file ngắn, có cấu trúc, không lặp nội dung, không dán source code. Việc đã xong chỉ tóm tắt. Tài liệu dài tách ra file riêng và chỉ link ở đây. Không đánh dấu hoàn thành nếu chưa có bằng chứng.
