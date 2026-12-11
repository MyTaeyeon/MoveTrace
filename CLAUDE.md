# CLAUDE.md — MoveTrace (bộ nhớ dự án cho Agent)

> Đọc file này TRƯỚC khi làm bất cứ việc gì. Phần quan trọng nhất: **§H Current Project State**.
> Quy ước nhãn: `[CONFIRMED]` đã xác nhận · `[PROPOSED]` đề xuất · `[TBD]` chưa quyết định.
> Nguồn thông tin hiện tại: brief P0, `docs/product-requirements.md` (P1-A), `docs/technical-design.md` (P1-B, PO đã duyệt có điều chỉnh) và brief Phase 2. Git: làm việc trực tiếp trên `master` (PO cho phép commit/push thẳng, không PR, không branch mới).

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
- **Giai đoạn hiện tại:** Web UI ảnh → FEN bằng `chessimg2pos` (D-037): READY FOR QA — CHESSIMG2POS INTEGRATION. Phase 5 (Evidence-based Explanation) — code + test xong, READY FOR QA, chờ QA độc lập/PO. Phase 4 đã được PO tiến hành sang Phase 5 (chưa ghi nhận acceptance chính thức trong repo). Phase 3 Hardening: QA PASS (4df9d63), PO chấp nhận. Phase 2 code đã xong, chờ PO nghiệm thu; Phase 0, 1 COMPLETED.
- **Tài liệu chi tiết:** `docs/product-requirements.md` (yêu cầu sản phẩm); `docs/technical-design.md` (thiết kế kỹ thuật P1-B, PO đã duyệt kèm điều chỉnh trong brief Phase 2; mục nào chưa được nhắc đến vẫn `[PROPOSED]`). `README.md`: cài đặt/chạy.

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
**[CONFIRMED] luồng Input Validator → Engine Adapter → Evidence Builder → Explanation Service (PO duyệt, Phase 2).** Rà soát MVP (P1-A) có ở `docs/product-requirements.md` §10: M5 có thể hoãn sang Stage 2; M3/M4 cần ở mức tối thiểu — chỉ là đề xuất, chờ PO. Chi tiết kỹ thuật chưa nêu = TBD. Đã duyệt: gộp M2+M3+M4 thành Evidence Builder, hoãn M5 (`docs/technical-design.md` §11). Thực tế: Validator, Engine Adapter, Evidence Builder (tái dựng PV) đã code (Phase 2); Position Delta Analyzer (`movetrace/delta.py`, chỉ nước đầu PV #1) đã code (Phase 3, PO nghiệm thu); Position Feature Analyzer (`movetrace/features.py`, `feature_schema.py`, Phase 4); Explanation pipeline Candidate→Evidence→Claim→Explanation (`explain_schema.py`, `explain_sources.py`, `claims.py`, `claim_validator.py`, `narrator.py`, Phase 5, template deterministic, chờ QA); Web UI ảnh→FEN dùng `chessimg2pos` (`ui/recognition.py`, D-037, chờ QA); Tactical Detector/LLM/M5: NOT STARTED.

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
PO duyệt (Phase 2) [CONFIRMED]: Python 3.12+, Stockfish binary qua UCI, python-chess, Pydantic v2, pytest, CLI + lõi library (argparse được phép), không frontend/DB/API server. Chi tiết: `docs/technical-design.md` §17.

| Hạng mục | Giá trị |
|---|---|
| Ngôn ngữ | Python 3.12+ (môi trường dev: 3.13) [CONFIRMED] |
| Framework | CLI bằng `argparse`, lõi là library [CONFIRMED]; `argparse` do Dev chọn |
| Thư viện | python-chess (gói PyPI tên `chess`, đã dùng 1.11.2, ghim `>=1.11,<2`), Pydantic v2 (2.14), pytest (9); extra `[vision]` (chỉ UI): Pillow, `chessimg2pos==0.2.1` (MIT, ONNX Runtime, không PyTorch) [CONFIRMED PO] |
| Tích hợp Stockfish | Binary + UCI qua `chess.engine`; môi trường dev dùng Stockfish 16 (apt) — chưa thử SF19 |
| Database | Không dùng [CONFIRMED] |
| Infrastructure | Chạy local [CONFIRMED] |
| Công cụ phát triển | pytest, setuptools (`pyproject.toml`); lint/format: TBD |
| LLM / nhà cung cấp | TBD (nhiệm vụ sau) |

## E. Roadmap
Roadmap ban đầu; có thể đề xuất điều chỉnh. Trạng thái: NOT STARTED / IN PROGRESS / BLOCKED / COMPLETED.
**[PROPOSED] ánh xạ:** Product Stage 1 (hệ thống chạy được) ≈ Phase 2–6 ở mức tối thiểu; Stage 2 (độ chính xác/kiểm chứng) ≈ Phase 7 + nâng cấp Phase 5–6. Roadmap Phase 0–7 chưa điều chỉnh; chờ PO.

| Phase | Mục tiêu | Công việc | Bàn giao | Phụ thuộc | Nghiệm thu | Trạng thái |
|---|---|---|---|---|---|---|
| 0 | Khởi tạo dự án & tài liệu | Tạo CLAUDE.md | CLAUDE.md | — | File đủ mục §A–J; PO duyệt | COMPLETED (PO chuyển sang P1-A) |
| 1 | Làm rõ yêu cầu & thiết kế kỹ thuật | Chốt input/output, chọn stack, thiết kế module & schema dữ liệu, tiêu chí chính xác | Tài liệu yêu cầu + thiết kế được duyệt; cập nhật §B/§D | P0 + quyết định PO | PO duyệt thiết kế; TBD §D được giải quyết | COMPLETED (PO duyệt P1-A, P1-B ở brief Phase 2) |
| 2 | Tích hợp Stockfish, chuẩn hóa output | Chạy Stockfish, thu best move/MultiPV/PV/eval, định nghĩa schema chuẩn | Module 1 + schema + test | P1 | Output đúng schema trên bộ thế cờ mẫu; test qua | IN PROGRESS — code + 37 unit + 4 integration test đạt, chờ PO nghiệm thu (xem §H) |
| 3 | Position Delta Analyzer (theo brief PO Phase 3; phần tái dựng PV đã làm ở Phase 2) | Delta trước/sau nước đầu PV #1: chuyển động, bắt quân, promotion, nhập thành, en passant, material, trạng thái position | `movetrace/delta.py` + schema `deltas` + test | P2 | Event khớp position thực tế; test đạt; không có kết luận chiến thuật | Chức năng: PO đã nghiệm thu. Hardening (siết schema QA-3-001/002, tái dựng delta QA-H-001…005): READY FOR QA lần 2, chờ QA độc lập/PO |
| 4 | Position Feature Analyzer: Feature Snapshot/Delta (material, mobility, attack/defense map, piece activity, pawn structure, king safety) cho nước đầu best line | `features.py`, `feature_schema.py`, `--features`, test, README | Snapshot/Delta/Report + test | P3 | Feature đúng định nghĩa, delta tính từ snapshot, không đổi output cũ; QA độc lập + PO | READY FOR QA |
| 5 | Evidence-based Explanation (Claim/Validator/Narrator template; chưa LLM) | `explain_*.py`, `claims.py`, `claim_validator.py`, `narrator.py`, `--explain`, test, README | Bundle + Explanation tiếng Việt + test | P3, P4 | Claim chỉ từ Evidence đã kiểm; không đổi output cũ; QA độc lập + PO | READY FOR QA |
| 6a | Tactical Detector & Variation Analyzer | Phát hiện đòn chiến thuật; so sánh biến | Module 4, 5 + test | P3 (P4 nếu cần) | Độ chính xác đạt ngưỡng PO định (TBD) | NOT STARTED |
| 6b | LLM Narrator (nếu PO duyệt provider) | Prompt/LLM chỉ dùng bằng chứng; kiểm chứng chống bịa | Module 6 + cơ chế kiểm chứng + test | P2–P5, chọn LLM | Không có nước/biến/eval/đòn không có trong dữ liệu | NOT STARTED |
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

| D-009 | 2026-12-09 | PO duyệt `docs/product-requirements.md` và `docs/technical-design.md` (theo điều chỉnh trong brief Phase 2); cho phép bắt đầu Phase 2 | PO (brief Phase 2) | — | Phase 1 xong |
| D-010 | 2026-12-09 | Stack: Python 3.12+, Stockfish binary/UCI, python-chess, Pydantic v2, pytest, CLI + library, không frontend/DB/API server | PO | Xem technical-design §3–6, §16 | Chốt §D |
| D-011 | 2026-12-09 | Luồng Validator → Engine Adapter → Evidence Builder (gộp M2+M3+M4) → Explanation Service; hoãn M5 sang Stage 2 | PO | 6 module độc lập | Chốt §C |
| D-012 | 2026-12-09 | Git: làm trực tiếp trên `master`, commit/push thẳng, không PR/branch mới (dự án cá nhân) | PO | — | Quy trình |
| D-013 | 2026-12-09 | *[Mặc định Dev, không phải quyết định PO]* Mặc định engine: depth 16, MultiPV 1, Threads 1, Hash 64MB, timeout 60s; binary tìm theo `--engine` → `$MOVETRACE_STOCKFISH` → PATH → `/usr/games` | Dev, theo gợi ý brief (Threads=1, MultiPV=1) | depth 18–20 | Đổi được bằng cấu hình |
| D-014 | 2026-12-09 | *[Mặc định Dev]* Timeout cứng bằng watchdog đóng engine (python-chess không áp timeout cho `analyse`, đã kiểm thực nghiệm); timeout là lỗi, không trả kết quả dở dang | Dev | `Limit(time=…)` | Rõ ràng, không rò process |
| D-015 | 2026-12-09 | *[Mặc định Dev]* Dùng gói PyPI `chess` (`python-chess` chỉ là gói chuyển tiếp 1.999), ghim `<2` vì 2.0.0 chưa kiểm | Dev | `chess` 2.0.0 | Tránh vỡ API |
| D-016 | 2026-12-09 | *[Mặc định Dev]* Schema `0.1-proposed`: input/meta/candidates/steps (dữ kiện luật cờ: bắt quân, chiếu, chiếu hết)/limitations; chưa có delta/tactics/claims | Dev, theo brief | — | Mở rộng bằng trường mới |
| D-017 | 2026-12-09 | Phase 3 chỉ phân tích nước đầu tiên của PV #1 (không các nước sau, không PV #2+, không sinh biến mới) | PO (brief Phase 3) | — | Product scope; muốn đổi phải báo PO |
| D-018 | 2026-12-09 | Evidence Package lưu các evidence record chi tiết theo từng sự kiện (một nước có thể nhiều record), không chỉ bản tổng hợp; không trùng record cho cùng một thay đổi | PO | — | Thiết kế `deltas` |
| D-019 | 2026-12-09 | *[Mặc định Dev]* Mỗi nước: đúng 1 event chuyển động (`piece_move`\|`promotion`\|`castling`) + tối đa 1 event bắt quân (`capture`\|`en_passant`). Nhập thành là 1 event cho vua+xe; phong cấp không kèm `piece_move`; en passant = `piece_move` của tốt + `en_passant` (không có thêm `capture`); bắt-phong cấp = `promotion` + `capture` | Dev: tránh trùng record, mỗi sự kiện đúng một nơi | `capture` kèm cờ `is_en_passant`; `piece_move` cho cả nhập thành/phong cấp | Người dùng JSON phải kiểm cả 2 loại bắt quân |
| D-020 | 2026-12-09 | *[Mặc định Dev]* `material_change` chỉ liệt kê loại quân có đổi, kèm `derived_from` (id capture/en_passant/promotion) và tổng quân trước/sau mỗi màu → rõ đây là dữ liệu tổng hợp, không phải sự kiện độc lập | Dev, theo yêu cầu 4.6 | Bỏ material, chỉ để capture/promotion | Không đếm bắt quân hai lần |
| D-021 | 2026-12-09 | *[Mặc định Dev]* `state_change`: mỗi trường đổi một record; trường không đổi không có record. Ô en passant theo ngữ nghĩa FEN của python-chess (chỉ khi có bắt tốt hợp lệ) để khớp `fen_after` | Dev | Dùng `board.ep_square` thô | `side_to_move` luôn có record |
| D-022 | 2026-12-09 | *[Mặc định Dev]* ID delta = `<step_id>.<loại>` (vd `L1.S1.capture`, `L1.S1.state.halfmove_clock`); source=`rules`, confidence=`exact` được ép bằng kiểu Literal | Dev | ID số thứ tự | ID ổn định, đọc được |
| D-023 | 2026-12-09 | **PO đã chấp nhận (ở trạng thái proposed):** `schema_version` Phase 2 = `0.1-proposed`, Phase 3 = `0.2-proposed`, giữ hậu tố `-proposed`. Chỉ hỗ trợ 2 version này. Tương thích MỘT CHIỀU: schema mới đọc được package cũ; consumer schema cũ có thể không đọc được package mới vì có `deltas`; không làm migration/tương thích hai chiều. *[Chi tiết Dev]* `deltas` mặc định rỗng; `all_evidence()` giữ nguyên hành vi Phase 2, thêm `all_records()` | PO + Dev | Đổi nghĩa `all_evidence()` (làm vỡ test Phase 2) | Không phá Phase 2 |
| D-024 | 2026-12-09 | *[Mặc định Dev]* Delta Analyzer xác minh nước hợp lệ và đối chiếu quân tại ô đến/ô bị bắt với position sau; lỗi → `DeltaAnalysisError`, không tạo delta giả. CLI text giữ nguyên như Phase 2 (delta chỉ trong JSON) | Dev | — | Fail rõ ràng |
| D-025 | 2026-12-10 | *[Mặc định Dev, hardening QA-3-001/002]* (a) `schema_version` chỉ nhận `0.1-proposed`/`0.2-proposed` (validator `before`, thông báo nêu rõ version không hỗ trợ; không tự nâng version khi đọc); (b) delta chỉ được tham chiếu step đầu của best line theo `best_line_id` (không hardcode `L1.S1`) và phải khớp UCI/SAN/màu/ô/loại quân với step; (c) package `0.1-proposed` không được có `deltas` (để phân biệt version). Không đổi cấu trúc dữ liệu công khai, builder hay cách chọn best move | Dev, theo yêu cầu PO | Chỉ kiểm `step_ref` tồn tại (cũ) | Package mâu thuẫn bị Pydantic từ chối |
| D-026 | 2026-12-10 | *[Mặc định Dev, QA-H-001…005]* Khi `deltas` không rỗng, schema tái dựng delta kỳ vọng từ `input.fen` + nước đầu best line bằng `analyze_move_delta` (import cục bộ, không có bộ luật thứ hai) và so TOÀN BỘ (id, event_type, mọi trường; thiếu/thừa/trùng/sai đều reject) + kiểm `fen_after` của step. Giữ nguyên bộ kiểm step-based của D-025 (thông báo cụ thể). `deltas` rỗng vẫn hợp lệ. Không đổi cấu trúc public schema, builder, version (D-023, D-025c giữ nguyên) | Dev, theo yêu cầu PO (ưu tiên phương án tái dựng) | Kiểm từng trường (QA-H-002/003/004) và ghi H-005 là giới hạn | Hết trường delta chưa được bảo vệ |
| D-027 | 2026-12-10 | Backlog (không làm đợt này): QA-H-006 `validate_assignment` — sửa object sau khi tạo vẫn bypass validator | PO | — | Ghi nhận giới hạn |
| D-028 | 2026-12-10 | **PO (brief Phase 4):** chỉ feature rule-based có định nghĩa rõ; không heuristic score, không LLM, không kết luận tốt/xấu từ feature; chỉ nước đầu best line; làm trên `master` | PO | — | Phạm vi Phase 4 |
| D-029 | 2026-12-10 | *[Mặc định Dev]* Feature KHÔNG vào `EvidencePackage` (giữ `0.2-proposed`, Phase 3 nguyên vẹn): module `features.py`/`feature_schema.py`, output mode tùy chọn `--features` (`MoveTraceOutput` = evidence_package + feature_report, version `0.1-proposed`). Không có `--features` thì CLI text/JSON giống hệt Phase 3 | Dev: tránh đổi public schema khi chưa hỏi PO; bảo toàn validation Phase 3 | Bump `0.3-proposed` + trường `features` | Muốn gộp vào EvidencePackage cần PO duyệt |
| D-030 | 2026-12-10 | *[Mặc định Dev]* Định nghĩa feature (README): mobility = legal moves, bên không đến lượt tính giả định (đổi lượt, bỏ ep) có `basis`; attack = `python-chess attacks` (pseudo, không x-ray, bỏ ghim); defense = ô quân cùng màu (kể cả vua) × số quân khác cùng màu tấn công; activity chỉ dữ kiện + `on_standard_initial_square` (hình học, không lịch sử); pawn: passed/isolated/doubled/connected(=phalanx∪supported∪defending); king: zone 3×3, attackers, attacked zone squares, legal escape (không nhập thành). Material P1 N3 B3 R5 Q9. Số nguyên/tập ô, không float | Dev, theo brief Phase 4 | Xem README | Đổi định nghĩa = đổi `definitions_version` |
| D-031 | 2026-12-10 | *[Mặc định Dev]* `FeatureReport` tái tính snapshot + delta từ `before.fen` + `move_uci` khi tạo/đọc (như D-026); delta chỉ cho feature có đổi, ba kiểu scalar/set/mapping, id `FD.<màu>.<feature>`; feature không tính được → `status:"unavailable"`/None | Dev | Chỉ kiểm cấu trúc | Hết delta giả/sửa tay |
| D-032 | 2026-12-10 | **PO duyệt Technical Design v3 Phase 5:** Candidate→Evidence→Claim→Explanation; Evidence payload = bản ghi nguồn nguyên văn; Claim chỉ tham chiếu (`claim_id`, `candidate_id`, `claim_type`, `temporal`, `evidence_refs`); temporal context bắt buộc; `validate_bundle` chỉ bất biến chung; category chỉ fact/engine_evaluation/limitation; narrator template, chưa LLM; `--explain` + envelope `output_version "0.2-proposed"`; không đổi EvidencePackage/FeatureReport | PO | v1/v2 (validator theo loại Claim) | Phạm vi Phase 5 |
| D-033 | 2026-12-10 | *[Mặc định Dev]* `evidence_type` = tên tự nhiên của nguồn (event_type delta P3, `feature` delta P4, `move_made`, `engine.eval/depth`, `limitation.<khoá>`); `claim_type` = `evidence_type` của evidence chính; `category` suy từ `source`; `applies_to` suy từ loại nguồn (`build_source_index`, nơi duy nhất biết cấu trúc nguồn). Câu giới hạn là hằng số hợp đồng (`source: contract`). ID dạng `E:<cid>:<source_ref>`, `C:<cid>:<source_ref>`, `S:<cid>:<n>`. `piece_activity` chỉ cho bên vừa đi | Dev, theo v3 | Bảng claim_type→evidence_type | Thêm loại mới không phải sửa validator |
| D-034 | 2026-12-10 | *[Mặc định Dev]* `check_narration` (độc lập provider) cấm số/ô/SAN ngoài Evidence được trích và danh sách từ khoá motif/nhân quả/đánh giá; `explain()` ném `NarrationError` nếu vi phạm | Dev | Chỉ kiểm bằng test | Chặn nội dung không có căn cứ kể cả khi thay bằng LLM sau này |
| D-035 | 2026-12-10 | **PO (brief Web UI):** cho phép bắt đầu web UI local (stdlib `http.server`, bind `127.0.0.1`, HTML/JS thuần, entry `movetrace-ui`), nhập ảnh bằng Ctrl+V + kéo thả; PO chấp nhận QA M0 synthetic-only, M0 vẫn PARTIAL/BLOCKED ON PO DATA (không phải Go). *[Mặc định Dev]* `POST /api/image` chỉ xác minh/giải mã ảnh bằng Pillow (extra `[vision]`), không lưu ảnh, trả `recognition.status="not_run"`; giới hạn 10 MB / 25M px; PNG/JPEG/WebP/BMP/GIF; một ảnh mỗi lần; kiểm Host/Origin/Sec-Fetch-Site; chưa tích hợp M0, không FEN, không gọi pipeline | PO + Dev | Streamlit/Tkinter | Không đổi `movetrace/` lõi, CLI, schema |
| D-036 | 2026-12-11 | **PO:** gỡ phần Screenshot → FEN vì quy trình hiệu chuẩn quá thủ công; revert `09465d0`, `e016197`, `fa6a566` về trạng thái `e87f3dc`. Web UI chỉ còn nhập/xem trước ảnh; spike M0 giữ nguyên | PO | Sửa lỗi nhận diện M0 | Cách nhận diện thay thế: TBD |
| D-037 | 2026-12-11 | **PO:** tích hợp thư viện ngoài `mdicio/chessimg2pos` (MIT, ghim `==0.2.1`, ONNX, `predict_fen(..., output_type="full", legality=False)`) thay cho thuật toán screenshot→FEN nội bộ (M0); bỏ M0 khỏi production path, giữ spike. Metadata mặc định w/KQkq/-/0/1 là giả định. *[Mặc định Dev]* Adapter `ui/recognition.py` (nơi duy nhất import upstream; ModelManager tải/nạp model một lần ở lần nhận diện đầu, import có khóa); cảnh báo khi confidence < 0.97, orientation_confidence < 0.90 (không chọn sẵn hướng), vua ≠ 1, tốt hàng biên, quá nhiều quân, bàn trống; `no_board` theo hình học 4 góc; FEN chỉ khi người dùng xác nhận đã đối chiếu bàn cờ + xác nhận/nhập cả 5 trường metadata; `CHESSIMG2POS_V2_WEIGHTS` chỉ nhận thư mục ONNX | PO + Dev | Tiếp tục M0 | Không đổi lõi/CLI/schema; độ chính xác trên ảnh thật chưa xác nhận |

## G. Development Journal
| Ngày | Công việc | Thay đổi / file | Kiểm thử | Kết quả | Tồn đọng |
|---|---|---|---|---|---|
| 2026-12-09 | P0: kiểm tra repo, tạo CLAUDE.md | Thêm `CLAUDE.md` (repo trống trước đó) | N/A (tài liệu) | Hoàn tất | — |
| 2026-12-09 | P1-A: product requirements | Thêm `docs/product-requirements.md`; cập nhật `CLAUDE.md` (§A,B,C,E,F,G,H); rà soát kiến trúc (chỉ đề xuất) | N/A (tài liệu; không đổi source code) | Hoàn tất, chờ PO duyệt | Các mục TBD ở §B |
| 2026-12-09 | P1-B: technical discovery & architecture proposal | Thêm `docs/technical-design.md` (18 mục: stack, Stockfish/UCI, schema bằng chứng, delta, tactics, kiến trúc, test, chi phí, câu hỏi PO); cập nhật `CLAUDE.md` (§A,C,D,E,G,H) | N/A (tài liệu; không code, không cài dependency, không chạy Stockfish/LLM) | Hoàn tất, chờ PO duyệt | Q-01…Q-16; giá LLM, version python-chess, GPL chưa xác minh |
| 2026-12-09 | Phase 2: Stockfish adapter & Evidence schema | Thêm `pyproject.toml`, `README.md`, `.gitignore`, `movetrace/{errors,validator,engine,schema,evidence,app,cli}.py`, `tests/*`; cập nhật CLAUDE.md | `pytest`: 37 passed (không cần Stockfish); `pytest -m integration`: 4 passed với Stockfish 16 thật (best move hợp lệ, PV tái dựng, mate-in-1, MultiPV=3, không rò process); CLI chạy thật; timeout thật (depth 60, 2s) báo lỗi, không rò process; cài sạch trong venv mới theo README OK | Code đạt tiêu chí kỹ thuật, chờ PO nghiệm thu | Chưa thử Stockfish 19; chưa có delta/tactics/LLM |
| 2026-12-09 | Phase 3: Position Delta Analyzer | Thêm `movetrace/delta.py`, `tests/test_delta.py`, `tests/test_delta_pipeline.py`; sửa `movetrace/schema.py` (delta events, `deltas`, `all_records`, version 0.2), `movetrace/evidence.py` (gọi delta cho nước đầu PV #1, cập nhật `limitations`), `tests/test_integration.py` (+2), `README.md`, `CLAUDE.md` | `pytest`: 76 passed (37 test Phase 2 chạy lại không sửa + 39 mới); `pytest -m integration`: 6 passed (4 Phase 2 + 2 mới, Stockfish 16 thật); CLI thật in `deltas` đúng cho Qxf7# | Code + test + README xong, chờ PO nghiệm thu | Chưa có delta đặc điểm thế cờ/Tactical Detector; chỉ nước đầu PV #1 theo PO |
| 2026-12-10 | Phase 3 Hardening: QA-3-001, QA-3-002 | Sửa `movetrace/schema.py` (validator version + delta/step, docstring), `README.md`, `CLAUDE.md`; thêm `tests/test_schema_hardening.py` | `pytest`: 115 passed (76 cũ giữ nguyên + 39 mới); `pytest -m integration`: 6 passed; test mới fail trên schema cũ (29/39) và pass trên schema mới; CLI/best move/số delta không đổi | READY FOR QA, chờ PO xác nhận | Không chạy lại fuzz (không đổi logic Delta Analyzer) |
| 2026-12-10 | Hardening lần 2: QA-H-001…005 | Sửa `movetrace/schema.py` (`_check_deltas_match_reconstruction`, docstring), `README.md`, `CLAUDE.md`; thêm `tests/test_delta_reconstruction.py` | `pytest`: 174 passed (115 cũ giữ nguyên + 59 mới; 35/59 mới fail trên schema 8b5e2a6); `pytest -m integration`: 6 passed; CLI text+JSON 8 FEN × 2 byte-identical với baseline 6a734d0; harness đột biến từng lá của mọi delta trên 13 nước: 100% bị reject | READY FOR QA lần 2 | QA-H-006 backlog; `deltas` rỗng chưa bị ép |
| 2026-12-10 | Phase 4: Position Feature Analyzer | Thêm `movetrace/features.py`, `feature_schema.py`, `tests/test_features.py`, `tests/test_feature_delta.py` (+1 integration test); sửa `app.py` (`analyze_with_features`, `format_features_text`), `cli.py` (`--features`), `README.md`, `CLAUDE.md` | `pytest`: 239 passed (174 cũ giữ nguyên + 65 mới); `pytest -m integration`: 7 passed (Stockfish 16); CLI text/JSON mặc định 7 FEN hợp lệ giống byte với baseline 4df9d63 (FEN #8 chiếu hết: cùng thông báo lỗi); `--features --json` có `evidence_package` == JSON baseline | READY FOR QA | Chưa có score/motif (ngoài phạm vi); mobility bên không đến lượt là giá trị giả định |
| 2026-12-10 | Phase 5: Evidence-based Explanation | Thêm `movetrace/{explain_schema,explain_sources,claims,claim_validator,narrator}.py`, `tests/test_explain.py` (+1 integration test); sửa `app.py` (`explain`), `cli.py` (`--explain`), `README.md`, `CLAUDE.md` | `pytest`: 301 passed (239 cũ giữ nguyên + 62 mới); `pytest -m integration`: 8 passed (Stockfish 16); CLI mặc định và `--features` (text+JSON, 7 FEN) byte-identical với baseline 8929ab6; `--explain --json` có `evidence_package`/`feature_report` == baseline | READY FOR QA | Chưa LLM; chỉ PV #1/step đầu; bundle 15–35 KB |
| 2026-12-10 | Technical Design: Chess.com Screenshot → FEN | Thêm `docs/technical-design-screenshot-input.md` (đã commit 5e20af7; không đổi code) | Chạy thử `validate_fen` với 6 FEN castling/ep trong venv cô lập; chưa thử nhận diện ảnh (không có ảnh mẫu) | READY FOR PO DESIGN REVIEW | Quyết định D-A…D-K; cần ảnh chess.com mẫu cho spike M0 |
| 2026-12-10 | M0 spike: nhận diện screenshot chess.com (Pillow+numpy) | Thêm `spikes/m0_screenshot/` (độc lập; không sửa `movetrace/`, `tests/`, `pyproject.toml`): `m0spike/*`, 22 test + 1 xfail, `REPORT.md`, `results/` | Spike: 22 passed, 1 xfailed; benchmark tổng hợp (dev 193 + test 192 ảnh): sai-mà-tự-tin dev=1 (quân kéo giữa ô), test=0; `pytest` gốc: 301 passed, 1 skipped, core không đổi | PARTIAL — SYNTHETIC ONLY / BLOCKED ON PO DATA | Cần ≥30 ảnh chess.com thật + nhãn; không kết luận Go |
| 2026-12-10 | M0 hardening: chặn nhận diện sai-mà-tự-tin (quân kéo, popup/che) | Chỉ trong `spikes/m0_screenshot/` (không sửa `movetrace/`, `tests/`, `pyproject.toml`, README gốc): bỏ chấp nhận highlight theo khoảng cách → học highlight từ ảnh hiệu chuẩn; kiểm hình học quân; vết glyph thay khối góc; ô kề che; reject >16 ô; `placement.py`; tách dev/holdout + freeze/hash; REPORT.md viết lại | Spike: 89 passed, 2 xfailed; `pytest` gốc 301 passed, 1 skipped; holdout2 (seed 9002, một lần): 0 ô sai-tự-tin/17.024, 0 chấp nhận dù có kéo/che; holdout1 lộ 2 bàn chấp nhận quân kéo ở đỉnh lưới → sửa → holdout2 | PARTIAL — SYNTHETIC ONLY; NO CLEAN INDEPENDENT HOLDOUT; BLOCKED ON PO DATA | Cần ảnh thật + ảnh highlight; giới hạn thông tin (quân kéo đúng tâm, ô phủ đúng màu); không Go |
| 2026-12-10 | Web UI: nhập ảnh (Ctrl+V, kéo thả, preview, xóa/đổi) | Thêm `movetrace/ui/{__init__,server,image_input,cli}.py`, `ui/static/{index.html,app.js,app.css}`, `tests/test_ui_server.py`, `tests/test_ui_browser.py`, `tests/ui_browser/run.js`; sửa `pyproject.toml` (script `movetrace-ui`, extra `[vision]`, package-data), `README.md`, `CLAUDE.md`. Không sửa module lõi/spike | Xem báo cáo thread (số test trong §H) | READY FOR QA — WEB UI IMAGE INPUT | Chưa tích hợp nhận diện/FEN/hiệu chỉnh; M0 experimental; clipboard/drop thật của OS chưa kiểm tay (test mô phỏng bằng ClipboardEvent/DragEvent) |
| 2026-12-11 | Revert Screenshot → FEN (D-036) | `git revert` 3 commit; code giống `e87f3dc` | `pytest`: 323 passed, 2 skipped, 1 flaky (`test_rejects_foreign_origin_csrf`, WinError 10053 trên Windows) | Đã gỡ, giữ lịch sử | Test CSRF chập chờn |
| 2026-12-11 | Tích hợp chessimg2pos vào Web UI (D-037) | Thêm `movetrace/ui/{recognition,fen_builder}.py`, `THIRD_PARTY_NOTICES.md`, `tests/{test_ui_recognition,test_ui_fen,ui_fakes}.py`, `tests/ui_browser/run_recognition.js`; sửa `ui/server.py` (`/api/model`, `/api/recognize`, `/api/check`, `/api/fen`), `ui/static/*`, `ui/cli.py`, `pyproject.toml` (pin + marker `model`), `README.md`, `tests/test_ui_{server,browser}.py`, `tests/ui_browser/run.js`, ghi chú trạng thái ở `spikes/m0_screenshot/README.md`. Không sửa module lõi | `pytest` 492 passed (325 cũ + mới; 2 test UI cũ chỉnh theo hành vi mới); `-m integration` 8 passed (SF16); `-m model` 1 passed (model thật, ảnh tổng hợp); CLI 8 FEN × 6 chế độ byte-identical với `ce1cd38`; spike M0 vẫn chạy | READY FOR QA — CHESSIMG2POS INTEGRATION | Độ chính xác trên ảnh thật chưa xác nhận; tải model cần github.com |

## H. Current Project State
- **Giai đoạn:** Phase 5 READY FOR QA (chưa được QA độc lập/PO nghiệm thu; chưa tự đánh dấu PO Accepted). Phase 4 đã commit (8929ab6). Phase 3 + Hardening lần 2: QA độc lập PASS, PO chấp nhận. Phase 2 chờ PO nghiệm thu chính thức. Phase 0, 1 COMPLETED.
- **Đã hoàn thành:** P1-A, P1-B; Phase 2 (Validator, Stockfish Adapter, Evidence Schema, CLI); Phase 3: Position Delta Analyzer — events `piece_move`, `promotion`, `castling`, `capture`, `en_passant`, `material_change`, `state_change` cho nước đầu PV #1, tích hợp vào Evidence Builder, JSON `deltas`.
- **Phase 5:** pipeline giải thích Candidate→Evidence→Claim→Explanation theo Technical Design v3 (D-032…D-034): Evidence = bản ghi nguồn nguyên văn gắn `candidate_id` + temporal (`step_ref`, `move_uci`, `position_before/after`), Claim chỉ tham chiếu, `validate_bundle` bất biến chung (kiểm cả payload so với nguồn), narrator template tiếng Việt + `check_narration`, CLI `--explain`. EvidencePackage/FeatureReport/output cũ không đổi. Giới hạn: chỉ PV #1/step đầu, không LLM/interpretation/motif, bundle nặng, `33→33` kiểu số liệu bằng nhau nhưng tập đổi.
- **Phase 4:** Feature Snapshot/Delta cho nước đầu best line: material, mobility (legal), attack map, defense map, piece activity (dữ kiện), pawn structure (passed/isolated/doubled/connected), king safety (chỉ số thành phần). Tất cả exact/rule-based; không điểm tổng hợp/heuristic/LLM/motif. Dùng qua `movetrace --features [--json]` hoặc `app.analyze_with_features`; `EvidencePackage` không đổi (D-029). Giới hạn: attack/defense là pseudo (bỏ ghim, không x-ray), mobility/escape bên không đến lượt là giả định, `on_standard_initial_square` không phải lịch sử phát triển.
- **Hardening (QA-3-001/002, QA-H-001…005):** schema chỉ nhận `schema_version` `0.1-proposed`/`0.2-proposed`; delta bắt buộc thuộc step đầu của best line, khớp step, và (khi không rỗng) khớp TOÀN BỘ delta tái dựng từ `input.fen` + nước đó (D-026) + `fen_after` của step. `deltas` rỗng vẫn hợp lệ (= chưa tính). Không kiểm `input.fen` vs `fen_original`, Evaluation/Candidate; QA-H-006 (`validate_assignment`) là backlog. Tương thích một chiều (schema mới đọc package cũ; schema cũ có thể không đọc package 0.2) — PO đã chấp nhận (D-023).
- **Kiểm thử:** `pytest` 492 passed (gồm test UI; nhận diện dùng backend giả); `pytest -m integration` 8 passed (Stockfish 16, `/usr/games/stockfish`); `pytest -m model` 1 passed (model chessimg2pos thật).
- **Đang thực hiện:** Không có.
- **Chưa làm:** Tactical Detector, LLM Narrator (chưa chọn nhà cung cấp), Explanation cho candidate ngoài PV #1/MultiPV, M5, benchmark Stage 2, mọi điểm tổng hợp feature (strategic mobility, safe control, king safety/piece activity/pawn structure score), feature trung tâm/open files…, feature cho các nước ngoài nước đầu PV #1. Không xử lý QA-001…QA-008 của Phase 2 (ngoài phạm vi Phase 3, không có lỗi cản trở).
- **Rủi ro/tồn đọng:** (1) Mới thử Stockfish 16, chưa SF19; (2) `chess` 2.0.0 chưa kiểm (ghim `<2`); (3) tính tất định đa luồng chưa kiểm lặp; (4) FEN lỏng theo mặc định python-chess; (5) GPL nếu phân phối; (6) Q-02…Q-16 trong technical-design §18 còn mở; (7) Delta chỉ hỗ trợ cờ tiêu chuẩn (nhập thành tính theo ô cố định, chưa Chess960); (8) tương thích schema một chiều (đã được PO chấp nhận, D-023); (9) package 0.1 có `deltas` bị từ chối (D-025c) — nếu PO không muốn, có thể gỡ; (10) QA-H-006: object sửa sau khi tạo bypass validator.
- **Thiết kế screenshot:** `docs/technical-design-screenshot-input.md` — phần nhận diện nội bộ (M0) bị thay bởi chessimg2pos (D-037); phần metadata/FEN vẫn dùng.
- **M0 spike:** `spikes/m0_screenshot/` giữ làm lịch sử (PARTIAL — SYNTHETIC ONLY, chưa từng Go). Đã được thay thế cho hướng tích hợp bởi chessimg2pos (D-037), không nằm trên production path.
- **Web UI (`movetrace/ui/`, `movetrace-ui`):** READY FOR QA — CHESSIMG2POS INTEGRATION (D-037). Ảnh → nhận diện bằng `chessimg2pos` 0.2.1 (bên thứ ba, legality=False) → sửa ô → xác nhận metadata → FEN đã validate → Copy. Không chạy Stockfish/Explanation từ ảnh. Độ chính xác trên ảnh thật CHƯA được MoveTrace xác nhận; model ~170 MB tải từ GitHub ở lần đầu. Giới hạn: không có xác suất từng ô (upstream chỉ trả ô kém nhất), `no_board` chỉ là kiểm tra hình học thô, tiến độ tải là ước lượng từ file tạm của upstream, race import đã sửa nhưng test không tái hiện ổn định.
- **Việc tiếp theo đề xuất (cần PO duyệt):** QA độc lập tích hợp chessimg2pos (nên có bộ ảnh thật + nhãn của PO); QA độc lập + PO nghiệm thu Phase 5 → định phạm vi tiếp (Tactical Detector tối thiểu / LLM Narrator nếu PO chọn provider / MultiPV).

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
