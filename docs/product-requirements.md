# MoveTrace — Product Requirements

> Nhãn: `[CONFIRMED]` PO đã chốt · `[PROPOSED]` Developer đề xuất, chờ PO · `[TBD]` chưa quyết định.
> Cập nhật: 2026-12-09 (P1-A). Nguồn: quyết định PO P1-A + brief P0.

## 1. Tổng quan sản phẩm
MoveTrace là hệ thống phân tích cờ vua: nhận một vị trí, đề xuất nước đi tiếp theo tốt nhất và giải thích dựa trên bằng chứng phân tích. [CONFIRMED]

## 2. Mục tiêu sản phẩm
- Đề xuất nước đi tiếp theo tốt nhất cho một vị trí. [CONFIRMED]
- Giải thích trả lời câu hỏi: **"Tại sao nước đi được đề xuất lại là hay?"** [CONFIRMED]
- Nguyên tắc bất biến: LLM không được bịa nước đi, biến cờ, đánh giá hay đòn chiến thuật; mọi giải thích phải có căn cứ từ dữ liệu phân tích. [CONFIRMED]

## 3. Input Specification
| Mục | Nội dung | Trạng thái |
|---|---|---|
| Định dạng | Một chuỗi FEN | CONFIRMED |
| Số vị trí mỗi lần | Một vị trí | CONFIRMED |
| Kiểm tra hợp lệ cơ bản | Phải đảm bảo (FEN sai định dạng/vị trí không hợp lệ bị từ chối rõ ràng) | CONFIRMED (nguyên tắc); phạm vi chi tiết các kiểm tra: PROPOSED |
| Tham số khác (depth, MultiPV, ngôn ngữ…) | Chưa xác định | TBD |

## 4. Output Specification
| Mục | Nội dung | Trạng thái |
|---|---|---|
| Dạng kết quả | Văn bản | CONFIRMED |
| Thành phần | Nước đi đề xuất + giải thích "tại sao hay" | CONFIRMED |
| Độ dài / mức chi tiết | — | TBD |
| Format đầu ra của LLM | — | TBD |
| Xử lý lỗi (FEN không hợp lệ, vị trí kết thúc/không còn nước đi) | Thông báo lỗi dạng văn bản | PROPOSED |

## 5. Luồng sử dụng [CONFIRMED]
Người dùng nhập FEN → Hệ thống phân tích vị trí → Đề xuất nước đi tốt nhất → Giải thích tại sao nước đi đó hay → Trả kết quả dạng văn bản.

## 6. Phạm vi MVP
**Trong phạm vi [CONFIRMED]:** nhập 1 FEN; kiểm tra hợp lệ cơ bản; phân tích vị trí; đề xuất 1 nước đi tiếp theo tốt nhất; giải thích bằng văn bản.

**Định hướng giai đoạn sản phẩm [CONFIRMED]** (gọi là *Stage* để không nhầm với Phase trong roadmap CLAUDE.md):
- **Stage 1:** hệ thống chạy được từ FEN → nước đi đề xuất → giải thích ban đầu.
- **Stage 2:** nâng cao độ chính xác, cơ chế kiểm chứng, đánh giá chất lượng giải thích.
- Ánh xạ Stage ↔ Phase của roadmap: [PROPOSED] xem CLAUDE.md §E.

## 7. Ngoài phạm vi (MVP)
- Phân tích PGN hoặc toàn bộ ván cờ. [CONFIRMED]
- Phân tích nhiều vị trí cùng lúc. [CONFIRMED]
- Hệ thống benchmark (không thuộc nhiệm vụ P1-A). [CONFIRMED]
- Các chức năng khác chưa được PO nêu: không mặc định đưa vào MVP.

## 8. Yêu cầu phi chức năng
Chưa được PO xác nhận cụ thể → [TBD]. Đề xuất [PROPOSED] cần PO duyệt:
- Khả năng truy vết: mỗi khẳng định trong giải thích trỏ được về dữ liệu phân tích.
- Tính tất định của phần phân tích (cùng FEN + cấu hình → cùng dữ liệu).
- Ngưỡng thời gian phản hồi: chưa có số liệu → TBD.

## 9. Các vấn đề còn TBD
1. Đối tượng người dùng (newbie hay người chơi lâu năm).
2. Độ dài và mức chi tiết giải thích.
3. Format đầu ra của LLM.
4. Cách thiết kế engine phân tích thế cờ.
5. Tech stack và nhà cung cấp LLM.
6. Tiêu chí đánh giá độ chính xác toàn diện.
7. Ngôn ngữ của lời giải thích; tham số engine; giao diện (CLI/web/API); thời gian phản hồi.

## 10. Đề xuất của Developer [PROPOSED — chưa được phê duyệt]
1. **Rà soát kiến trúc 6 module cho MVP:**
   - M1 Stockfish Output, M2 Position Reconstructor, M6 Explanation: cần cho luồng MVP (M2 để có vị trí sau nước đi/PV làm bằng chứng).
   - M3 Position Delta Analyzer, M4 Tactical Detector: cần ở dạng tối thiểu, vì "tại sao hay" cần ít nhất vài bằng chứng (vd. bắt quân, chiếu, thay đổi đánh giá) ngoài điểm số engine. Mức tối thiểu cần PO/Phase 1 xác định.
   - M5 Variation Analyzer: có thể hoãn sang Stage 2; MVP chỉ cần PV chính (và có thể vài MultiPV).
   - Ràng buộc "LLM không bịa" nên được đưa vào MVP dưới dạng cơ chế tối thiểu: LLM chỉ nhận dữ liệu có cấu trúc từ module trước; kiểm chứng đầy đủ ở Stage 2.
   - Kiến trúc giữ nguyên là đề xuất; chưa thay đổi hay phê duyệt.
2. Ghi rõ trong tài liệu thiết kế (Phase 1 roadmap) schema dữ liệu bằng chứng trước khi viết code.
3. Chọn bộ FEN mẫu nhỏ để kiểm thử tay ở Stage 1 (chưa phải benchmark).
