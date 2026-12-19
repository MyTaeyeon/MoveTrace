# Phát hiện lỗi của người chơi bằng dữ liệu Stockfish — Phương án thiết kế

Trạng thái: **PO đã duyệt hướng giải pháp (D-040); đã cài đặt mức tối thiểu — READY FOR QA** (chưa QA độc lập/PO nghiệm thu).
Code: `movetrace/game/mistakes.py` (+ `review.py`, `session.py`, `report.py`); test: `tests/test_game_mistakes.py`,
`tests/test_game_mistakes_integration.py`. Không đổi CLI, `EvidencePackage`, `FeatureReport`, schema giải thích.
Phạm vi: chỉ tính năng theo dõi ván (D-039). Phần cài đặt thực tế và chỗ lệch thiết kế: **§11**.

## 1. Câu trả lời ngắn: Stockfish có cung cấp được dữ liệu cho các lỗi này không?

**Không trực tiếp, nhưng suy ra được.** Stockfish (UCI) chỉ trả về:

| Dữ liệu UCI | Ý nghĩa | MoveTrace đã dùng? |
|---|---|---|
| `bestmove` | Nước tốt nhất | Có |
| `score cp` / `score mate N` | Đánh giá (centipawn) hoặc chiếu hết sau N nước | Có |
| `pv` | Biến chính (chuỗi nước dự kiến) | Có (tái dựng ở Phase 2) |
| `multipv K` | K biến tốt nhất, mỗi biến có điểm + PV | Có cấu hình, mặc định 1 |
| `go searchmoves m1 m2…` | Chỉ đánh giá các nước được chỉ định | Chưa |
| `wdl` (UCI_ShowWDL) | Xác suất thắng/hòa/thua | Chưa |

Stockfish **không có nhãn** "treo quân", "bỏ lỡ bắt quân", "vua nguy hiểm". Các nhãn này là **kết luận** rút ra bằng cách ghép
dữ kiện engine (điểm số, PV) với dữ kiện luật cờ (python-chess: quân bị tấn công, số quân bảo vệ, chiếu, vật chất). Đúng nguyên
tắc D-002: mỗi kết luận phải trỏ tới dữ kiện đã kiểm chứng, không được tự bịa.

Đánh giá khả thi từng lỗi:

| Lỗi | Khả thi | Độ tin cậy | Lý do |
|---|---|---|---|
| Bỏ lỡ chiếu hết | Có | Rất cao | Stockfish trả trực tiếp `score mate N` |
| Treo quân | Có | Cao | PV của đối thủ bắt quân và vật chất mất không lấy lại được trong PV |
| Bỏ lỡ bắt quân | Có | Cao | Nước tốt nhất (hoặc một biến MultiPV) là nước bắt quân thắng vật chất mà người chơi không đi |
| Bỏ quân không được bảo vệ | Có | Cao (dữ kiện) / Trung bình (kết luận) | "Bị tấn công, 0 quân bảo vệ" là dữ kiện luật cờ chính xác; "là lỗi" cần engine xác nhận |
| Để vua nguy hiểm | Một phần | Trung bình | Chắc chắn khi đối thủ có chiếu hết; ngoài ra khái niệm "nguy hiểm" mờ, cần PO định nghĩa |

## 2. Nguyên tắc chung

1. **Lỗi phải có giá**: mọi lỗi (trừ "chiếu hết" là trường hợp đặc biệt) chỉ được gắn khi chênh lệch đánh giá `loss_cp ≥ ngưỡng`
   (dùng lại `ReviewThresholds.inaccuracy`, mặc định 50 cp). Thí quân có chủ đích mà engine vẫn đánh giá tốt → **không** là lỗi.
2. **Hai nguồn, ghi rõ nguồn**: mỗi dữ kiện mang `source = "engine"` (điểm, PV, depth) hoặc `"rules"` (python-chess, chính xác).
   Kết luận ghi `basis` = các dữ kiện đã dùng.
3. **Không chắc → nói không chắc**: kết quả có 4 trạng thái `detected` / `not_detected` / `not_applicable` / `undetermined`
   (vd. PV quá ngắn, có điểm mate, thiếu phân tích sau nước).
4. **Một nước có thể nhiều lỗi** (vd. treo hậu và bỏ lỡ chiếu hết). Thứ tự hiển thị: chiếu hết → vua nguy hiểm → treo quân →
   bỏ lỡ bắt quân → bỏ quân không bảo vệ.
5. Chỉ dùng hàm luật cờ có sẵn (python-chess + định nghĩa feature Phase 4); không có bộ luật thứ hai.

## 3. Dữ liệu đầu vào

Đã có sẵn trong `GameSession` (không tốn thêm):
- `before`: `EvidencePackage` thế **trước** nước người chơi (người chơi đến lượt): best move, eval, PV.
- `after`: `EvidencePackage` thế **sau** nước người chơi (đối thủ đến lượt): best move của đối thủ, eval, PV.
- `fen_before`, `move_uci`, `fen_after`.

Bổ sung đề xuất (tuỳ chọn, chi phí thêm Stockfish):
- **E1. MultiPV = 3 cho `before`** — để biết có nước bắt quân thắng vật chất ngoài nước #1 không. Chi phí: ~1,5–2× thời gian lần
  phân tích `before`. Chỉ cần cho "bỏ lỡ bắt quân" mức đầy đủ.
- **E2. `searchmoves` cho một nước cụ thể** — vd. hỏi Stockfish "nếu đối thủ bắt quân ở e5 thì điểm bao nhiêu?" để xác nhận quân
  không được bảo vệ có thật sự mất được hay là "quân độc". Mỗi lần ~1 lần phân tích nông (đề xuất depth 12). Chỉ chạy khi bước
  luật cờ đã tìm thấy ứng viên. `EngineConfig`/`StockfishAdapter` cần thêm tham số `root_moves` (python-chess `analyse(..., root_moves=[…])`).

## 4. Khối dùng chung

### 4.1 Vật chất dọc PV (`material_along_pv`)
Tái dựng PV của `after` (đã có ở Evidence Builder) và tính chênh lệch vật chất (P1 N3 B3 R5 Q9, như D-030) theo góc nhìn người
chơi tại từng nửa nước. **Điểm ổn định** = vị trí đầu tiên trong PV mà 2 nửa nước tiếp theo không có nước bắt quân (hoặc cuối PV).
`material_delta = vật chất(điểm ổn định) − vật chất(fen_after)`.
Nếu PV < 4 nửa nước và vẫn đang có bắt quân → `undetermined` (horizon).

### 4.2 Quân bị đe dọa (`en_prise_pieces`, luật cờ)
Với mỗi quân X của người chơi (trừ vua) trong một thế cờ:
- `attackers` = quân đối phương tấn công ô X (python-chess `attackers`, giống attack map Phase 4: pseudo, bỏ ghim, không x-ray);
- `defenders` = quân cùng màu bảo vệ X (defense map Phase 4);
- X là **ứng viên đe dọa** nếu `attackers > 0` và (`defenders = 0` **hoặc** có kẻ tấn công giá trị thấp hơn X).
Ghi rõ giới hạn: bỏ qua ghim, x-ray, chiếu bắt buộc → chỉ là ứng viên, engine phải xác nhận.

## 5. Quy tắc phát hiện từng lỗi

Ký hiệu: `best` = eval thế trước (nước tốt nhất), `after_eval` = eval sau nước người chơi, cùng góc nhìn người chơi;
`loss_cp` như `review.py` hiện tại; `T` = ngưỡng (mặc định `inaccuracy` = 50 cp).

### 5.1 Bỏ lỡ chiếu hết — `missed_mate`
- **detected** nếu `best` là `mate +N` (người chơi chiếu hết được) **và** nước người chơi ≠ best move **và** `after_eval` không còn là
  `mate` có lợi cho người chơi.
- Nếu `after_eval` vẫn `mate +M` với `M > N`: **không** là lỗi, ghi dữ kiện "vẫn chiếu hết được nhưng chậm hơn (N → M)".
- Giới hạn đề xuất: `N ≤ 5` (depth 16 tìm chiếu hết ngắn đáng tin; chiếu hết dài có thể chưa được thấy ổn định).
- Bằng chứng: `before.best_line` (PV dẫn tới chiếu hết, kiểm bằng python-chess `is_checkmate()` ở cuối PV nếu PV đủ dài).

### 5.2 Treo quân — `hanging_piece`
- Điều kiện engine: `loss_cp ≥ T` (hoặc `after_eval` chuyển sang `mate` có lợi cho đối thủ) **và** nước đầu PV của `after`
  (nước tốt nhất của đối thủ) là **nước bắt quân** **và** `material_delta ≤ −2` (mất ≥ 2 điểm vật chất tại điểm ổn định, tức ít nhất
  một quân nhẹ hoặc đổi chất).
- Điều kiện luật cờ (để gọi đúng tên "treo"): quân bị bắt ở nước đầu PV là **ứng viên đe dọa** (4.2) trong `fen_after`.
- Phân biệt:
  - quân bị bắt chính là quân vừa đi → "đi quân vào ô bị bắt";
  - quân khác, trước nước đi không bị đe dọa → "nước đi làm lộ quân" (vd. rút quân bảo vệ, mở đường);
  - quân đã bị đe dọa từ trước → "không cứu quân đang bị tấn công".
- Nếu engine thắng vật chất nhưng nước đầu PV **không** phải bắt quân (vd. chiếu đôi, bắt đôi rồi mới bắt) → nhãn chung
  `material_loss` ("đối thủ có biến thắng vật chất"), **không** gọi là treo quân và **không** gán tên đòn chiến thuật (thuộc
  Tactical Detector, Phase 6a).

### 5.3 Bỏ lỡ bắt quân — `missed_capture`
- **detected** nếu `loss_cp ≥ T` **và** nước người chơi không phải nước bắt quân đó **và** tồn tại nước bắt quân `c` trong `fen_before`
  thỏa:
  - `c` là best move của `before` (mức tối thiểu, không tốn thêm), **hoặc** `c` thuộc MultiPV với eval cách best ≤ `T` (cần E1);
  - vật chất dọc PV của `c` (4.1, áp cho `before.best_line`) ≥ +2 cho người chơi.
- Bằng chứng luật cờ kèm theo: quân bị bắt là ứng viên đe dọa của đối phương trong `fen_before`.
- Nếu người chơi bắt **quân khác** kém hơn → vẫn detected, ghi "đã bắt X thay vì Y".

### 5.4 Để vua nguy hiểm — `king_danger`
Hai mức, ghi rõ mức nào:
- **Mức chắc chắn (`forced_mate_against`)**: `after_eval` = `mate −N` (đối thủ chiếu hết được) và `best` không phải `mate` bất lợi
  cho người chơi. Bằng chứng: PV của `after`.
- **Mức có điều kiện (`king_attack`)** — [TBD, cần PO định nghĩa "nguy hiểm"]. Đề xuất: `loss_cp ≥ T` **và** trong 4 nửa nước đầu
  PV của `after` đối thủ chiếu ≥ 1 lần **và** ít nhất một chỉ số king safety (Phase 4) xấu đi do nước người chơi:
  `zone_attacked_squares` tăng, `legal_escape_squares` giảm, hoặc tốt che vua (3 ô trước vua) rời chỗ.
  Không dùng điểm tổng hợp; chỉ liệt kê chỉ số đã đổi (đúng D-028).
- Nước chiếu đầu PV và các chỉ số king safety là dữ kiện luật cờ chính xác; kết luận "nguy hiểm" là quy ước.

### 5.5 Bỏ quân không được bảo vệ — `undefended_piece`
- Bước 1 (luật cờ, không cần engine): trong `fen_after`, liệt kê quân người chơi có `attackers > 0` và `defenders = 0` mà **trước**
  nước đi không ở trạng thái đó (tức nước đi tạo ra tình huống) — hoặc vẫn ở trạng thái đó và người chơi không xử lý.
- Bước 2 (engine xác nhận): với mỗi ứng viên, nước bắt quân đó của đối thủ phải:
  - là nước đầu PV của `after` (không tốn thêm), **hoặc**
  - (cần E2) `searchmoves=[bắt quân]` cho eval của đối thủ ≥ eval best của đối thủ − `T` (bắt được mà không bị phạt).
- Cả hai bước đạt → **detected**. Chỉ đạt bước 1 → không phải lỗi; có thể hiển thị dưới dạng dữ kiện "quân X bị tấn công, không
  được bảo vệ, nhưng engine không cho thấy bắt được có lợi" (quân độc / có đòn phản công).
- Trùng với 5.2: nếu cùng quân đã có `hanging_piece` thì gộp, không báo hai lần (dữ kiện "0 quân bảo vệ" đưa vào bằng chứng của 5.2).

## 6. Mô hình dữ liệu (đề xuất)

File mới `movetrace/game/mistakes.py` (Python thuần, không Qt/Stockfish trong test — dùng `EvidencePackage` giả như `game_fakes.py`).

```python
@dataclass(frozen=True)
class Fact:
    id: str                 # vd "rules.attackers.e5", "engine.after.pv[0]"
    source: str             # "engine" | "rules"
    text_data: dict         # dữ kiện nguyên văn: ô, quân, số attackers/defenders, eval, depth, pv...

@dataclass(frozen=True)
class MistakeFinding:
    kind: str               # missed_mate | hanging_piece | material_loss | missed_capture | king_danger | undefended_piece
    status: str             # detected | not_detected | not_applicable | undetermined
    level: str | None       # vd king_danger: forced_mate_against | king_attack
    squares: tuple[str, ...]
    facts: tuple[Fact, ...] # mọi dữ kiện dùng để kết luận
    notes: tuple[str, ...]  # giới hạn, lý do undetermined

def detect_mistakes(review: MoveReview, before: EvidencePackage, after: EvidencePackage | None,
                    extra: EngineProbe | None = None, thresholds: ReviewThresholds = ...) -> list[MistakeFinding]
```
- `EngineProbe` (giao diện cho E1/E2) được tiêm từ `GameSession`; `None` → chạy mức tối thiểu, các bước cần probe trả `undetermined`
  thay vì đoán.
- `MoveReview` thêm trường `mistakes: tuple[MistakeFinding, ...] = ()` (mặc định rỗng → hành vi cũ không đổi).
- `report.py` thêm câu theo template cố định cho từng `kind`, chỉ chèn ô/quân/SAN/điểm lấy từ `facts` (cùng tinh thần
  `check_narration`, D-034).

Ví dụ câu hiển thị:
- "Bỏ lỡ chiếu hết: Qh7# chiếu hết sau 1 nước (engine, depth 16)."
- "Treo quân: Mã e5 bị Tốt d6 tấn công, 0 quân bảo vệ; biến của engine: dxe5 … (mất 3 điểm vật chất, −2.85)."

## 7. Chi phí & hiệu năng
| Mức | Stockfish thêm mỗi lượt | Lỗi phủ được |
|---|---|---|
| Tối thiểu (không E1/E2) | 0 | Đủ 5 lỗi ở dạng "engine thấy ngay ở PV #1" |
| + E1 MultiPV 3 cho `before` | ~+50–100% lần phân tích `before` | Bỏ lỡ bắt quân khi nước bắt không phải #1 |
| + E2 searchmoves | ~0–3 lần depth 12 | Xác nhận quân không bảo vệ khi PV không bắt nó |

Đề xuất làm **mức tối thiểu trước**, đo trên ván thật, rồi PO quyết có bật E1/E2.

## 8. Giới hạn đã biết
- Horizon/độ sâu: depth 16 có thể bỏ sót biến dài; PV bị cắt ngắn → `undetermined`.
- Hai lần tìm kiếm độc lập có sai số (đã có ghi chú trong `review.py`).
- Attack/defense pseudo (bỏ ghim, không x-ray) → chỉ dùng làm ứng viên, không tự kết luận.
- "Vua nguy hiểm" mức `king_attack` là quy ước, có thể dương tính giả/âm tính giả.
- Thế cờ có trường FEN giả định (đứt mạch, D-039) → nhận xét chỉ chạy khi mạch liền, như hiện tại.
- Không nhận diện tên đòn (fork, pin, skewer…) — thuộc Tactical Detector (Phase 6a).

## 9. Kế hoạch kiểm thử
- Unit test thuần với `EvidencePackage` giả: mỗi lỗi ≥ 3 thế cờ dương tính + ≥ 2 âm tính quan trọng (thí quân đúng, quân độc,
  chiếu hết chậm hơn nhưng vẫn thắng, đổi quân ngang giá, PV ngắn → undetermined).
- Integration test (marker `integration`, Stockfish thật) với bộ FEN cố định cho từng lỗi.
- Bảo toàn: CLI 8 FEN × 6 chế độ byte-identical; test `review.py` cũ không đổi.
- Kiểm tay trên ván thật với bot chess.com (sau khi D-039 đã kiểm thật).

## 10. Câu hỏi cho PO
1. Ngưỡng `T` cho "là lỗi": dùng chung 50 cp hay riêng từng loại? Ngưỡng vật chất 2 điểm có phù hợp?
2. Định nghĩa "vua nguy hiểm" ngoài trường hợp chiếu hết bắt buộc: chấp nhận đề xuất 5.4 hay chỉ giữ mức chắc chắn?
3. Bật E1 (MultiPV 3) / E2 (searchmoves) ngay hay chỉ mức tối thiểu?
4. Hiển thị "quân không được bảo vệ nhưng engine không xác nhận" như dữ kiện, hay ẩn?
5. Giới hạn chiếu hết `N ≤ 5` có phù hợp?
6. Phạm vi: chỉ trong theo dõi ván (desktop) hay cũng đưa vào CLI (cần nhập nước người chơi + FEN)?

## 11. Cài đặt thực tế (D-040) và chỗ lệch thiết kế

Mức đã làm: **tối thiểu** (§7) — không chạy thêm Stockfish. E1 (MultiPV) và E2 (searchmoves) **chưa làm**, chờ PO trả lời §10 câu 3.

| Mục | Thiết kế | Cài đặt | Lý do |
|---|---|---|---|
| Mô hình | `Fact(id, source, text_data)`, `MistakeFinding` | `Fact(id, source, data)`; `MistakeFinding(kind, status, level, squares, facts, notes)`; `detect_mistakes(review, before, after, thresholds)` trả đúng 6 finding theo thứ tự `KINDS` | Đổi tên trường cho rõ; luôn có đủ 6 loại để biết loại nào đã kiểm |
| Gắn vào kết quả | `MoveReview.mistakes` | `MoveReview.mistakes` + `mistakes_error`; điền bởi `GameSession` (không phải `review_move`, hàm cũ giữ nguyên); `GameSession(mistakes=None)` tắt | Lỗi khi phát hiện không làm mất nhận xét nước |
| `EngineProbe` (E1/E2) | Tham số tiêm vào | Không có | Mức tối thiểu; thêm sau nếu PO bật |
| Điểm ổn định vật chất (§4.1) | Vị trí đầu tiên mà 2 nửa nước tiếp theo không bắt quân; PV < 4 nửa nước còn bắt quân → undetermined | Tìm nước bắt quân/phong cấp ĐẦU TIÊN trong `capture_window_plies` (4) nửa nước đầu PV; điểm ổn định = vị trí đầu tiên SAU nước đó mà `quiet_plies` (2) nửa nước tiếp theo yên tĩnh (hoặc cuối PV nếu kết thúc ván). Không có nước bắt quân trong cửa sổ: PV ≥ 4 nửa nước → vật chất không đổi; PV ngắn hơn → undetermined | Định nghĩa gốc ổn định ngay tại vị trí đầu với biến kiểu "chiếu → vua chạy → bắt xe" nên bỏ sót mất vật chất (test `test_material_loss_when_first_move_is_not_a_capture`) |
| Tiêu chí "có giá" khi có điểm mate | §2.1, §5.2 | Có giá khi mất thế chiếu hết có lợi, hoặc chuyển sang bị chiếu hết bắt buộc; thế trước đã bị chiếu hết bắt buộc → không chấm (các lỗi cần "giá" thành `not_applicable`) | Không quy đổi mate ra cp (như `review.py`) |
| Treo quân khi thế trước có chiếu hết | — | Vẫn kiểm (một nước có thể vừa bỏ lỡ chiếu hết vừa treo hậu, §2.4). Khi đối thủ có chiếu hết bắt buộc → `hanging_piece`/`material_loss` = not_applicable, báo ở `king_danger` | Tránh báo trùng |
| `material_loss` | Nhãn phụ trong 5.2 | Loại riêng thứ 6 trong `KINDS` | Để trạng thái của nó rõ ràng |
| `undefended_piece` trùng `hanging_piece` | Gộp | `undefended_piece` = not_applicable kèm ghi chú; dữ kiện 0 quân bảo vệ nằm trong `rules.exposure_after` của treo quân | — |
| `undefended_piece` bước 1 | Quân bị tấn công, 0 bảo vệ do nước đi tạo ra hoặc vẫn để nguyên | Cả hai, phân biệt bằng `level`: `created_by_move` / `left_undefended` | — |
| `king_attack` (5.4) | zone_attacked_squares tăng, legal_escape_squares giảm, tốt che vua rời chỗ | Chỉ dùng zone_attacked_squares (đếm ô) và tốt che vua (3 ô ngay trước vua); **không** dùng legal_escape_squares | Trước nước đi vua đến lượt, sau nước đi là giá trị giả định (đổi lượt) → hai số không cùng cơ sở |
| `missed_capture` khi người chơi bắt quân khác | Ghi "đã bắt X thay vì Y" | `level = "other_capture"` + câu hiển thị | — |
| Câu hiển thị | Template cố định | `report.finding_text` / `mistakes_text`; mọi ô/quân/nước/điểm lấy từ `facts`. Lỗi detected (⚠), undetermined (?), danh sách "Không phát hiện", và dữ kiện "quân bị tấn công không được bảo vệ nhưng engine không bắt" (mặc định Dev cho §10 câu 4: hiển thị như dữ kiện, ghi rõ không kết luận là lỗi). Nước trùng nước tốt nhất → không in phần kiểm tra lỗi (giữ nguyên văn bản cũ) | — |

Ngưỡng/quy ước **[Mặc định Dev, chờ PO chốt]** (`MistakeThresholds`): `loss_cp` = ngưỡng `inaccuracy` của nhận xét (50 cp);
`material_points` 2; `max_mate_moves` 5; `king_attack` bật; `king_attack_plies` 4; `quiet_plies` 2; `capture_window_plies` 4.

Giới hạn thêm: khi nước tốt nhất của engine không phải nước bắt quân thì "bỏ lỡ bắt quân" không được kiểm sâu hơn (cần E1);
quân không được bảo vệ mà engine không bắt ở nước đầu PV không được xác nhận (cần E2); kiểm thử độ chính xác trên ván thật chưa làm.
