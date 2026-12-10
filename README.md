# MoveTrace

Nhập một chuỗi FEN → Stockfish tìm nước tốt nhất → xuất kết quả dạng văn bản hoặc **Evidence Package** (JSON có cấu trúc).
Hiện có: Stockfish → best move/PV/eval + **delta evidence** của nước đầu PV #1 + (tùy chọn `--features`) **Feature Snapshot/Delta** (Phase 4). Chưa có LLM/giải thích; xem `docs/technical-design.md` (thiết kế) và `CLAUDE.md` (trạng thái dự án).

## Cài đặt
Yêu cầu: Python 3.12+ và một binary Stockfish.

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
```
> Thư viện cờ vua là `python-chess`; trên PyPI gói này hiện tên là `chess` (import `chess`), `pyproject.toml` đã khai báo đúng.

### Cài Stockfish
- Debian/Ubuntu: `sudo apt-get install stockfish` (binary ở `/usr/games/stockfish`, không nằm trong PATH mặc định; MoveTrace tự tìm ở đây).
- Hoặc tải bản chính thức từ https://stockfishchess.org/download/ rồi giải nén.

Chỉ định binary (thứ tự ưu tiên): `--engine <path>` → biến môi trường `MOVETRACE_STOCKFISH` → `stockfish` trong PATH → `/usr/games/stockfish`.
```bash
export MOVETRACE_STOCKFISH=/đường/dẫn/tới/stockfish
```

## Chạy
```bash
movetrace "r1bqkb1r/pppp1ppp/2n2n2/4p2Q/2B1P3/8/PPPP1PPP/RNB1K1NR w KQkq - 4 4"
movetrace "<FEN>" --json                 # Evidence Package dạng JSON
movetrace "<FEN>" --features             # thêm số liệu feature trước/sau nước đầu best line (Phase 4)
movetrace "<FEN>" --features --json      # {"evidence_package": ..., "feature_report": ...}
movetrace "<FEN>" --explain              # thêm giải thích tiếng Việt từ Claim đã kiểm chứng (Phase 5)
movetrace "<FEN>" --explain --json       # {"output_version","evidence_package","feature_report","explain_bundle"}
movetrace "<FEN>" --depth 20 --multipv 3 --timeout 120 --engine /path/to/stockfish
```
Mặc định: depth 16, MultiPV 1, Threads 1, Hash 64 MB, timeout 60s. Lỗi (FEN sai, thế cờ không hợp lệ/đã kết thúc, engine lỗi/timeout) in ra stderr, mã thoát 1.

## Delta evidence (Phase 3)
`movetrace "<FEN>" --json` có thêm mảng `deltas`: các sự kiện kiểm chứng được giữa position trước/sau **nước đầu tiên của PV #1** (không phân tích các nước sau hay PV khác). Mọi event có `source:"rules"`, `confidence:"exact"`, `step_ref` (vd `L1.S1`) và `id` dạng `L1.S1.<loại>`.

| `event_type` | Ý nghĩa |
|---|---|
| `piece_move` / `promotion` / `castling` | Đúng **một** event chuyển động mỗi nước (nhập thành là một event cho cả vua và xe; phong cấp không kèm `piece_move`) |
| `capture` / `en_passant` | Tối đa một event bắt quân; en passant có `captured_square` khác ô đến |
| `material_change` | Số quân đổi theo màu/loại; là bản **tổng hợp** của capture/en_passant/promotion (xem `derived_from`) |
| `state_change` | Mỗi trường đổi: `side_to_move`, `castling_rights`, `en_passant_square`, `halfmove_clock`, `fullmove_number` (trường không đổi thì không có event) |

Không có kết luận chiến thuật hay đánh giá tốt/xấu. Xem nhanh: `movetrace "<FEN>" --json | python3 -c "import json,sys; [print(d['id'], d['event_type']) for d in json.load(sys.stdin)['deltas']]"`.
**Schema version & tương thích:** chỉ hỗ trợ `0.1-proposed` (Phase 2, không có `deltas`) và `0.2-proposed` (Phase 3, mặc định cho package mới); version khác bị từ chối khi đọc JSON, và version cũ không bị tự nâng. Tương thích **một chiều**: schema mới đọc được package 0.1, nhưng consumer dùng schema Phase 2 (`extra=forbid`) sẽ không đọc được package 0.2 vì có `deltas`. Package 0.1 không được chứa `deltas`. Khi `deltas` không rỗng, schema kiểm: (1) mọi delta thuộc **nước đầu tiên của best line** (`best_line_id`); (2) khớp UCI/SAN/ô/màu với step; (3) **toàn bộ** danh sách được so với delta tái dựng từ `input.fen` + nước đó bằng chính `analyze_move_delta` — event thiếu, thừa, trùng hoặc sai bất kỳ trường nào (kể cả en passant `captured_square`/`captured_color`, castling `side`/`rook_*`, material, state) đều bị từ chối; (4) `fen_after` của step khớp position tái dựng. `deltas` rỗng nghĩa là chưa tính delta và vẫn hợp lệ. Không kiểm: `input.fen` so với `fen_original`, các trường Evaluation/Candidate, và việc sửa object sau khi đã tạo (`validate_assignment` chưa bật, backlog QA-H-006). `all_evidence()` giữ nguyên, `all_records()` gồm cả delta.

## Position Feature Analyzer (Phase 4)
**Mục tiêu:** tính SỐ LIỆU mô tả của position trước và sau **nước đầu tiên của best line (PV #1)** — Feature Snapshot (một position) và Feature Delta (so hai snapshot). Đây là tầng dữ liệu: **không** có LLM, điểm tổng hợp hay kết luận "nước này tốt vì feature tăng/giảm". Mọi feature dưới đây là **exact / rule-based** (python-chess), số nguyên hoặc tập ô, xếp ổn định a1..h8, deterministic. Định nghĩa máy đọc được: `movetrace.features.FEATURE_DEFINITIONS`; version `features-defs-0.1`.

| Nhóm | Feature (mỗi bên Trắng/Đen riêng) | Định nghĩa & giới hạn |
|---|---|---|
| Material | `material.count.<loại>`, `material.value` | Số quân theo loại (không vua) và tổng giá trị P1 N3 B3 R5 Q9. Quân phong cấp tính theo loại hiện tại (FEN không có lịch sử). Không dùng để kết luận bên nào hơn. |
| Mobility | `mobility.legal_moves` | Số nước **hợp lệ** (legal, không pseudo-legal). Bên đến lượt: số thật (`basis=side_to_move`). Bên còn lại: giá trị **giả định** nếu đến lượt họ (đổi lượt, bỏ ô en passant; `basis=hypothetical_turn_flipped`) — nên delta mobility giữa hai bên/hai thời điểm có thể khác basis (ghi ở `basis_before/after`). Không phải strategic mobility; 0 nước = chiếu hết hoặc hòa bí, phân biệt bằng `position_status` và `in_check`. |
| Attack map | `attack_map.attacker_counts` (ô → số quân tấn công); snapshot có thêm `squares`, `count` | Theo `python-chess` `attacks`: quân trượt bị chặn bởi quân giữa (không x-ray), **bỏ qua ghim**, tốt chỉ tấn công chéo, vua tấn công ô kề; tính cả ô có quân cùng màu/đối phương/ô trống. Nhiều quân cùng tấn công → đếm từng quân. Không phải safe control; ô bị tấn công ≠ chiếm được an toàn. Đã đối chiếu với `Board.attackers` (test). |
| Defense map | `defense_map.defender_counts` | Ô có quân **cùng màu** (kể cả vua) → số quân khác cùng màu tấn công ô đó theo attack map. Ô trống/quân đối phương không thuộc map. Quân bị ghim và vua vẫn được tính là bên bảo vệ (định nghĩa pseudo); không x-ray. Không phải khả năng phòng thủ chiến thuật. |
| Piece activity | `piece_activity.pieces` (ô → màu, loại, `on_standard_initial_square`, ô tấn công, số ô tấn công) | Chỉ dữ kiện. `on_standard_initial_square` = đang đứng trên ô xuất phát chuẩn của loại quân/màu đó — **không** suy ra lịch sử phát triển (mã về b1 vẫn True). Không có điểm active/inactive. |
| Pawn structure | `passed_pawns`, `isolated_pawns`, `doubled_pawns`, `connected_pawns` (+ `phalanx_pawns`, `supported_pawns`, `defending_pawns`) | Passed: không tốt địch ở cột cùng/kề phía trước. Isolated: không tốt cùng màu ở cột kề. Doubled: mọi tốt trên cột có ≥2 tốt cùng màu. Connected = phalanx (tốt kề cùng hàng) ∪ supported (được tốt bảo vệ) ∪ defending (bảo vệ tốt khác). Biên a/h chỉ có một cột kề. Không có điểm tổng hợp. |
| King safety | `king_square`, `in_check`, `zone_squares`, `zone_attackers`, `zone_attacked_squares`, `legal_escape_squares` | Chỉ chỉ số thành phần. Zone = ô vua + ô kề (≤9). `zone_attackers` = ô quân đối phương có ô tấn công trong zone; `legal_escape_squares` = ô đến của nước vua hợp lệ, không tính nhập thành (cùng quy ước basis như mobility). Không dùng để kết luận vua an toàn/nguy hiểm; không có King Safety Score. |

**Chưa triển khai (đúng phạm vi Phase 4):** mọi điểm tổng hợp (strategic mobility, safe control, king safety, piece activity, pawn structure score), heuristic active/inactive, motif chiến thuật (fork, pin, skewer, discovered attack), phân tích nhiều nước/biến, LLM. Feature không tính được (vd. thiếu vua) trả `status:"unavailable"` + lý do, không dùng số mặc định.

**Cấu trúc dữ liệu** (`movetrace/feature_schema.py`):
- `FeatureSnapshot` (`id` `FS.before`/`FS.after`, `source:"rules"`, `confidence:"exact"`, `definitions_version`, `fen`, `side_to_move`, `position_status`, `white`/`black`).
- `FeatureDelta` — chỉ feature **có đổi** (không có delta giả), tính từ hai snapshot; `id` = `FD.<màu>.<feature>`, `before_ref`/`after_ref` trỏ tới feature trong snapshot (`FS.before.white.material.value`). Ba kiểu: `scalar` (`before`, `after`, `change` số nguyên), `set` (`before`, `after`, `added`, `removed`, `count_*`), `mapping` (`changes[{key(ô), before, after, change}]`; `null` = không có ở phía đó).
- `FeatureReport` (`step_ref` = id Step đầu best line, `move_uci`, `before`, `after`, `deltas`, `limitations`): khi tạo/đọc JSON, snapshot và delta được **tái tính** từ `before.fen` + `move_uci` và phải khớp từng trường; sai/thiếu/thừa bị từ chối.
- `MoveTraceOutput` (`--features --json`): `{output_version, evidence_package, feature_report}`, kiểm liên kết FEN/nước/`fen_after`.

**Tương thích:** `EvidencePackage` **không đổi** (vẫn `0.2-proposed`, Phase 3 validation giữ nguyên); không có `--features` thì output text/JSON giống hệt Phase 3 (đã so byte với baseline `4df9d63`). Feature là output mode mới tùy chọn (`--features`), version riêng `0.1-proposed`; chưa được đưa vào Evidence Package.

## Evidence-based Explanation (Phase 5)
**Mục tiêu:** giải thích nước đầu của best line (PV #1) bằng tiếng Việt, chỉ từ dữ kiện có nguồn. Không có LLM (template deterministic), không interpretation/nhân quả/motif, không MultiPV. `EvidencePackage` (0.2-proposed) và `FeatureReport` (0.1-proposed) **không đổi**.

**Mô hình** `Candidate → Evidence → Claim → Explanation` (`explain_schema.py`):
- `CandidateEntry`: `candidate_id` (= id candidate trong package, vd `L1`), `step_ref`, `move_uci`, `position_before/after` (`position_ref` = `<step_ref>.before|after` + FEN).
- `EvidenceItem`: `candidate_id`, `evidence_type`, `category` (`fact` | `engine_evaluation` | `limitation`), `source` (`rules` | `engine` | `contract`), `confidence`, `source_ref`, `temporal` (định danh + `applies_to`), `payload` = **bản ghi nguồn nguyên văn** (Step, delta Phase 3, feature delta Phase 4, `Evaluation`, hằng số hợp đồng).
- `Claim`: chỉ `claim_id`, `candidate_id`, `claim_type`, `temporal` (định danh + `describes`), `evidence_refs`. Không chứa dữ kiện.
- `Explanation`: các `segment` (`kind`, `text`, `claim_ids`). `ExplainBundle` = `candidates`, `evidence`, `claims`, `validations`, `explanations` (danh sách, sẵn sàng nhiều candidate).

**Temporal context:** mọi Evidence/Claim mang `step_ref`, `move_uci`, `position_before_ref`, `position_after_ref` và phải bằng của candidate. `applies_to`/`describes` ∈ `move` | `position_before` | `transition` | `scope`: engine eval/depth mô tả **position trước nước đi**; delta Phase 3 chuyển động/bắt quân = `move`; material/state và feature delta = `transition`.

**`validate_bundle(bundle, package, sources)`** (`claim_validator.py`) — bất biến chung, không có quy tắc theo loại Claim:
- Cấu trúc (ném `BundleValidationError`): ID duy nhất; `(candidate_id, source_ref)` duy nhất; candidate khớp package (step đầu, move, FEN trước/sau, nước tái hiện đúng position sau); mỗi Evidence bằng đúng bản ghi nguồn trong danh mục (`explain_sources.build_source_index`: payload nguyên văn + nhãn); FeatureReport/delta chỉ vào danh mục nếu đúng step và hai position; segment chỉ trỏ Claim tồn tại, `valid`, cùng candidate, `kind` = category.
- Từng Claim (`rejected` + lý do, không vào Explanation): candidate/temporal khớp; evidence_refs tồn tại và cùng candidate; `describes` = `applies_to`; cùng category; `claim_type` = `evidence_type` của evidence chính; không trùng.

**Claim Builder** (`claims.py`) chọn nội dung theo thứ tự cố định chỉ để TRÌNH BÀY (không phản ánh mức độ quan trọng): nước đi → bắt quân/phong cấp/nhập thành/en passant → material → chiếu → mobility → cấu trúc tốt → số ô tấn công/bảo vệ, hoạt động quân vừa đi, ô thoát của vua → engine (eval, depth) → câu giới hạn của hợp đồng. Chỉ tạo Evidence/Claim khi nguồn có (feature không đổi thì không có).

**Narrator** (`narrator.py`): template tiếng Việt, chỉ dùng Claim `valid` và đọc dữ kiện từ Evidence được trích. Evaluation giữ `cp`/`mate` và POV (cp: theo `white_value`, "góc nhìn Trắng"; mate: bên đi chiếu hết / bị chiếu hết, không đổi sang cp). Mobility giữ `basis` trước/sau. Giao diện `Narrator` (protocol) để thay bằng LLM sau (chưa tích hợp; cần PO chọn provider). `check_narration` kiểm văn bản thực tế: số, ô, SAN chỉ được lấy từ Evidence mà segment trích dẫn; cấm từ khoá motif/nhân quả/đánh giá; `explain()` ném `NarrationError` nếu vi phạm.

**CLI:** không có `--explain` → output giữ nguyên byte như Phase 3/4 (`--features` cũng vậy). `--explain` (ngầm bật feature): text = output cũ (+ khối feature nếu có `--features`) + khối "Giải thích"; `--explain --json` = `{"output_version":"0.2-proposed","evidence_package","feature_report","explain_bundle"}` và `explain_bundle` được validate lại khi đọc JSON. Envelope `--features --json` giữ `output_version` `0.1-proposed`.

**Giới hạn:** chỉ candidate PV #1, step đầu (Evidence cho candidate khác cần truyền delta/FeatureReport riêng — chưa dùng thật); payload nguyên văn nên bundle ~15–35 KB; một số số liệu có thể giống nhau ở hai phía (vd. `33→33` ô bị tấn công khi tập ô đổi nhưng số lượng không đổi); không giải thích "vì sao engine chọn nước này" (câu giới hạn nói rõ).

## Web UI: Screenshot → FEN (`movetrace-ui`)
Giao diện web local: ảnh bàn cờ (một vị trí, screenshot chess.com) → nhận diện M0 → bàn cờ chỉnh sửa được → metadata → chuỗi FEN + Copy. **Không** tự gọi Engine/Explanation, không PGN/nhiều vị trí, không đổi EvidencePackage/FeatureReport/ExplainBundle/CLI. Module nhận diện M0 (`spikes/m0_screenshot/`, tái sử dụng nguyên trạng, không đổi ngưỡng) vẫn **experimental**: chỉ kiểm bằng ảnh tổng hợp, **chưa xác nhận trên ảnh chess.com thật**.

```bash
pip install -e ".[vision]"        # Pillow + numpy, chỉ cần cho UI; CLI `movetrace` không cần
movetrace-ui                      # http://127.0.0.1:8765/   (--port N, 0 = ngẫu nhiên; --open; --profile FILE.npz)
```
Luồng: (0) **hiệu chuẩn một lần mỗi theme**: nạp một screenshot *thế cờ ban đầu, Trắng ở dưới* (M0 không đóng gói hình quân; tùy chọn thêm 1 ảnh có highlight, nếu không ô highlight là `uncertain`); hồ sơ chỉ ở bộ nhớ server (hoặc `--profile` từ `python -m m0spike.cli calibrate`) · (1) Ctrl+V / kéo thả / chọn file · (2) "Nhận diện bàn cờ" · (3) kiểm tra/sửa từng ô (chọn ô → bảng quân hoặc bàn phím K Q R B N P / k q r b n p, `.`/Delete = trống) · (4) metadata · (5) "Tạo FEN" · (6) Copy.
- Trạng thái nhận diện hiển thị riêng: thành công; ô `uncertain` (viền đỏ, dấu `?`, **không bao giờ coi là ô trống**); hướng không xác định (người dùng phải chọn; hướng tự phát hiện bị khóa); không tìm thấy bàn cờ; bàn cờ quá nhỏ; quá nhiều ô không xác định (từ chối cả ảnh); ảnh không được hỗ trợ; chưa hiệu chuẩn.
- Metadata (`movetrace/ui/fen_builder.py`): mặc định `w`, `KQkq`, `-`, `0`, `1` được ghi rõ là **giả định, không đọc từ ảnh**; mỗi trường có nhãn nguồn (giả định mặc định / người dùng nhập / người dùng xác nhận). Từng quyền nhập thành được kiểm (vua/xe đúng ô gốc); quyền sai hiện lý do + nút "Bỏ quyền" — **không tự xóa**. Ô en passant do người dùng chọn; nếu python-chess chuẩn hóa thành `-` (không có quân bắt hợp lệ) thì UI nói rõ.
- Chỉ tạo FEN khi: đủ 64 ô xác định, không còn `?`, hướng rõ, metadata hợp lệ, vị trí nhất quán theo python-chess và `validate_fen` (cũng loại thế chiếu hết/hòa bí). FEN sai → lỗi cụ thể, không sửa âm thầm, không tạo. Kết quả phân 3 mức: (1) cú pháp, (2) vị trí + metadata nhất quán, (3) lịch sử ván cờ **luôn CHƯA xác minh** (ảnh tĩnh không chứng minh được).
- Bảo mật: bind `127.0.0.1`; kiểm `Host`/`Origin`/`Sec-Fetch-Site`; không CORS; CSP chặt; ảnh chỉ xử lý trong bộ nhớ, **không lưu**, không gửi ra ngoài; không DB.
- API: `GET /api/config`; `POST /api/image` (raw `image/*`, chỉ xác minh ảnh, `recognition.status="not_run"`); `GET|POST /api/profile` (`X-MoveTrace-Kind: start|highlight`), `POST /api/profile/reset`; `POST /api/recognize` (raw `image/*` → 64 ô theo thứ tự ảnh `KQRBNPkqrbnp . ?`, hướng, lý do `uncertain`); `POST /api/check` và `POST /api/fen` (JSON; `/api/fen` mới trả FEN).
- **Giới hạn nhận diện còn tồn tại:** (1) M0 chỉ kiểm bằng ảnh tổng hợp, chưa có ảnh chess.com thật, chưa Go/No-Go; (2) *MEDIUM-1:* quân đang kéo mà ô nguồn vẫn còn quân có thể cho FEN sai và đọc nhầm màu quân, bộ test M0 chưa có ca này; (3) *MEDIUM-2:* hộp/popup đục trùng đúng màu ô được chấp nhận như ô trống; (4) quân kéo đúng tâm/cùng cỡ, một ô bị phủ đúng màu ô là giới hạn thông tin (xem `spikes/m0_screenshot/REPORT.md`); (5) cần hiệu chuẩn theo từng theme/bộ quân, không có ảnh highlight thì ô highlight là `uncertain`; hướng cần nhãn tọa độ trong ảnh; (6) cờ tiêu chuẩn, một bàn cờ thẳng trục, nhìn đầy đủ; (7) người dùng đối chiếu từng ô với ảnh gốc — "đã xem" không đồng nghĩa "đọc đúng". Hai lỗi UI đã biết, PO chưa yêu cầu sửa: QA-UI-001 (thả file lỗi khi ảnh trước đang tải làm vùng thả kẹt busy), QA-UI-002 (thả thư mục báo nhầm mất kết nối).

## Kiểm thử
```bash
pytest                    # unit test, không cần Stockfish (engine giả)
pytest -m integration     # integration test, cần Stockfish thật
# test UI (test_ui_server/test_ui_fen/test_ui_screenshot/test_ui_browser) cần Pillow + numpy ([vision]); test trình duyệt thật cần node + playwright
# (đặt MOVETRACE_NODE_MODULES=<thư mục node_modules chứa playwright>), thiếu thì tự bỏ qua
```

## Cấu trúc
`movetrace/validator.py` (kiểm tra FEN) · `engine.py` (Stockfish/UCI) · `evidence.py` (tái dựng PV → Evidence) · `delta.py` (Position Delta Analyzer) · `features.py` + `feature_schema.py` (Position Feature Analyzer, Phase 4) · `explain_schema.py`, `explain_sources.py`, `claims.py`, `claim_validator.py`, `narrator.py` (Explanation, Phase 5) · `schema.py` (Pydantic) · `app.py` (luồng chính) · `cli.py` · `ui/` (web UI Screenshot → FEN: `server.py`, `image_input.py`, `recognition.py` (cầu nối M0), `fen_builder.py`, `cli.py`, `static/`).
