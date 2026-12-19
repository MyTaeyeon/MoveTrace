# Theo dõi ván qua mascot (Desktop) — thiết kế

Trạng thái: **READY FOR QA**. Quyết định: D-039 (CLAUDE.md §F). Chưa kiểm trên chess.com thật; chưa có PO nghiệm thu.

## 1. Phạm vi
Khi người chơi (PO) đánh với bot trên chess.com, mỗi lần **bấm mascot** (vào lượt mình, sau khi bot đi), MoveTrace:
chụp vùng bàn cờ → nhận diện (chessimg2pos, D-037) → suy ra các nước đã đi kể từ lần bấm trước → nhận xét nước người chơi vừa đi
so với nước tốt nhất → phân tích thế cờ hiện tại (pipeline hiện có) → hiển thị trên panel của mascot; giải thích Phase 5 xem khi bấm
"Xem giải thích".

Không làm: chụp định kỳ, thao tác/tự động hoá trên chess.com, gửi dữ liệu ra ngoài máy, nhập PGN, xem lại ván, Web UI cho ván,
LLM, Tactical Detector. Không đổi CLI, Web UI, `EvidencePackage`, `FeatureReport`, schema giải thích (dữ liệu mới nằm trong
`movetrace/game/`, không serialize ra schema công khai nào).

## 2. Kiến trúc
```
movetrace/game/            (Python thuần, không Qt — test không cần Qt/Stockfish/model)
  inference.py   suy ra nước: lùi k nước + đi tiếp f nước khớp vị trí quân nhận diện được
  tracker.py     GameTracker: các đoạn liền mạch, nguồn gốc từng trường FEN (suy ra / giả định), MoveRecord, Observation
  review.py      MoveReview + ReviewThresholds (ngưỡng quy ước, cấu hình được)
  mistakes.py    phát hiện lỗi của nước người chơi (D-040, docs/technical-design-mistake-detection.md)
  session.py     GameSession: ảnh -> recognize -> tracker -> review -> analyze/explain; mọi lỗi -> TurnReport
  report.py      văn bản cho panel mascot
movetrace/desktop/         (chỉ phần này import PySide6)
  capture.py         RegionSelection (lớp phủ chọn vùng trên mọi màn hình), grab_region (QScreen.grabWindow -> PNG bytes)
  game_controller.py GameController: hỏi màu, chọn vùng, ẩn cửa sổ khi chụp, thread nền, phát AppEvent(ANALYSIS, …)
  app.py             nhấp mascot = chụp khi đang theo dõi ván; chuột phải mascot / nút "Ván cờ ▾" = menu ván; --engine
  mascot/panel.py    vùng kết quả ván + nút Phân tích lượt này / Xem giải thích / Ván cờ ▾
  mascot/overlay.py  thêm tín hiệu chuột phải; mascot/controller.py thêm idle_message
```
Phân tích dùng nguyên `movetrace.app.analyze` / `explain` (EngineConfig mặc định, depth 16). Nhận diện dùng `ModelManager` của
server nhúng (dùng chung model với Web UI).

## 3. Suy ra nước đi (`inference.py`) — [Mặc định Dev, chờ PO chốt]
- So khớp **chỉ vị trí quân** (ảnh không cho biết lượt, quyền nhập thành…). Các trường khác của FEN tính bằng python-chess từ lịch sử.
- Một cách giải thích = lùi `undo` nước cuối (takeback) rồi đi `f` nước hợp lệ; chi phí = `undo + f`; chỉ xét chi phí nhỏ nhất.
  Giới hạn: `f ≤ 2` (nước người chơi + nước bot), `undo ≤ 6`. Nhập thành, bắt tốt qua đường, phong cấp (kể cả phong cấp dưới) được
  bao hàm vì dùng nước hợp lệ của python-chess.
- Đúng 1 cách → nhận. ≥ 2 cách → **mơ hồ**, không tự chọn, NGOẠI TRỪ một quy tắc phân xử hẹp: takeback thuần hoà chi phí với "hai
  bên đi lui quân về đúng chỗ cũ" (vd. lùi Nf3 Nc6 so với Ng1 Nb8) → chọn takeback **chỉ khi** mọi cách khớp cho cùng vị trí quân,
  lượt đi, quyền nhập thành, ô bắt tốt qua đường (chỉ có thể khác bộ đếm nửa nước/số nước); báo cáo luôn ghi chú điều này.
  Thiếu quy tắc này thì mọi takeback 2 nước không bắt quân/không đi tốt đều bị coi là mơ hồ.
- Không cách nào → **đứt mạch**.

## 4. Đứt mạch / mơ hồ (`tracker.py`)
Bắt đầu **đoạn mới** từ vị trí quân nhận diện được; không chấm các nước đã qua; vẫn phân tích thế cờ hiện tại. Giả định:
đến lượt người chơi; quyền nhập thành = quyền mà vua/xe còn ở ô gốc **và** chưa mất ở thế cờ sớm nhất trong phạm vi takeback của
đoạn trước (takeback có thể khôi phục quyền nên chỉ quyền mất từ trước phạm vi đó mới là dữ kiện); không có ô bắt tốt qua đường;
bộ đếm nửa nước = 0; số nước = số nước đã biết. Báo cáo liệt kê **mọi** trường là giả định:
`side_to_move`, `fullmove_number` (giả định suốt đoạn), `castling` (khi còn quyền nào), `en_passant` (chỉ ở gốc đoạn và chỉ khi về
hình học có thể có), `halfmove_clock` (đến nước tốt/bắt quân đầu tiên của đoạn).
Vị trí quân không tạo được thế cờ hợp lệ (thiếu vua, bên không đến lượt bị chiếu…) hoặc **số quân vượt mức có thể đạt bằng phong
cấp** (Stockfish 19 từ chối các thế này) → lỗi "có thể nhận diện sai", **không đổi trạng thái ván**.

## 5. Nhận xét nước người chơi (`review.py`)
Chỉ khi mạch liền và có nước của người chơi trong các nước vừa suy ra (nước gần nhất). Dữ liệu: `EvidencePackage` của thế trước
nước đó (nước tốt nhất + đánh giá, thường lấy từ cache của lần bấm trước) và của thế sau nước đó (thêm một lần chạy Stockfish).
- Trùng nước tốt nhất → "trùng nước tốt nhất của engine" (không trừ hai lần tìm kiếm cho nhau).
- Chênh lệch = đánh giá cp (góc nhìn người chơi) của nước tốt nhất − đánh giá sau nước người chơi, cùng độ sâu; âm → 0 kèm ghi chú
  sai số giữa hai lần tìm kiếm.
- Phân loại theo `ReviewThresholds` **[Mặc định Dev, chờ PO chốt]**: < 50 cp chênh lệch nhỏ; ≥ 50 thiếu chính xác; ≥ 100 sai
  lầm; ≥ 300 sai lầm nghiêm trọng. Văn bản luôn ghi đây là quy ước.
- Có điểm chiếu hết ở một phía → không quy đổi, không phân loại. Nước kết thúc ván → chỉ nêu dữ kiện luật cờ (chiếu hết/hoà).
- Phát hiện lỗi (D-040): bỏ lỡ chiếu hết, để vua nguy hiểm, treo quân, mất vật chất, bỏ lỡ bắt quân, bỏ quân không được bảo vệ —
  suy ra từ chính hai `EvidencePackage` trên + luật cờ, không chạy thêm Stockfish. Chi tiết: `docs/technical-design-mistake-detection.md` §11.

## 6. Hành vi desktop
- **Ván mới** (menu ván): hỏi Trắng/Đen (Hủy = không làm gì) → lớp phủ chọn vùng (kéo chuột; Esc/chuột phải = hủy; hủy mà chưa
  có vùng cũ → không bắt đầu). Ván bắt đầu từ thế cờ chuẩn. Quân người chơi được coi là ở phía dưới (mặc định chess.com); hướng
  model đoán chỉ dùng để cảnh báo khi mâu thuẫn.
- **Nhấp mascot** khi đang theo dõi ván = chụp + phân tích (không có ván: mở/đóng panel như cũ). Đang bận → bỏ qua.
- **Chụp:** ẩn mascot + panel (luôn) và cửa sổ MoveTrace (nếu đè lên vùng), chờ 250 ms [Mặc định Dev], chụp, hiện lại. Ảnh chỉ ở
  bộ nhớ. Kết quả hiện trên panel (giữ đến lượt sau), mascot: success / warning (đứt mạch, mơ hồ, giả định, cảnh báo nhận diện,
  chưa đến lượt) / error.
- **Menu ván** (chuột phải mascot, hoặc nút "Ván cờ ▾"): Phân tích lượt này · Xem giải thích · Theo dõi ván mới… · Chọn lại vùng
  bàn cờ… · Kết thúc ván. Vùng chỉ nhớ trong phiên chạy (không lưu QSettings).
- Stockfish: `--engine` → `$MOVETRACE_STOCKFISH` → PATH (như CLI). Thiếu → lỗi dễ hiểu trên panel.
- Chưa đến lượt người chơi (vd. bot chưa đi) → vẫn nhận xét nước vừa đi nếu có, không đề xuất nước, nhắc bấm lại.

## 7. Giới hạn
- **Chưa kiểm trên chess.com thật.** Đã chạy end-to-end thật trên Windows 11 (Qt windows, scale 125 %) với ảnh bàn cờ tổng hợp hiển
  thị trên màn hình + model chessimg2pos thật + Stockfish 19: chụp đúng vùng/DPI, mascot đè lên bàn cờ không lọt vào ảnh, chuỗi
  nước/takeback/đứt mạch/giải thích hoạt động. Trên ảnh tổng hợp đó model đọc sai Hậu trắng thành Xe ở mọi lượt (bị chặn bởi kiểm
  tra số quân) — độ chính xác trên chess.com chưa biết.
- Nhận diện sai mà vẫn ra một thế cờ hợp lệ có thể bị hiểu là đứt mạch (đoạn mới sai) hoặc, hiếm hơn, khớp một nước hợp lệ khác.
- Bỏ bấm từ một lượt trở lên (> 2 nửa nước) → luôn đứt mạch. Takeback quá 6 nửa nước → đứt mạch.
- Bàn cờ bị lật (không phải quân người chơi ở dưới), ảnh động/hiệu ứng quân đang di chuyển, popup che bàn cờ: chưa xử lý riêng.
- Mỗi lượt chạy Stockfish 1–2 lần (depth 16); tắt app giữa lúc phân tích có thể để Stockfish chạy đến khi xong/timeout.
- Không lưu lịch sử ván khi thoát app.

## 8. Việc tiếp theo đề xuất
Kiểm thử trên Windows + chess.com thật với bộ ảnh có nhãn; PO chốt ngưỡng và quy tắc phân xử takeback; tùy chọn xác nhận tay khi
đứt mạch; xuất PGN của ván đã theo dõi; Web UI xem lại ván; xử lý bàn cờ lật; Tactical Detector/LLM theo roadmap.
