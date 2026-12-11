# MoveTrace — Technical Design: Chess.com Screenshot → FEN (P6-IN)

> **Cập nhật 2026-12-11 (D-037):** PO chọn tích hợp thư viện ngoài `chessimg2pos==0.2.1` thay cho thuật toán nhận diện nội bộ (M0).
> Phần nhận diện dưới đây là lịch sử; luồng hiện hành xem README (mục Web UI) và `movetrace/ui/recognition.py`.

> Trạng thái: **READY FOR PO DESIGN REVIEW** · Ngày: 2026-12-10 · Chỉ là thiết kế, **chưa có code, chưa commit**.
> Nhãn: `[VERIFIED]` đã kiểm thực tế trong phiên này · `[PROPOSED]` đề xuất · `[UNVERIFIED]` chưa kiểm chứng (cần spike/PO) · `[DECISION]` cần PO quyết.

## 0. Tóm tắt (đọc phần này trước)
- Đây là thay đổi **đầu vào**. Pipeline hiện tại (Validator → Engine → Evidence → Features → Explain) **không bị sửa**: tính năng mới chỉ sinh ra một chuỗi FEN rồi gọi đúng `validate_fen` + `analyze/explain` như hiện nay. [PROPOSED]
- Giao diện đề xuất: **một trang web cục bộ tối giản** (stdlib `http.server`, bind `127.0.0.1`, HTML+JS thuần, không framework, không DB), lệnh mới `movetrace-ui`. CLI `movetrace "<FEN>"` giữ nguyên 100%. [DECISION D-A]
- Nhận diện: **thuật toán tất định** (Pillow + numpy; tìm lưới bàn cờ, template matching theo từng ô), không LLM, không model ML trong MVP. Điểm khó nhất là **nguồn template quân cờ** (bản quyền sprite chess.com) → đề xuất *hiệu chuẩn từ screenshot thế cờ ban đầu do chính người dùng cung cấp* thay vì đóng gói sprite. [DECISION D-B]
- **Không đoán**: mỗi ô có điểm tin cậy + biên (margin); ô không chắc → trạng thái `uncertain`, **chặn** việc tạo FEN cho tới khi người dùng sửa/chụp lại. Hướng bàn cờ nếu không đọc được chắc chắn → **bắt buộc người dùng chọn** (không có mặc định ngầm).
- Phát hiện quan trọng khi khảo sát: **màu ô không phân biệt được hướng bàn cờ** (a1 và h8 đều là ô tối; xoay 180° giữ nguyên màu ô góc dưới-trái) → cần tín hiệu khác (nhãn tọa độ) hoặc xác nhận người dùng (§4).
- Mặc định `w` + `KQkq` **gần như luôn không hợp lệ** với thế giữa ván (vua đã nhập thành/xe đã đi). Thiết kế đề xuất: hiện đỏ từng quyền sai + lý do, **chặn phân tích**, kèm nút "Áp dụng gợi ý" do người dùng bấm; không tự sửa ngầm (§7). [DECISION D-E]
- **Chưa có thí nghiệm nhận diện nào được chạy** (không có screenshot chess.com trong repo/môi trường). Toàn bộ độ chính xác nhận diện là `[UNVERIFIED]` → Milestone M0 là spike bắt buộc, cần PO cung cấp ảnh mẫu.

## 1. Đã khảo sát thực tế `[VERIFIED]`
| Hạng mục | Kết quả |
|---|---|
| Giao diện hiện tại | `movetrace/cli.py` (50 dòng, argparse, 1 đối số vị trí `fen` + cờ `--json/--features/--explain/--depth/--multipv/--timeout/--engine`). Không có server/UI. |
| Điểm tích hợp | `movetrace/app.py`: `analyze(fen, cfg)`, `analyze_with_features(...)`, `explain(...)` nhận **chuỗi FEN**. Lõi đã là library ⇒ UI mới gọi thẳng được, không đụng module cũ. |
| Validator hiện có | `movetrace/validator.py::validate_fen(fen) -> chess.Board`: kiểm FEN (rỗng/dài/parse), `board.status()`, và chiếu hết/hòa bí → `InvalidFenError / InvalidPositionError / GameOverError`. |
| Dependencies hiện tại | `chess>=1.11,<2`, `pydantic>=2.6,<3`. Python 3.12+ (dev 3.13). Test: 301 pass (+8 integration) theo CLAUDE.md §H (không chạy lại trong phiên này). |
| Môi trường | Có sẵn `numpy 2.5.3`, `Pillow 13.0.0`, `onnxruntime 1.29` (cài hệ thống, **chưa phải dependency dự án**); **không có** OpenCV, tkinter, Flask/Streamlit/Gradio, tesseract. `pip download opencv-python-headless` chạy được (wheel 5.1.0.95) nhưng **chưa cài/chưa thử**. |
| Ảnh mẫu chess.com | **Không có** trong repo hoặc môi trường. Không truy cập chess.com để lấy ảnh. |

Thử nghiệm với `validate_fen` (python-chess 1.11.2, venv cô lập), kết quả thực tế:
| FEN (rút gọn) | Kết quả |
|---|---|
| Chỉ 2 vua + `KQkq` | **Từ chối**: "quyền nhập thành không khớp vị trí vua/xe" |
| `r3k2r/…/R3K1R1 w KQkq` (xe trắng ở g1) | **Từ chối** (cùng lỗi) |
| Tốt trắng e4, lượt Đen, ep `e3` | **Chấp nhận**, nhưng `board.fen()` chuẩn hoá thành `- 0 1` (python-chess bỏ ô ep nếu không có tốt nào bắt được) |
| Lượt Trắng + ep `e3`, hoặc ep `e6` với lượt Đen/tốt sai | **Từ chối** ("ô en passant không hợp lệ") |
| Thế cờ khởi đầu `KQkq` | Chấp nhận, FEN không đổi |

Hệ quả thiết kế: (1) validator hiện có **đã bắt** quyền nhập thành sai và ep sai, nhưng chỉ báo một câu chung, **không nói quyền nào sai** ⇒ cần bộ kiểm tra tiền xử lý chi tiết ở UI (§7); (2) ep "hợp lệ cấu trúc" có thể bị python-chess âm thầm bỏ khi không có nước bắt ⇒ UI phải báo "ô ep này không ảnh hưởng phân tích" thay vì để người dùng tưởng đã có hiệu lực (§6).

## 2. Phạm vi & nguyên tắc
Theo brief §2: chỉ screenshot chess.com, 1 ảnh = 1 thế cờ; không PGN/video/nhiều ảnh; không suy luận lịch sử; không đổi Engine/Evidence/Feature/Explanation; không LLM.
Nguyên tắc thiết kế:
1. **Fail-closed**: thiếu chắc chắn ⇒ không có FEN ⇒ không gọi Engine.
2. **Không sửa ngầm**: mọi thay đổi so với giá trị nhận diện/mặc định đều do người dùng thực hiện, hiển thị, và ghi nguồn gốc (`provenance`).
3. **Tách 3 mức xác nhận** (brief §5), luôn hiển thị riêng, không gộp:
   - **L1 Cấu trúc**: FEN parse được + `validate_fen` qua.
   - **L2 Nhất quán với thế quân**: quyền nhập thành khớp vua/xe, ô ep khớp tốt, bên không đến lượt không đang bị chiếu…
   - **L3 Đúng lịch sử ván**: **luôn "chưa xác minh"** — hệ thống không có dữ liệu để chứng minh; UI và tài liệu không bao giờ dùng chữ "đã xác minh" cho L3.
4. FEN-input cũ: không sửa file cũ; thêm module mới; golden-test byte-identical (§11).

## 3. Giao diện (câu hỏi 1) `[DECISION D-A]`
| Phương án | Ưu | Nhược | Đánh giá |
|---|---|---|---|
| **A. Web cục bộ stdlib** (`http.server` + HTML/JS thuần) — *đề xuất* | 0 dependency web; **dán ảnh bằng Ctrl+V** từ clipboard (workflow chụp màn hình tự nhiên); nút/checkbox/dropdown/canvas sẵn có; chạy local, không cloud; test API được bằng stdlib | Có một phần JS (giữ mỏng: toàn bộ logic kiểm tra nằm ở Python, JS chỉ hiển thị) | **Chọn** |
| B. Streamlit/Gradio | Nhanh dựng | Cây dependency lớn; ít kiểm soát; giấy phép từng gói `[UNVERIFIED]`; khó test tất định | Loại |
| C. Tkinter | stdlib | **Không import được trong môi trường hiện tại** `[VERIFIED]` ⇒ không test được trong CI/cloud; dán ảnh clipboard kém | Loại |
| D. Chỉ CLI mở rộng (`--image`, `--turn`, `--castling`…) | Ít code nhất | Không có "nút" như brief yêu cầu; không xem/sửa ô nhận sai được | Không đáp ứng brief; có thể là bổ sung sau |
| E. Electron/web app đầy đủ | — | Vượt phạm vi | Loại |

Đề xuất chi tiết A:
- Lệnh mới `movetrace-ui` (entry point mới trong `pyproject.toml`, **không** thêm cờ vào `movetrace` để giữ nguyên public interface CLI). `[DECISION D-A2]`: hoặc `movetrace --ui`.
- Server: `ThreadingHTTPServer` bind `127.0.0.1` cổng ngẫu nhiên/`--port`, in URL; không CORS; kiểm `Host`/`Origin` (chống DNS-rebinding/CSRF); giới hạn body (vd 10 MB), giới hạn số pixel ảnh (Pillow `MAX_IMAGE_PIXELS`), chỉ nhận PNG/JPEG/WebP; không nhận đường dẫn file từ client.
- API (JSON; ảnh gửi dạng raw body `image/*`, tránh multipart vì `cgi` đã bị gỡ khỏi Python 3.13):
  - `POST /api/recognize` (ảnh [+ crop/profile/orientation tuỳ chọn]) → `BoardReading`
  - `POST /api/check` (placement + `FenMetadata`) → `MetadataReport` + `fen` (nếu qua L1/L2)
  - `POST /api/analyze` (`fen`) → gọi `app.explain(...)`/`analyze(...)` nguyên trạng, trả JSON/text như hiện nay.
- Wireframe (ASCII):
```
┌───────────────────────────────────────────────────────────────────────────┐
│ MoveTrace — Phân tích từ screenshot chess.com                             │
├─────────────────────────────┬─────────────────────────────────────────────┤
│ ① ẢNH                       │ ② BÀN CỜ NHẬN DIỆN (xác nhận)               │
│ [Dán Ctrl+V] [Chọn file]    │  ┌ bàn cờ dựng lại từ kết quả (8x8) ┐       │
│ ảnh + lưới phủ mờ           │  │ ô ⚠ uncertain viền vàng; ô user=✎ │       │
│ [Kéo chỉnh khung bàn cờ]    │  └───────────────────────────────────┘       │
│ ☐ Lưới khớp bàn cờ (bắt buộc)│  Hướng: (•) Trắng ở dưới ( ) Đen ở dưới     │
│ Hồ sơ giao diện: [neo-green▾]│   nguồn: tự phát hiện (0.98) | bạn chọn    │
│                             │  Click ô → chọn quân/trống (đánh dấu ✎)      │
│                             │  [Chụp/crop lại]   ☐ Tôi đã đối chiếu bàn cờ │
├─────────────────────────────┴─────────────────────────────────────────────┤
│ ③ METADATA  (không đọc được từ ảnh; badge cho biết nguồn)                 │
│ Lượt đi:  (•) Trắng (w)  ( ) Đen (b)                       [mặc định]     │
│ Nhập thành: ☑ K  ☑ Q  ☑ k  ☑ q                             [mặc định KQkq]│
│   ⛔ K: vua trắng không ở e1 (đang ở g1)        ⛔ q: không có xe đen ở a8 │
│   [Áp dụng gợi ý: bỏ K,q]  (người dùng bấm, ghi nhận)                      │
│ En passant: [ − không có ▾ ]   (chỉ liệt kê ô khả dĩ theo thế quân)       │
│ Halfmove clock: [ 0 ]  (mặc định kỹ thuật, KHÔNG đọc từ ảnh)               │
│ Fullmove number: [ 1 ] (mặc định kỹ thuật, KHÔNG đọc từ ảnh)               │
├───────────────────────────────────────────────────────────────────────────┤
│ ④ KIỂM TRA   L1 Cấu trúc ✔  L2 Nhất quán ⛔ (2)  L3 Lịch sử: CHƯA xác minh│
│ FEN: 4k3/…/… w KQkq - 0 1                                                 │
│ [ Phân tích ]  ← bị khoá cho tới khi L1+L2 ✔ và đã xác nhận bàn cờ/hướng   │
└───────────────────────────────────────────────────────────────────────────┘
```

## 4. Nhận diện bàn cờ & quân (câu hỏi 2, 3) `[PROPOSED; độ chính xác UNVERIFIED]`
### 4.1 Phương án
| Phương án | Local | Chi phí | Tất định | Giới hạn | Đánh giá |
|---|---|---|---|---|---|
| **1. Hình học + template matching theo hồ sơ giao diện (Pillow+numpy)** — *đề xuất* | ✔ | 0 (CPU, ~ms–chục ms/ảnh) | ✔ | Chỉ chạy trên các piece set/board theme đã có hồ sơ; ảnh nén mạnh/overlay làm giảm điểm | **Chọn cho MVP** |
| 2. CNN nhỏ (ONNX) phân loại ô | ✔ (onnxruntime) | Cần dữ liệu huấn luyện + vòng đời model | Suy luận tất định, nhưng độ tổng quát khó cam kết | Cần tập ảnh gắn nhãn; piece set có bản quyền/giấy phép phức tạp | Spike dự phòng (nếu 1 thất bại) |
| 3. Thư viện/model nhận diện bàn cờ có sẵn (vd các dự án open-source) | Tuỳ | Tuỳ | Tuỳ | Phần lớn nhắm bàn cờ vật lý/ảnh khác; giấy phép & độ chính xác **chưa kiểm** | Không đánh giá được trong phiên này `[UNVERIFIED]` |
| 4. LLM/vision API | ✘ (cloud) | Trả phí | ✘ | Có thể bịa quân; trái nguyên tắc dự án & brief | **Loại** |

### 4.2 Nguồn template quân cờ `[DECISION D-B]` — rủi ro lớn nhất
Phương án 1 cần ảnh mẫu 12 loại quân. Các lựa chọn:
- **B1 (đề xuất) Hiệu chuẩn từ ảnh thế cờ ban đầu của chính người dùng**: người dùng chụp 1 ảnh chess.com ở thế khởi đầu (Trắng ở dưới) → hệ thống cắt 32 ô, học 12 template (+ màu hai ô nền + glyph tọa độ), lưu **cục bộ** thành "hồ sơ" (`~/.movetrace/profiles/…`), chuẩn hoá theo kích thước ô nên đổi zoom vẫn dùng lại được. Ưu: không đóng gói tài sản có bản quyền, tự khớp đúng theme/độ phân giải của người dùng. Nhược: thêm một bước thiết lập một lần mỗi theme; thế khởi đầu có vua/hậu mỗi màu chỉ trên **một** màu ô (e1 tối, d1 sáng) → template phải dựa trên *mặt nạ tiền cảnh* (trừ màu nền đã biết), giả định này cần kiểm ở M0.
- B2 Đóng gói sprite chess.com: nhanh nhất nhưng **rủi ro bản quyền/ToS** `[UNVERIFIED — cần PO/pháp lý]`; chỉ dùng nếu PO có giấy phép.
- B3 Piece set mã nguồn mở thay thế: không khớp ảnh chess.com thật ⇒ không đáp ứng scope.
- Phạm vi theme MVP `[DECISION D-C]`: 1 bộ quân + 1 màu bàn mặc định của chess.com (tên/điểm khác biệt cần PO xác nhận bằng ảnh thật; tôi **chưa xác minh** theme mặc định hiện hành). Các theme khác = hồ sơ do người dùng hiệu chuẩn.

### 4.3 Các bước (thuần hàm, mỗi bước kiểm thử độc lập)
1. **Nạp ảnh**: Pillow, áp EXIF orientation, chuyển RGB (alpha → nền trắng), kiểm kích thước tối thiểu (ô ≥ ~24 px, nếu nhỏ hơn → lỗi "ảnh độ phân giải thấp", không đoán).
2. **Định vị bàn cờ**: (a) tự động: mặt nạ theo hai màu ô của hồ sơ (dung sai) → tìm hình vuông lớn nhất có chu kỳ 8×8, tinh chỉnh biên bằng chiếu hàng/cột; (b) dự phòng bắt buộc: người dùng kéo khung trong UI. Luôn hiển thị lưới phủ lên ảnh và **yêu cầu tick "lưới khớp"**. Chỉ hỗ trợ khung **trục thẳng** (không phối cảnh/nghiêng — screenshot phẳng).
3. **Chia 64 ô** theo biên đã tinh chỉnh (làm tròn theo ranh giới `round(i·S/8)` để không lệch tích luỹ khi ảnh không chia hết cho 8); lấy mẫu vùng giữa ô (không dính nhãn tọa độ/viền highlight), chuẩn hoá về kích thước cố định (vd 64×64) → độc lập zoom/retina.
4. **Ô trống/có quân**: so mặt nạ khác biệt với màu nền ước lượng cho từng ô (nền lấy từ các góc ô; highlight nước vừa đi/ô chọn làm đổi màu nền nên không dùng màu cố định).
5. **Phân loại**: tương quan chuẩn hoá (NCC) của mặt nạ tiền cảnh với 12 template → top-1, top-2.
6. **Confidence & quyết định** (§5).
7. **Hướng bàn cờ + ánh xạ** (§4.4).

### 4.4 Hướng bàn cờ và ánh xạ toạ độ
- Chess.com chỉ lật 180° (không xoay 90°); "bàn cờ bị xoay" = Đen ở dưới.
- **Phát hiện** `[VERIFIED về logic cờ]`: màu ô **không** phân biệt hai hướng (a1 và h8 cùng là ô tối) ⇒ không dùng được. Tín hiệu dùng: **glyph tọa độ** (số 1–8 / chữ a–h chess.com vẽ trong ô; hồ sơ học glyph từ ảnh hiệu chuẩn; chỉ cần phân biệt "1" vs "8" ở ô dưới-trái, kèm kiểm chéo với chữ "a" vs "h" ở ô dưới-phải). Vị trí chính xác của nhãn theo cài đặt hiển thị chess.com `[UNVERIFIED]`.
- **Quy tắc**: nếu glyph khớp một hướng với độ tin cậy ≥ ngưỡng và hướng còn lại thấp rõ rệt → `orientation.source="auto"`; ngược lại (người dùng tắt tọa độ, ảnh mờ) → `orientation.value=null`, **UI bắt buộc chọn** "Trắng ở dưới/Đen ở dưới"; không đặt mặc định. Mọi trường hợp đều hiển thị hướng hiện tại và có nút lật; không dùng heuristic "vua ở phía nào" (sai trong tàn cuộc).
- **Ánh xạ** (hàng/cột ảnh 0-index từ trên-trái → ô cờ; `file`, `rank` 0-index với a1=(0,0)):
  - Trắng ở dưới: `file = col`, `rank = 7 − row`.
  - Đen ở dưới: `file = 7 − col`, `rank = row`.
  Hàm thuần, kiểm bằng test bảng 64 ô × 2 hướng.

## 5. Biểu diễn confidence & xử lý không chắc (câu hỏi 4) `[PROPOSED]`
```
SquareReading { square: "e4", label: "wP"|…|"empty"|"uncertain",
                score: 0.0–1.0 (NCC top-1), margin: score − score_top2,
                top2: label, source: "auto"|"user", notes: [..] }
BoardReading  { grid_box, scale, profile_id, profile_version,
                orientation: { value: "white_bottom"|"black_bottom"|null, source: "auto"|"user", score },
                squares[64], uncertain_squares[], thresholds_version }
```
- Ngưỡng `score ≥ τ_score` **và** `margin ≥ τ_margin` ⇒ chấp nhận; ô trống cần `fg_ratio ≤ τ_empty` rõ ràng. Cặp quân dễ lẫn (B/P, Q/K, N/…): dùng `margin` chứ không chỉ điểm tuyệt đối. Giá trị ngưỡng `[TBD]` — hiệu chỉnh ở M0/M2 trên tập ảnh thật, **cố định và version hoá** (`thresholds_version`), kiểm bằng test; ưu tiên **thiên về từ chối** (tăng `uncertain`) hơn là nhận sai.
- Board confidence = quy tắc "tất cả ô đạt" (không trung bình hoá để che ô xấu).
- Có ≥1 `uncertain` ⇒ **không dựng FEN**; UI tô viền ô đó và cho: (a) chụp/crop lại; (b) người dùng đặt quân/trống bằng tay (`source:"user"`, hiển thị ✎ và đếm số ô sửa tay). `[DECISION D-D]` có cho phép (b) không? Đề xuất: cho phép, vì đó là dữ liệu do người dùng cung cấp rõ ràng, không phải đoán của hệ thống.
- Tính vô hướng/float chỉ nằm trong đối tượng `BoardReading` mới (không vào `EvidencePackage`).
- Kiểm chéo mềm sau nhận diện (cảnh báo, **không** tự sửa): số vua ≠ 1/bên, tốt ở hàng 1/8, >8 tốt/>16 quân → đưa vào cảnh báo trước khi qua `validate_fen`.
- Che khuất/overlay (mũi tên, quân đang kéo, popup, premove, ô highlight) → thường làm giảm `score`/`margin` ⇒ `uncertain`; không có đường nào "đoán lấp".

## 6. UI metadata (câu hỏi 5)
| Trường | Điều khiển | Mặc định | Hiển thị nguồn |
|---|---|---|---|
| Lượt đi | 2 radio Trắng/Đen | `w` | badge "mặc định"; đổi → "bạn chọn" |
| Nhập thành | 4 checkbox độc lập K,Q,k,q | cả 4 bật (`KQkq`) | badge "mặc định"; đổi → "bạn chọn"; mỗi ô có icon ⛔ + lý do khi không hợp lệ (§7) |
| En passant | dropdown: `− không có` + **chỉ các ô khả dĩ** | `-` | khả dĩ = theo thế quân + lượt (bên không đến lượt có tốt vừa "đi 2 ô": ô ep trống, ô xuất phát trống, tốt đối phương ở ngay trước ô ep); ô không khả dĩ không chọn được, có tooltip lý do |
| Halfmove clock | ô số (≥0) | `0` | badge xám **"mặc định kỹ thuật — không đọc từ ảnh"** |
| Fullmove number | ô số (≥1) | `1` | như trên |

- Đổi lượt đi khi đang chọn ep ⇒ **không tự xoá**; ep chuyển trạng thái ⛔ "không khớp lượt", yêu cầu người dùng chọn lại (nhất quán nguyên tắc không sửa ngầm).
- Khi ep hợp lệ cấu trúc nhưng **không có tốt nào bắt được** (python-chess sẽ chuẩn hoá thành `-`, `[VERIFIED]` §1) ⇒ ℹ️ "ô ep này không ảnh hưởng phân tích".
- Hệ quả mặc định: `halfmove=0` nghĩa là luật 50 nước coi như vừa được reset; `fullmove=1` chỉ mang tính nhãn. Ghi chú ngắn cạnh ô.
- Dòng chữ cố định dưới khối metadata: "Metadata chưa được đối chiếu với lịch sử ván cờ (ảnh tĩnh không đủ dữ liệu)."

## 7. Quy tắc kiểm tra mặc định `w` & `KQkq` (câu hỏi 6)
Module `metadata_check` (thuần, không I/O) chạy **trước** `validate_fen`, cho từng quyền (placement lấy từ nhận diện + sửa tay):
| Quyền | Điều kiện hợp lệ (cờ tiêu chuẩn) | Thông báo lỗi (ví dụ) |
|---|---|---|
| `K` | vua trắng ở e1 **và** xe trắng ở h1 | "K: vua trắng không ở e1 (đang ở g1)" / "K: không có xe trắng ở h1" |
| `Q` | vua trắng ở e1 và xe trắng ở a1 | tương tự |
| `k` | vua đen ở e8 và xe đen ở h8 | tương tự |
| `q` | vua đen ở e8 và xe đen ở a8 | tương tự |
Quy tắc phối hợp:
1. Mặc định `KQkq` được **tính toán, không áp thẳng**: UI hiển thị 4 hộp tick, quyền sai tô đỏ + lý do cụ thể.
2. Bất kỳ quyền sai nào ⇒ nút **Phân tích bị khoá**, danh sách lỗi nằm ngay trên nút. **Không** tự bỏ tick.
3. Nút "Áp dụng gợi ý" (người dùng bấm): bỏ đúng các quyền sai; hành động được ghi vào `provenance` ("user_applied_suggestion"). Người dùng cũng có thể tự bỏ tick.
4. `[DECISION D-E]` Đánh đổi: với thế giữa ván, đa số lần đều phải bấm 1 nút ⇒ ma sát UX. Phương án thay thế: (E2) tự bỏ tick quyền sai + banner "đã tự bỏ K, q vì …, bấm để khôi phục" — thông báo rõ nên vẫn thoả "không sửa mà không thông báo", nhưng trái với tinh thần "không âm thầm đổi mặc định". Đề xuất E1 (chặn + gợi ý), E2 nếu PO ưu tiên tốc độ.
5. Lượt đi `w`/`b`: kiểm **bên không đến lượt đang bị chiếu** (L2) → báo "Trắng đến lượt nhưng vua Đen đang bị chiếu" và đề nghị đổi lượt (không tự đổi).
6. Sau các kiểm tra trên, ghép FEN → gọi **nguyên trạng** `validate_fen` (L1 + lưới an toàn thứ hai; đã kiểm thực tế nó bắt quyền nhập thành/ep sai, §1). Bất kỳ lỗi nào ⇒ không gọi engine; thông báo lỗi tiếng Việt hiện có được giữ.
7. Qua L1+L2 vẫn hiển thị "L3: chưa xác minh lịch sử" — ví dụ vua e1+xe h1 nhưng thực tế đã đi rồi quay lại: hệ thống không thể biết.
8. Chess960/nhập thành tuỳ biến: ngoài phạm vi (nhất quán rủi ro #7 của CLAUDE.md).

## 8. Kiến trúc module, API nội bộ, data flow (câu hỏi 7)
Module mới (gói con, **không sửa** module cũ; `app.py`, `cli.py`, `validator.py`, `schema*.py` giữ nguyên):
```
movetrace/screenshot/            # cần extra [vision]: pillow, numpy
  imageio.py     load_image(bytes) -> RGBImage            (giới hạn, EXIF)
  profile.py     Profile, calibrate_from_start(img), load/save profile
  locate.py      locate_board(img, profile, hint_box?) -> GridBox
  grid.py        split_squares(img, box) ; map_to_square(row,col,orientation)
  classify.py    classify_square(patch, profile) -> SquareReading
  orientation.py detect_orientation(img, box, profile) -> Orientation
  reading.py     SquareReading / BoardReading (pydantic)
  recognize.py   recognize(img_bytes, profile, overrides) -> BoardReading
movetrace/fen_builder.py         placement_from_squares(...), build_fen(placement, FenMetadata) -> str
movetrace/metadata_check.py      FenMetadata, check_metadata(placement, meta) -> MetadataReport
movetrace/ui/server.py           HTTP + 3 endpoint (§3)
movetrace/ui/static/{index.html,app.js,app.css}
movetrace/ui/cli.py              entry point movetrace-ui
```
Data flow:
```
 Screenshot (PNG/JPEG, paste/file)
        │
        ▼
 imageio.load_image ──► locate_board (auto + kéo khung)  ──► GridBox ──[người dùng tick "lưới khớp"]
        │                                                        │
        ▼                                                        ▼
 orientation.detect (auto | bắt buộc user)           split_squares → 64 patch
        │                                                        │
        └──────────────► map_to_square ◄─────────────────────────┘
                              ▼
                 classify_square ×64 → BoardReading {squares, uncertain[]}
                              ▼
        ┌── uncertain ≠ ∅ ? ── có ──► UI: chụp lại / sửa tay (source=user)  ─┐
        │ không                                                              │
        ▼◄───────────────────────────────────────────────────────────────────┘
   [người dùng xác nhận bàn cờ + hướng]
        ▼
   UI metadata controls (FenMetadata: turn, castling, ep, halfmove, fullmove + provenance)
        ▼
   metadata_check (L2, báo lỗi từng quyền/ep/chiếu)  ── lỗi ─► UI chặn, người dùng sửa
        ▼
   fen_builder.build_fen  →  validate_fen (L1, hiện có)  ── lỗi ─► UI hiển thị, KHÔNG gọi Engine
        ▼
   FEN str  ═══►  app.explain / analyze  (hiện có, không đổi)  → Engine → Evidence → Features → Explain
```
- `FenMetadata` { `turn`, `castling:{K,Q,k,q}`, `ep: str|None`, `halfmove`, `fullmove`, `provenance: {field: default|user|user_applied_suggestion}` }.
- `build_fen` là hàm thuần; test bất biến: `build_fen(placement, defaults)` luôn dùng đúng 6 trường FEN, không nội suy.
- Provenance **chỉ nằm trong UI/response mới**, **không** vào `EvidencePackage`/`ExplainBundle`. `[DECISION D-F]` nếu PO muốn đính kèm "nguồn gốc FEN" vào output phân tích thì đó là thay đổi schema ⇒ cần duyệt riêng; mặc định: không.
- Hồ sơ giao diện lưu ngoài repo (thư mục người dùng) — không có tài sản chess.com trong repo (trừ khi D-B2 được duyệt).

## 9. Chiến lược kiểm thử (câu hỏi 8)
| Tầng | Nội dung |
|---|---|
| Unit thuần | `map_to_square` (64 ô × 2 hướng, bảng cứng); `split_squares` ảnh kích thước không chia hết cho 8; `build_fen`; `check_metadata` (tham số hoá: từng quyền × vị trí vua/xe, lỗi kép, Chess960-like → từ chối, ep khả dĩ/không khả dĩ, chiếu bên không đến lượt, đổi lượt khi có ep); ngưỡng quyết định (`score`/`margin` biên) |
| **Round-trip tổng hợp** (không cần ảnh chess.com) | Trình dựng ảnh **bằng Pillow, sprite tự vẽ** (không dùng tài sản chess.com) → sinh ảnh từ FEN ngẫu nhiên/FEN đặc biệt (phong cấp nhiều hậu, 3 xe cùng hàng, ep, nhập thành, thế khởi đầu, chỉ 2 vua) → hiệu chuẩn từ thế khởi đầu cùng style → nhận diện → so placement. Biến thể: cả 2 hướng, scale 0.5×–3×, offset/viền/nền ngoài bàn cờ, highlight ô, JPEG chất lượng thấp, nhiễu/blur nhẹ. Kỳ vọng: không bao giờ **nhận sai trong khi báo chắc chắn** (đo "sai-mà-tự-tin"=0), lỗi chỉ được phép là `uncertain` |
| Âm tính | Che 1 ô bằng khối màu/mũi tên/quân đang kéo → phải `uncertain`, không có FEN; ảnh không phải bàn cờ; ảnh quá nhỏ; hướng không đọc được → buộc người dùng chọn; hai hướng đối nghịch khi nhãn tọa độ mơ hồ |
| **Ảnh thật chess.com** (golden) | Bộ ảnh PO cung cấp + FEN chuẩn do PO/người dùng xác nhận bằng mắt (yêu cầu ≥ ~30 ảnh: khởi đầu, giữa ván, tàn cuộc, 2 hướng, có highlight/mũi tên/coordinates bật-tắt, ≥2 độ phân giải/zoom). `[DECISION D-G]` có commit ảnh vào repo không (bản quyền/riêng tư)? Mặc định: để ngoài repo, test đánh dấu `@pytest.mark.screenshot` và bỏ qua khi thiếu |
| Metadata không hợp lệ (E2E API) | `/api/check` với `KQkq` + thế giữa ván → trả đúng danh sách quyền sai + lý do, `fen=null`; xác nhận **không** có lời gọi Engine (mock `StockfishAdapter`, đếm lời gọi = 0) |
| UI | Test API bằng `http.client` trên server cổng 0; kiểm header bảo mật (Host/Origin), giới hạn kích thước. Smoke test trình duyệt (Playwright đã có sẵn trong môi trường nhưng chưa là dependency dự án) = tuỳ chọn |
| **Regression FEN cũ** | (1) 301 test hiện có pass không sửa; (2) golden: CLI text + `--json/--features/--explain` trên cùng bộ FEN, output **byte-identical** với baseline commit hiện tại (7834532), như các phase trước; (3) `git diff --stat` các file đóng băng (`app.py, cli.py, validator.py, schema*.py, evidence.py…`) = rỗng; (4) cài `pip install -e .` **không** có extra `[vision]` → `movetrace "<FEN>"` vẫn chạy (import ảnh chỉ khi dùng UI) |
| Chất lượng nhận diện | Báo cáo tỉ lệ: đúng / `uncertain` / sai-mà-tự-tin, trên cả bộ tổng hợp và bộ thật; tiêu chí ở §11 |

## 10. Dependencies, license, rủi ro (câu hỏi 9)
Dependencies đề xuất (extra `[vision]`, tách khỏi lõi): `Pillow` (HPND) và `numpy` (BSD-3) — giấy phép ghi theo hiểu biết chung `[UNVERIFIED trong phiên này, cần rà trước khi chốt]`. Không cần OpenCV/torch/onnxruntime trong MVP (OpenCV chỉ cân nhắc nếu định vị bàn cờ bằng numpy không đạt ở M0). UI: không thêm dependency. Lõi hiện tại (`chess`, `pydantic`) không đổi. (Ghi chú sẵn có: GPL của python-chess/Stockfish khi phân phối, rủi ro #5 CLAUDE.md.)

| # | Rủi ro / giới hạn | Mức | Giảm thiểu |
|---|---|---|---|
| R1 | Độ chính xác nhận diện chưa từng được đo | Cao | M0 spike với ảnh thật; không cam kết số liệu trước đó |
| R2 | Bản quyền sprite chess.com / ToS | Cao | B1 (hiệu chuẩn phía người dùng), không commit asset; PO/pháp lý duyệt nếu muốn B2 |
| R3 | Chess.com đổi giao diện/theme ⇒ hồ sơ cũ sai | TB | Hồ sơ có `profile_version`; điểm thấp ⇒ `uncertain`, không sai thầm |
| R4 | Overlay: mũi tên, highlight, quân đang kéo, premove, popup | TB | Nền ước lượng theo ô; điểm thấp ⇒ uncertain; hướng dẫn người dùng chụp ảnh sạch |
| R5 | Hướng bàn cờ khi tắt tọa độ | TB | Bắt buộc chọn tay; hiển thị rõ |
| R6 | Người dùng tick "đã xác nhận" mà không nhìn (human factors) | TB | Dựng lại bàn cờ cạnh ảnh để so mắt; không thể loại bỏ hoàn toàn |
| R7 | Metadata đúng cấu trúc nhưng sai lịch sử (L3) | Cố hữu | Luôn nhãn "chưa xác minh"; không tuyên bố xác minh |
| R8 | Thế cờ giữa ván cho ra eval khác nếu halfmove/ep/castling sai | TB | Hiển thị rõ nguồn mặc định; ghi chú ảnh hưởng |
| R9 | Ngưỡng `τ` overfit tập nhỏ | TB | Tách tập hiệu chỉnh/tập kiểm; version hoá ngưỡng |
| R10 | Server cục bộ: DNS-rebinding/CSRF, ảnh phình (decompression bomb) | TB | Bind loopback, kiểm Host/Origin, giới hạn size/pixel, chỉ định dạng cho phép |
| R11 | Screenshot màn hình retina/zoom/dark theme/JPEG artefact | TB | Chuẩn hoá theo ô, test scale 0.5–3×, nén JPEG trong test |
| R12 | JS làm UI khó test | Thấp | Logic ở Python; JS chỉ render |

Giả định: người dùng đồng ý bước hiệu chuẩn một lần (D-B1); screenshot là ảnh phẳng, bàn cờ trục thẳng, bàn cờ nhìn thấy đầy đủ; cờ tiêu chuẩn; môi trường chạy local.

## 11. Milestone & tiêu chí nghiệm thu (câu hỏi 10)
| M | Nội dung | Nghiệm thu |
|---|---|---|
| **M0** Spike nhận diện (không merge vào lõi) | PO cung cấp ≥ 30 ảnh + FEN đúng. Thử định vị lưới + hiệu chuẩn B1 + NCC; đo số liệu; xác nhận vị trí/hình dạng nhãn tọa độ và theme mặc định | Báo cáo số liệu: tỉ lệ đúng/uncertain/sai-tự-tin, thời gian; **kết luận go/no-go** cho phương án 1 (nếu no-go → đề xuất CNN/phương án khác để PO quyết). Chưa đụng repo chính |
| **M1** Lõi thuần (không ảnh) | `fen_builder`, `metadata_check`, `FenMetadata`, `map_to_square` + test | Tất cả bảng test §9 tầng unit pass; mặc định `w/KQkq` cho báo lỗi đúng từng quyền; 301 test cũ + golden CLI cũ không đổi; 0 dòng đổi ở file đóng băng |
| **M2** Nhận diện offline (thư viện, chưa UI) | `screenshot/*`, hồ sơ hiệu chuẩn, `BoardReading`, ngưỡng | Round-trip tổng hợp: 0 trường hợp "sai-mà-tự-tin" trên toàn bộ biến thể; che ô ⇒ `uncertain`; ảnh thật (nếu có) đạt ngưỡng PO đặt (đề xuất: **0 sai-tự-tin**, tỉ lệ ảnh nhận đủ 64 ô ≥ ngưỡng `[TBD, PO]`) |
| **M3** Server + API | `movetrace-ui`, 3 endpoint, an toàn cơ bản | Test API pass; Host/Origin/size/format bị từ chối đúng; `/api/analyze` trả kết quả **giống hệt** CLI cho cùng FEN; không gọi Engine khi L1/L2 lỗi (mock) |
| **M4** Giao diện web | Dán/chọn ảnh, kéo khung, xác nhận lưới, sửa ô, hướng, các nút metadata, badge mặc định, khoá nút Phân tích | Checklist thủ công + (tuỳ chọn) Playwright: mọi điều khiển §6/§7 hoạt động; không có thay đổi metadata nào không hiển thị; hướng bắt buộc chọn khi auto thất bại |
| **M5** Hardening & QA độc lập | Bộ ảnh thật đầy đủ, fuzz ảnh, tài liệu README, cập nhật CLAUDE.md | QA độc lập PASS; README có cảnh báo L3 & hướng dẫn hiệu chuẩn; PO nghiệm thu |

## 12. Danh sách quyết định cần PO phê duyệt
| ID | Quyết định | Đề xuất |
|---|---|---|
| D-A | Giao diện = web cục bộ stdlib (thay vì Streamlit/Tkinter/CLI-flags) | Chấp thuận A |
| D-A2 | Entry point mới `movetrace-ui` hay cờ `movetrace --ui` | Entry mới (không đổi CLI cũ) |
| D-B | Nguồn template: B1 hiệu chuẩn từ thế khởi đầu của người dùng / B2 đóng gói sprite (cần giấy phép) | B1 |
| D-C | Phạm vi theme MVP: 1 theme mặc định (PO xác nhận bằng ảnh) + hồ sơ do người dùng hiệu chuẩn | Có |
| D-D | Cho phép người dùng sửa tay từng ô (đánh dấu ✎) | Có |
| D-E | Xử lý `KQkq` không hợp lệ: E1 chặn + gợi ý / E2 tự bỏ + banner | E1 |
| D-F | Provenance FEN chỉ ở UI, không vào Evidence/Explain schema | Chỉ UI |
| D-G | Ảnh golden chess.com có commit vào repo không | Không (để ngoài repo) |
| D-H | Thêm extra dependency `[vision]` (Pillow, numpy), tuỳ chọn OpenCV nếu M0 cần | Chấp thuận Pillow+numpy |
| D-I | Ngưỡng chấp nhận nhận diện (ưu tiên: 0 sai-mà-tự-tin; tỉ lệ ảnh nhận đủ) | PO chốt sau M0 |
| D-J | Có làm thêm CLI headless `movetrace-img <ảnh>` (không UI) sau này không | Hoãn |
| D-K | Cho phép M0 chạy với ảnh PO cung cấp trước khi duyệt phần còn lại | Có |

## 13. Đã kiểm vs chỉ đề xuất
**Đã kiểm:** cấu trúc CLI/app/validator hiện tại; hành vi `validate_fen` với quyền nhập thành/ep sai (6 FEN, python-chess 1.11.2 trong venv cô lập); python-chess chuẩn hoá ep không có nước bắt; thư viện có/không trong môi trường; `pip download` OpenCV hoạt động; không có tkinter; lập luận màu ô không phân biệt hướng.
**Chưa kiểm (đề xuất/giả định):** mọi thứ liên quan đến ảnh chess.com thật — độ chính xác nhận diện, theme mặc định, vị trí nhãn tọa độ, khả thi hiệu chuẩn từ thế khởi đầu, ngưỡng, hiệu năng; giấy phép gói và ToS/bản quyền; hành vi Pillow/numpy cụ thể; Playwright/UI. Không chạy lại bộ 301 test trong phiên này (không sửa code).

*Hết. Chờ PO design review; không chuyển sang implementation khi chưa có phê duyệt.*
