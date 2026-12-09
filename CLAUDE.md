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
- **Giai đoạn hiện tại:** Phase 1 (làm rõ yêu cầu) — Phase 0 COMPLETED.
- **Tài liệu chi tiết:** `docs/product-requirements.md` (yêu cầu sản phẩm); `docs/technical-design.md` (đề xuất kỹ thuật P1-B, toàn bộ `[PROPOSED]`, chờ PO).

## B. Yêu cầu sản phẩm
**Nguyên tắc bất biến [CONFIRMED]:** LLM KHÔNG được bịa nước đi, biến cờ, đánh giá hay đòn chiến thuật. Mọi lời giải thích phải có căn cứ từ dữ liệu phân tích đã kiểm chứng.

Chi tiết: `docs/product-requirements.md`. Tóm tắt:

| Mục | Trạng thái | Nội dung |
|---|---|---|
| Input | CONFIRMED | Một chuỗi FEN; mỗi lần chỉ 1 vị trí; có kiểm tra hợp lệ cơ bản |
| Output | CONFIRMED | Văn bản: nước đi tiếp theo tốt nhất + giải thích "Tại sao nước đi này hay?" |
| Ngoài MVP | CONFIRMED | PGN, toàn bộ ván cờ, nhiều vị trí, benchmark |
| Stage 1 / Stage 2 | CONFIRMED | S1: chạy được FEN→nước đi→giải thích ban đầu. S2: độ chính xác, kiểm chứng, đánh giá chất lượng giải thích |

**TBD:** đối tượng người dùng (newbie/lâu năm); độ dài & mức chi tiết giải thích; format đầu ra LLM; thiết kế engine phân tích; tech stack & nhà cung cấp LLM; tiêu chí độ chính xác toàn diện; giao diện; ngôn ngữ giải thích; tham số Stockfish.

## C. Kiến trúc hệ thống
**[PROPOSED] — chưa phải thiết kế kỹ thuật được phê duyệt.** Rà soát MVP (P1-A) có ở `docs/product-requirements.md` §10: M5 có thể hoãn sang Stage 2; M3/M4 cần ở mức tối thiểu — chỉ là đề xuất, chờ PO. Chi tiết kỹ thuật chưa nêu = TBD. Trạng thái triển khai của cả 6 module: NOT STARTED. P1-B đề xuất đơn giản hóa (gộp M2+M3+M4 thành Evidence Builder, hoãn M5) — xem `docs/technical-design.md` §11; chờ PO.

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
Chưa có công nghệ nào được PO duyệt. Đề xuất P1-B (`[PROPOSED]`, chi tiết `docs/technical-design.md` §17): Python 3.12+, CLI + lõi thư viện, Stockfish binary (UCI) qua python-chess, Pydantic v2, interface `LLMProvider` (nhà cung cấp: PO chọn), pytest. Không tự chọn thay PO; mọi mục bên dưới vẫn TBD cho đến khi duyệt.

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
**[PROPOSED] ánh xạ:** Product Stage 1 (hệ thống chạy được) ≈ Phase 2–6 ở mức tối thiểu; Stage 2 (độ chính xác/kiểm chứng) ≈ Phase 7 + nâng cấp Phase 5–6. Roadmap Phase 0–7 chưa điều chỉnh; chờ PO.

| Phase | Mục tiêu | Công việc | Bàn giao | Phụ thuộc | Nghiệm thu | Trạng thái |
|---|---|---|---|---|---|---|
| 0 | Khởi tạo dự án & tài liệu | Tạo CLAUDE.md | CLAUDE.md | — | File đủ mục §A–J; PO duyệt | COMPLETED (PO chuyển sang P1-A) |
| 1 | Làm rõ yêu cầu & thiết kế kỹ thuật | Chốt input/output, chọn stack, thiết kế module & schema dữ liệu, tiêu chí chính xác | Tài liệu yêu cầu + thiết kế được duyệt; cập nhật §B/§D | P0 + quyết định PO | PO duyệt thiết kế; TBD §D được giải quyết | IN PROGRESS (P1-A xong: product requirements; P1-B xong: đề xuất kỹ thuật `docs/technical-design.md`, chờ PO duyệt) |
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
| D-003 | 2026-12-09 | Input là một chuỗi FEN | PO (P1-A) | — | Định dạng đầu vào MVP |
| D-004 | 2026-12-09 | Mỗi lần chỉ phân tích 1 vị trí; ngoài MVP: PGN/toàn ván | PO | — | Giới hạn phạm vi MVP |
| D-005 | 2026-12-09 | Hệ thống đề xuất nước đi tiếp theo tốt nhất | PO | — | Chức năng chính |
| D-006 | 2026-12-09 | Kết quả trả về dạng văn bản | PO | — | Đầu ra MVP |
| D-007 | 2026-12-09 | Giải thích tập trung trả lời "Tại sao nước đi được đề xuất lại hay?" | PO | — | Trọng tâm Module 6 |
| D-008 | 2026-12-09 | Stage 1: chạy được FEN→giải thích ban đầu; Stage 2: độ chính xác, kiểm chứng, đánh giá chất lượng; kiểm tra hợp lệ cơ bản luôn phải có | PO | — | Ưu tiên giai đoạn |

Lưu ý: kiến trúc 6 module là **đề xuất**, chưa có quyết định phê duyệt → chưa ghi vào log như quyết định đã duyệt.

## G. Development Journal
| Ngày | Công việc | Thay đổi / file | Kiểm thử | Kết quả | Tồn đọng |
|---|---|---|---|---|---|
| 2026-12-09 | P0: kiểm tra repo, tạo CLAUDE.md | Thêm `CLAUDE.md` (repo trống trước đó) | N/A (tài liệu) | Hoàn tất | — |
| 2026-12-09 | P1-A: product requirements | Thêm `docs/product-requirements.md`; cập nhật `CLAUDE.md` (§A,B,C,E,F,G,H); rà soát kiến trúc (chỉ đề xuất) | N/A (tài liệu; không đổi source code) | Hoàn tất, chờ PO duyệt | Các mục TBD ở §B |
| 2026-12-09 | P1-B: technical discovery & architecture proposal | Thêm `docs/technical-design.md` (18 mục: stack, Stockfish/UCI, schema bằng chứng, delta, tactics, kiến trúc, test, chi phí, câu hỏi PO); cập nhật `CLAUDE.md` (§A,C,D,E,G,H) | N/A (tài liệu; không code, không cài dependency, không chạy Stockfish/LLM) | Hoàn tất, chờ PO duyệt | Q-01…Q-16; giá LLM, version python-chess, GPL chưa xác minh |

## H. Current Project State
- **Giai đoạn:** Phase 1 — IN PROGRESS (làm rõ yêu cầu & thiết kế kỹ thuật). Phase 0 COMPLETED.
- **Milestone hiện tại:** M2 — Technical Design (P1-B xong: `docs/technical-design.md`, chờ PO duyệt). Phase 1 giữ IN PROGRESS đến khi PO duyệt.
- **Đã hoàn thành:** `docs/technical-design.md` (đề xuất, chưa duyệt); CLAUDE.md; `docs/product-requirements.md` (quyết định D-003…D-008); rà soát kiến trúc MVP (đề xuất).
- **Đang thực hiện:** Không có.
- **Bị chặn:** Phase 2 chờ PO duyệt thiết kế: stack, kiến trúc đơn giản hóa, nhà cung cấp LLM (Q-01…Q-16 trong technical-design §18).
- **Rủi ro đã biết:** (1) Chưa có tech stack; (2) Chưa có tiêu chí độ chính xác (Stage 2); (3) Kiến trúc mới ở mức đề xuất; (4) LLM có thể bịa nội dung — cần cơ chế kiểm chứng; (5) Chưa rõ đối tượng người dùng/format giải thích → khó chốt prompt/đầu ra.
- **Cần PO quyết định:** xem TBD ở §B; thêm: phê duyệt/chỉnh sửa kiến trúc 6 module theo đề xuất MVP; ánh xạ Stage↔Phase.
- **Việc tiếp theo đề xuất (cần PO duyệt):** PO review `docs/technical-design.md` và trả lời §18; sau đó khởi tạo repo + Phase 2 (Stockfish adapter + schema). Xác minh còn thiếu: giá/model LLM, version python-chess, GPL. Chưa có code nào trong repo.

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
