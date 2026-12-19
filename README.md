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

## Web UI: ảnh bàn cờ → FEN (`movetrace-ui`)
Giao diện web local: nhập screenshot → **nhận diện bàn cờ bằng thư viện bên thứ ba `chessimg2pos`** → kiểm tra/sửa từng ô →
nhập/xác nhận metadata → MoveTrace validate và tạo FEN → Copy. **Không** tự chạy Stockfish hay phần giải thích.

```bash
pip install -e ".[vision]"        # Pillow + chessimg2pos==0.2.1 (ONNX Runtime, KHÔNG cần PyTorch); CLI `movetrace` không cần
movetrace-ui                      # http://127.0.0.1:8765/   (--port N, 0 = ngẫu nhiên; --open mở trình duyệt)
```
Luồng (giao diện chia 6 bước, thanh bước ở đầu trang hiển thị trạng thái từng bước và “Việc tiếp theo”):
1. Nhập ảnh: **Ctrl+V**, **kéo thả**, hoặc "Chọn file…" (PNG/JPEG/WebP/BMP/GIF, ≤ 10 MB, ≤ 25 triệu điểm ảnh; server kiểm nội dung thật).
2. Bấm **"Nhận diện bàn cờ"**. Trạng thái: chuẩn bị → *đang tải model* (có tiến độ) → *đang nạp model* → *đang nhận diện* →
   thành công / **cảnh báo** / không thấy bàn cờ / lỗi (có nút "Thử lại").
3. Bàn cờ 8×8 hiển thị đúng thứ tự trong ảnh, có tọa độ, hướng (Trắng/Đen ở dưới) và khung bàn cờ model tìm được trên ảnh.
   Mọi ô đều sửa được (ô trống hoặc K Q R B N P trắng/đen; chuột hoặc bàn phím). "Nhận diện lại" hỏi trước khi xóa chỉnh sửa.
4. Metadata: mặc định `w KQkq - 0 1` chỉ là **giả định, không đọc được từ ảnh**; từng quyền nhập thành bật/tắt riêng; không tự
   bỏ quyền nhập thành, không suy luận lịch sử. Mỗi trường phải được người dùng nhập hoặc bấm "Xác nhận" (hoặc "Xác nhận cả 5").
5. Phải đánh dấu "đã đối chiếu từng ô và hướng với ảnh gốc". Khi đó MoveTrace kiểm FEN (python-chess + `movetrace.validator.validate_fen`);
   bị từ chối thì không hiện FEN. FEN hợp lệ hiển thị kèm nguồn gốc (model/ô đã sửa/metadata) và nút Copy.

### Nhận diện bằng chessimg2pos (bên thứ ba)
- Thư viện: [mdicio/chessimg2pos](https://github.com/mdicio/chessimg2pos), MIT, © 2025 Marcodicio — xem `THIRD_PARTY_NOTICES.md`.
  Ghim **chính xác** `chessimg2pos==0.2.1` (extra `[vision]`); adapter từ chối bản khác (`recognizer_version_mismatch`).
- Adapter `movetrace/ui/recognition.py` là nơi duy nhất import upstream; gọi `predict_fen(image, output_type="full", legality=False,
  weights=<thư mục ONNX>)`. `legality=False` bắt buộc: placement được giữ **nguyên** như model trả, không áp `legality_changes`
  (nếu upstream báo đã sửa → từ chối kết quả). Output thiếu trường/lệch hợp đồng → lỗi rõ ràng, không đoán.
- **Model (~170 MB)** chỉ được tải ở lần bấm "Nhận diện" đầu tiên (mở UI hay nhập ảnh không tải gì), bằng chính hàm tải của
  upstream: URL GitHub release cố định + kiểm **SHA-256** được ghim trước khi giải nén, cache tại `~/.cache/chessimg2pos/0.2.0/v2/`
  (`board.onnx`, `locator.onnx`). Cần ~450 MB trống. Lỗi mạng/timeout/HTTP/hash/thiếu dung lượng/model hỏng đều báo rõ và
  không bao giờ báo nhận diện thành công. Không nhận URL model từ người dùng; `CHESSIMG2POS_V2_WEIGHTS` (nếu đặt) chỉ được là
  **thư mục** chứa hai file `.onnx` — checkpoint `.pt`/PyTorch bị từ chối. Model được nạp một lần, dùng lại trong process; suy luận tuần tự.
- **Độ tin cậy** hiển thị đúng nghĩa upstream: xác suất model gán cho **ô kém chắc nhất** (và xác suất của hướng) — *không* phải
  xác suất bàn cờ đúng. Cảnh báo *[mặc định Dev]* khi `confidence < 0.97` (ngưỡng "chắc" của upstream), `orientation_confidence < 0.90`
  (khi đó không chọn sẵn hướng), thiếu confidence, số vua ≠ 1, tốt ở hàng biên, quá nhiều quân, bàn trống. "Không thấy bàn cờ"
  được suy từ hình học 4 góc (cạnh < 64 px, méo, ngoài ảnh, không lồi) vì locator upstream luôn trả 4 góc. Sửa tay không xóa cảnh báo.
- **Độ chính xác trên ảnh thật chưa được MoveTrace xác nhận.** Bảng độ chính xác trong README upstream là số của tác giả; benchmark
  tổng hợp của spike M0 không được dùng để đánh giá chessimg2pos.
- Nâng cấp chessimg2pos: không tự nâng. Khi PO duyệt: đọc changelog/diff upstream, đổi pin trong `pyproject.toml` và
  `PINNED_VERSION` trong `recognition.py`, kiểm lại hợp đồng output `full` + hàm tải/SHA-256 (`tests/test_ui_recognition.py`
  có test ghim version, URL, hash), chạy `pytest` và `pytest -m model`, cập nhật `THIRD_PARTY_NOTICES.md`.

Bảo mật: chỉ bind `127.0.0.1`; kiểm `Host`/`Origin`/`Sec-Fetch-Site`; không CORS; CSP chặt; ảnh chỉ xử lý trong bộ nhớ, **không lưu**;
lỗi trả mã + thông báo, không stack trace. API: `GET /api/config`, `POST /api/image` (chỉ kiểm ảnh), `GET /api/model` (trạng thái model,
không tải gì), `POST /api/recognize` (raw `image/*`; 202 + bắt đầu chuẩn bị model nếu chưa sẵn sàng, 200 + kết quả chuẩn hóa),
`POST /api/check` (chẩn đoán), `POST /api/fen` (FEN khi mọi điều kiện + xác nhận đạt).

## Desktop app (`movetrace-desktop`, Windows-first, PySide6/Qt 6)
Cửa sổ native hiển thị đúng Web UI ở trên (nhúng QtWebEngine, server nội bộ 127.0.0.1 cổng ngẫu nhiên — không cần mở trình duyệt),
kèm khay hệ thống và mascot trên desktop. Thiết kế: `docs/desktop-design.md`.

- Hệ điều hành mục tiêu: Windows 10/11 64-bit. **Chưa smoke test đầy đủ trên Windows thật** (test tự động chạy Qt offscreen;
  riêng luồng theo dõi ván đã chạy thử end-to-end trên Windows 11 với ảnh bàn cờ tổng hợp, chưa với chess.com).
- Yêu cầu: Python 3.12+, PySide6 ≥ 6.8 (đã kiểm 6.12.1, gồm QtWebEngine), extra `[vision]` để nhận diện ảnh.

```bash
pip install -e ".[desktop,vision]"
movetrace-desktop                 # hoặc: python -m movetrace.desktop
movetrace-desktop --no-mascot     # không hiện mascot lần này (không đổi cài đặt)
movetrace-desktop --minimized     # khởi động ẩn xuống khay
movetrace-desktop --engine PATH   # Stockfish cho tính năng theo dõi ván (mặc định: $MOVETRACE_STOCKFISH hoặc PATH)
movetrace-desktop --self-test 30 --self-test-report report.json   # khởi động, chờ giao diện tải, ghi báo cáo, thoát (0 = đạt)
```
- **Khay hệ thống:** Hiện/Ẩn cửa sổ MoveTrace · Hiện/Ẩn mascot · Cài đặt mascot… · Thoát (thoát hẳn, dừng server nội bộ).
- **Đóng cửa sổ:** mặc định ẩn cửa sổ, app vẫn chạy ở khay/mascot (đổi thành "Thoát MoveTrace" trong Cài đặt mascot); nếu không
  có khay và mascot đang ẩn thì đóng cửa sổ = thoát. Menu *MoveTrace → Thoát MoveTrace* (Ctrl+Q) luôn thoát.
- **Mascot:** kéo để di chuyển (vị trí được nhớ); nhấp để mở/đóng panel (khi đang theo dõi ván: nhấp = chụp + phân tích, xem dưới) (Mở MoveTrace, Ẩn mascot, Đóng + thông điệp trạng thái
  lấy từ sự kiện thật: đang nhận diện, có N cảnh báo, đã tạo FEN, lỗi…). Panel **không** phải trợ lý AI.
- **Tắt mascot:** khay → "Ẩn mascot", hoặc panel → "Ẩn mascot", hoặc Cài đặt mascot → bỏ chọn "Hiện mascot" (được lưu);
  `--no-mascot` cho một lần chạy.
- Cài đặt lưu bằng QSettings (Windows: `HKCU\Software\MoveTrace\MoveTrace Desktop`): bật/tắt mascot, mascot đã chọn, vị trí,
  hành vi khi đóng. Không lưu ảnh/FEN. Hỏng/cũ → mặc định.
- Mascot hiện có: "Tốt MoveTrace" — tác phẩm gốc của dự án (`tools/make_mascot_assets.py`). Không dùng ảnh/runtime Shimeji
  (xem `THIRD_PARTY_NOTICES.md`).
- Linux/container: QtWebEngine cần thư viện hệ thống (libEGL, libnss3…); chạy bằng root cần `QTWEBENGINE_DISABLE_SANDBOX=1`.

### Theo dõi ván với bot chess.com qua mascot
Thiết kế + quy tắc suy luận: `docs/game-tracking-design.md`. Cần Stockfish (`--engine PATH`, hoặc `$MOVETRACE_STOCKFISH`, hoặc PATH)
và extra `[vision]`. Chỉ chụp màn hình khi bạn bấm; ảnh chỉ nằm trong bộ nhớ, không gửi đi đâu, không thao tác trên chess.com.

```bash
movetrace-desktop --engine "C:\path\to\stockfish.exe"
```
1. Chuột phải mascot (hoặc panel → "Theo dõi ván ▾") → **Theo dõi ván mới…** → chọn Trắng/Đen → kéo chuột quanh **bàn cờ 8×8**
   (Esc: hủy). Ván được coi là bắt đầu từ thế cờ chuẩn, quân của bạn ở phía dưới.
2. Mỗi khi đến lượt bạn (bot vừa đi): **nhấp mascot**. Panel hiện: các nước suy ra được (của bạn + của bot), nhận xét nước bạn vừa
   đi so với nước tốt nhất của engine (chênh lệch cp; nhãn theo ngưỡng 50/100/300 cp là quy ước [Mặc định Dev], chờ PO chốt), nước
   nên đi bây giờ. **Xem giải thích** = giải thích Phase 5 (chỉ dựa trên bằng chứng).
   Nếu nước của bạn không trùng nước tốt nhất, panel có thêm mục **Kiểm tra lỗi**: bỏ lỡ chiếu hết, để vua nguy hiểm, treo quân,
   mất vật chất, bỏ lỡ bắt quân, bỏ quân không được bảo vệ — mỗi kết luận nêu nước/biến/điểm của engine và dữ kiện luật cờ đã dùng;
   không đủ dữ liệu thì ghi "Chưa xác định". Ngưỡng là quy ước [Mặc định Dev, chờ PO chốt]; không chạy thêm Stockfish
   (`docs/technical-design-mistake-detection.md` §11).
3. Menu ván: Phân tích lượt này · Xem giải thích · Theo dõi ván mới… · Chọn lại vùng bàn cờ… · Kết thúc ván.

Các trường hợp: thế cờ không đổi; đi lại nước (takeback); không suy ra được nước (bỏ bấm vài lượt / nhận diện sai) → "đứt mạch":
vẫn phân tích thế hiện tại, không chấm nước đã qua, các trường FEN phải giả định được ghi rõ "GIẢ ĐỊNH"; nhiều cách suy luận cùng khớp
→ không tự chọn. Bàn cờ nhận diện được không hợp lệ → báo lỗi, ván giữ nguyên. **Chưa kiểm trên chess.com thật.**

### Đóng gói (PyInstaller)
```bash
pip install -e ".[desktop,vision,package]"
pyinstaller --noconfirm --clean packaging/movetrace-desktop.spec     # -> dist/MoveTrace/MoveTrace(.exe), onedir
dist/MoveTrace/MoveTrace --self-test 40 --self-test-report report.json
```
Chỉ mascot đã xác minh quyền được đóng gói. Model chessimg2pos và Stockfish **không** được đóng gói. Đã build và chạy self-test
trên Linux; **chưa** build/chạy trên Windows, **chưa có installer** (việc còn lại: build trên Windows, ký số, Inno Setup/MSI,
shortcut Start Menu, gỡ cài đặt xoá khoá registry tuỳ chọn).

## Kiểm thử
```bash
pytest                    # unit test, không cần Stockfish (engine giả)
pytest -m integration     # integration test, cần Stockfish thật
# test UI cần [vision]; nhận diện dùng backend GIẢ (không cần model/mạng). Test trình duyệt thật cần node + playwright
# (đặt MOVETRACE_NODE_MODULES=<thư mục node_modules chứa playwright>), thiếu thì tự bỏ qua
pytest -m model           # chạy model chessimg2pos thật (tải ~170 MB nếu chưa có cache)
# test theo dõi ván (tests/test_game_*.py): engine/nhận diện giả, không cần Qt/Stockfish
# test desktop (tests/desktop) cần [desktop]; thiếu PySide6 thì tự bỏ qua; chạy headless (QT_QPA_PLATFORM=offscreen tự đặt)
pytest tests/desktop
```

## Cấu trúc
`movetrace/validator.py` (kiểm tra FEN) · `engine.py` (Stockfish/UCI) · `evidence.py` (tái dựng PV → Evidence) · `delta.py` (Position Delta Analyzer) · `features.py` + `feature_schema.py` (Position Feature Analyzer, Phase 4) · `explain_schema.py`, `explain_sources.py`, `claims.py`, `claim_validator.py`, `narrator.py` (Explanation, Phase 5) · `schema.py` (Pydantic) · `app.py` (luồng chính) · `cli.py` · `ui/` (web UI: `server.py`, `image_input.py`, `recognition.py` (adapter chessimg2pos), `fen_builder.py`, `cli.py`, `static/`) · `game/` (theo dõi ván, Python thuần: `inference.py`, `tracker.py`, `review.py`, `mistakes.py`, `session.py`, `report.py`) · `desktop/` (app desktop PySide6: `app.py`, `main_window.py`, `tray.py`, `settings.py`, `backend.py`, `capture.py`, `game_controller.py`, `mascot/`) · `packaging/` (PyInstaller) · `tools/make_mascot_assets.py`.
