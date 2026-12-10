# Báo cáo M0 Hardening — Chặn nhận diện sai-mà-tự-tin (quân kéo, popup/che khuất)

**Trạng thái: PARTIAL — SYNTHETIC ONLY** (và **BLOCKED ON PO DATA**; **NO CLEAN INDEPENDENT HOLDOUT**).
Mã hardening đã xong và sẵn sàng cho QA đọc/chạy lại, nhưng **không có screenshot chess.com thật** nên chưa thể kết luận gì về ảnh thật, và **không tuyên bố Go**. Mọi số liệu dưới đây là ảnh **tổng hợp, sprite tự vẽ**. Không có số liệu ảnh thật nào trong báo cáo này.

Báo cáo này thay thế `REPORT.md` của commit `8352787` (M0 ban đầu). Các số liệu M0 cũ (tập `test` seed 202) **bị loại bỏ vì đã bị dùng để chỉnh logic**.

## 1. Thay đổi trong spike (`spikes/m0_screenshot/`)
| Hạng mục | Thay đổi | Lý do |
|---|---|---|
| Nền ô lệch màu | **Bỏ** quy tắc "lệch ≤ 90 và viền đồng nhất thì coi là highlight". Ô lệch màu nền chỉ hợp lệ nếu khớp màu highlight **đã học** từ một ảnh hiệu chuẩn highlight (`calibrate_highlights`), theo parity ô | Quy tắc cũ cho phép popup màu gần màu ô lọt qua (nguyên nhân 4–6 ô sai-tự-tin của nhóm stress ở M0) |
| Học highlight | `calibrate_highlights` đòi cả một ô sáng và một ô tối, kiểm mô hình lớp phủ trong suốt (`obs = k·nền + (1−k)·T`, cùng T) → popup đục cùng màu cho k≈0 bị từ chối, không học nhầm | Chặn "học popup thành highlight" |
| Hình học quân | Sau khi khớp, quân phải đúng tâm ô (lệch trọng tâm ≤ 2,0 px/48) và đúng cỡ (≤ 7,5%) so với template (`geometry_off`) | Phát hiện quân kéo lệch tâm/phóng to |
| Mực lạ | Vùng nhãn tọa độ **không còn bị loại cả khối góc 16×16**, chỉ loại *vết glyph* đã học (±2 px, ~36% khối góc); mực ngoài vết đếm là `extra_ink` | Lỗ hổng do holdout1 lộ ra: quân kéo ở đỉnh lưới nằm trong khối góc bị loại |
| Ô trống kề dấu hiệu che | Ô `empty` kề (4 hướng) một ô có `bg_mismatch/ring_nonuniform/extra_ink` → `uncertain` (`adjacent_to_overlay`) | Phủ đúng màu ô không để lộ dấu hiệu trong chính ô đó nhưng lộ ở ô kề |
| Reject | >16 ô uncertain → `status="rejected"` (không xác định được phạm vi lỗi) | Yêu cầu "từ chối toàn ảnh" |
| Cổng placement | `placement.py::placement_field` là cổng duy nhất tạo trường 1 của FEN, ném `BoardNotAccepted` nếu status ≠ ok / còn ô uncertain / hướng chưa rõ / hướng mâu thuẫn | "Không tạo FEN khi còn ô chưa xác định"; **xác nhận của người dùng không thay thế** việc từ chối |
| Chỉ số | Thêm chỉ số **bàn cờ được chấp nhận dù ảnh có quân kéo/popup/mũi tên/che** và **ô bị che mà vẫn tự tin** | Chỉ đếm "ô sai so với nhãn" là chưa đủ (xem §4) |
| Ngưỡng | `THRESHOLDS_VERSION` `m0-0.3`. **Không đổi** TAU_IOU/TAU_MARGIN/TAU_COLOR/BG_TOL/AREA/EXTRA_INK_MAX. Thêm GEOM_*, MAX_FLAGGED, GLYPH_INK_MIN/FOOTPRINT; xóa TINT_*. Test `test_thresholds_are_pinned` khóa các giá trị | Không chỉnh ngưỡng để làm đẹp số liệu |
| Hiệu chuẩn | Cần thêm **ảnh highlight** mỗi theme (một ô sáng + một ô tối được highlight, vd 1.Nf3: g1 tối, f3 sáng). Không có → mọi ô highlight là `uncertain` (fail-closed) | Yêu cầu dữ liệu mới cho PO |

Không sửa `movetrace/`, `tests/`, `pyproject.toml`, README gốc (kiểm bằng `git diff` và test `test_spike_is_isolated`). Không CNN/ONNX/LLM; chỉ Pillow + numpy.

## 2. Quy tắc chấp nhận ảnh (mã: `placement.py`, `recognize.py`)
Một ảnh được dùng để tạo placement **chỉ khi tất cả đều đúng**:
1. **R1** tìm được lưới 8×8 (parity màu ô ≥ 78%, vuông, ô ≥ 24 px). Không → `no_board`/`too_small`.
2. **R2** đủ 64 ô đều xác định; ô `uncertain` ≥ 1 → không placement; > 16 ô → `rejected`.
3. **R3** mỗi ô quân thỏa: IoU ≥ 0,80, biên IoU ≥ 0,06, màu theo độ sáng nội thất rõ, diện tích, **hình học đúng tâm/đúng cỡ**; mỗi ô trống có nền đúng màu ô (hoặc highlight đã học), viền đồng nhất, không mực lạ, không kề ô có dấu hiệu che.
4. **R4** hướng bàn cờ: tự phát hiện (≥ 9/16 glyph) hoặc do người dùng chỉ định; mâu thuẫn → từ chối.
Không đoán quân bị che, quân đang kéo, hay ô không nhận diện được. Việc người dùng nhìn lại bàn cờ là lớp **thêm**, không thay R1–R3.

## 3. Phân tích khả năng phát hiện quân đang kéo (đặc trưng hình ảnh)
Đo trên quân đặt đúng (ảnh synthetic, scale 0,6–2×, JPEG q35–90, blur σ ≤ 1,5, ~870 ô quân; seed riêng 4242, chỉ dùng chỉnh ngưỡng): lệch trọng tâm tối đa **1,41 px/48**, lệch cỡ tối đa **6,7%** (ảnh không mờ mạnh; blur σ cao tới 12,5%).
| Dấu hiệu | Ngưỡng | Phát hiện được | Không phát hiện được |
|---|---|---|---|
| Lệch tâm ô | 2,0 px/48 (~4,2% ô), biên 1,4× so với nhiễu đo | quân kéo lệch ≥ ~4–10% ô khỏi tâm ô | đúng tâm |
| Phóng to | 7,5% (nhiễu đo 6,7%) | ≥ ~12% đáng tin (x1,25 phát hiện 16/16); x1,1 chập chờn | phóng ≤ ~8% đúng tâm |
| Chạm viền/đỉnh ô, quân chạm ô bên | viền không đồng nhất, mực ngoài silhouette ≥ 1,2% ô | vắt qua ranh giới, **đỉnh lưới**, vùng nhãn (ngoài vết glyph) | — |
| Mờ/trong suốt | màu nội thất + IoU | quân kéo trong suốt 170/255: 6/6 ảnh holdout2 + 3 ca test đều bị từ chối | — |
**Không thể phát hiện bằng hình ảnh (giới hạn thông tin, báo riêng, ngoài gate):**
(a) quân kéo **đúng tâm một ô trống, cùng cỡ** = ảnh quân đặt trên ô (6/6 sai-tự-tin ở cả dev và holdout2);
(b) đúng tâm + phóng ~10% (nhiễu đo ~7%): holdout2 0 ô sai nhưng 2/10 bàn được chấp nhận;
(c) tâm quân kéo nằm đúng mép bàn cờ: hơn nửa quân nằm ngoài vùng bàn cờ được phân tích (holdout2 1/10 bàn được chấp nhận, 0 ô sai).
Không có dữ kiện nào cho biết chess.com vẽ quân kéo to hơn/có bóng/đánh dấu ô nguồn hay không (`[UNVERIFIED]`); nếu có, nên thêm làm dấu hiệu.

## 4. Phát hiện trong quá trình làm (trung thực)
1. Ở M0 gốc: 1 ô sai-tự-tin ở nhóm `drag` (dev) và 4–6 ô ở nhóm stress popup màu gần màu ô. Nguyên nhân: quy tắc "highlight theo khoảng cách". Đã bỏ (§1).
2. **holdout1 (seed 9001) cho 0 ô sai-tự-tin nhưng chẩn đoán sau đó cho thấy 2 bàn cờ có quân kéo nằm ở đỉnh lưới vẫn được chấp nhận** (quân kéo lọt vào khối góc ô đã bị loại khỏi phép đo mực lạ). Chỉ số "ô sai so với nhãn" không bắt được lỗi này vì nhãn GT (không gồm quân đang kéo) trùng kết quả đọc. Vì vậy đã thêm chỉ số "chấp nhận dù có che/kéo" và sửa logic.
3. Bộ sinh ban đầu đặt tâm quân kéo ở nhóm "vùng nhãn" đúng mép bàn cờ, nên phần lớn quân nằm ngoài vùng phân tích; đã tách thành nhóm trong phạm vi (quân phần lớn nằm trong bàn cờ) và nhóm giới hạn (c ở trên).
4. Quy tắc nhận glyph bằng NCC trong vùng nhãn đã thử và **bỏ**: đo cho thấy 5,3% glyph thật có NCC < 0,7 và NCC không phân biệt được quân chạm vùng nhãn (xem lịch sử commit/ghi chú); thay bằng loại trừ theo vết glyph.

## 5. Quy trình holdout (và vì sao KHÔNG phải holdout sạch độc lập)
| Vai trò | Nguồn | Dùng chỉnh logic? |
|---|---|---|
| Profile/calibration | `bench.make_profiles`: ảnh thế khởi đầu + 1 ảnh highlight (e2,e3) mỗi theme, tham số cố định | — |
| DEV | seed 101 (`SPLITS["dev"]`) | Có |
| Scratch/đo ngưỡng | seed 4242 (hình học), 4711 (glyph vùng nhãn), seed test 55 | Có (không phải holdout) |
| holdout1 | seed 9001, chạy 1 lần sau freeze `0ae2103` (hash `ec54173c…`) | **Đã tiêu thụ**; lộ lỗi §4.2 → logic đổi → không còn hợp lệ cho logic mới. Lưu ở `results/holdout1_*` + `LOCK_holdout1.json` |
| holdout2 | seed 9002, chạy 1 lần sau freeze `9e78e7b` (hash `4d4a8cce…`, `results/LOCK.json`) | **Không** chỉnh gì sau khi chạy |
Cơ chế: `--freeze` ghi SHA-256 của các file logic (`config, geometry, classify, profile, orientation, recognize, placement, dataset, render, sprites`); `--holdout` từ chối nếu chưa freeze, hash đã đổi, hoặc kết quả holdout đã tồn tại. `bench.py` (báo cáo) không nằm trong hash.
**Giới hạn (không được gọi là độc lập):** cả hai holdout đều do cùng một bộ sinh của cùng tác giả; các họ kịch bản (`drag_at_vertex`, `drag_at_label_zone`, các nhóm `limit_*`, định nghĩa phạm vi min-offset 0,10) được tạo **sau khi** đã thấy lỗi của holdout1/dev nên holdout2 chứa các họ này; chỉ số "chấp nhận dù có che/kéo" cũng được thêm sau holdout1. Seed mới chỉ bảo đảm mẫu chưa được dùng chỉnh logic, không bảo đảm độc lập về thiết kế kịch bản. → **NO CLEAN INDEPENDENT HOLDOUT.**

## 6. Kết quả (SYNTHETIC — không gộp với ảnh thật; chi tiết `results/*.md|json`)
`dev_report.md` (tập chỉnh logic, lạc quan), `holdout2_report.md` (primary), `holdout1_report_PRE_FIX.md` (lịch sử, logic cũ), `dev_extra.md` (cross-theme, reuse profile).

| Chỉ số (gate: không gồm nhóm giới hạn thông tin) | dev (m0-0.3) | **holdout2** (m0-0.3, một lần) | holdout1 (logic cũ m0-0.2, lịch sử) |
|---|---|---|---|
| Ảnh (dòng đánh giá, gồm chấm lại bằng khung thủ công) | 301 dòng (gate; 333 gồm nhóm giới hạn) | **293 dòng** (325 gồm nhóm giới hạn; 317 ảnh gốc) | 271 dòng |
| **Ô sai-mà-tự-tin** | 0 / 17.408 | **0 / 17.024** | 0 / 15.616 |
| Ô đúng | 16.207 (93,10%) | **16.100 (94,57%)** | 14.646 (93,79%) |
| Ô `uncertain` | 1.201 (6,90%) | **924 (5,43%)** | 970 (6,21%) |
| Ô bị che ≥30% (opaque) mà vẫn tự tin | 0 / 408 | **0 / 241** | 0 / 376 |
| **Bàn cờ chấp nhận dù có quân kéo/popup/mũi tên/che** | 0 | **0** | **2** (chẩn đoán sau; chỉ số lúc đó chưa có) |
| Ảnh bị reject / flagged | accepted 115 · flagged 144 · rejected 17 · không lưới 10 + 6 | **accepted 114 · flagged ≤16 ô 146 · rejected >16 ô 10 · không có lưới 8 (`no_board`) + 6 (`too_small`)** | — |
| Ảnh âm tính (không phải bàn cờ, lưới 6/10/12…) bị chấp nhận nhầm | 0/9 | **0/9** | 0/9 |
| Hướng (ảnh có lưới): đúng / unknown / **sai** | 253 / 23 / 0 | **248 / 22 / 0** | 225 / 23 / 0 |
| Sai số lưới (px) | max 4,0 (0,056 ô), TB 0,57 | max 5,75 (0,08 ô; ảnh bị reject), TB 0,57 | max 3,0 |
| **Thời gian/ảnh (profile đã có)** | median 0,16 s · p95 0,26 s | **median 0,18 s · p95 0,25 s · max 0,66 s** | median 0,15 s |
| Cross-theme (profile theme khác) | 12/12 bị từ chối, 0 sai-tự-tin | — | — |
| Reuse profile (calibrate ô 48/80/120 → kiểm ô 56–100 px) | 47/48 ok, 0 sai-tự-tin | — | — |
Hiệu chuẩn một lần/theme ~2 s (không đổi so với M0, không đo lại) + highlight ~0,1 s.

**Theo nhóm (holdout2)** — 0 ô sai-tự-tin và 0 bàn chấp nhận nhầm ở mọi nhóm gate:
| Nhóm | ảnh | ô uncertain | bàn ok-đúng | flagged | reject |
|---|---|---|---|---|---|
| clean | 24 | 0 | 24 | 0 | 0 |
| highlight (màu đã học) | 12 | 0 | 12 | 0 | 0 |
| special / labels_off | 16 / 12 | 0 / 0 | 16 / 12 | 0 | 0 |
| scale 0,5–2,5× | 24 | 2 | 22 | 2 | 0 |
| jpeg q30–90 | 16 | 3 | 15 | 1 | 0 |
| blur σ0,6–2,5 | 16 | 53 | 9 | 3 | 2 (+2 không lưới) |
| small_cell 28–40 px (≤24 px: `too_small`) | 12 | 6 | 4 | 2 | 0 |
| drag: random / cell_edge / at_vertex / at_label_zone / centre_enlarged_big / over_piece_big / offcentre_samescale / translucent | 12/10/14/14/8/8/10/6 | 42/66/88/25/14/10/18/24 | **0 ở tất cả** | 82/82 | 0 |
| arrow | 10 | 71 | 0 | 10 | 0 |
| occlusion_small (khối tối 1–3 ô) | 10 | 98 | 0 | 9 | 1 |
| popup near-color aligned / free (2–6 ô, màu sáng/tối/ô) | 12 / 8 | 55 / 95 | 0 / 0 | 12 / 7 | 0 / 1 |
| popup bán trong suốt | 10 | 109 | 0 | 10 | 0 |
| popup che nhiều ô (≥16) / popup lớn (không tìm được lưới → `no_board`) | 6 / 6 | 115 / — | 0 | 0 / — | 6 / — |
**Nhóm GIỚI HẠN THÔNG TIN (ngoài gate, holdout2):**
| Nhóm | ảnh | ô sai-tự-tin | bàn chấp nhận |
|---|---|---|---|
| limit_drag_exact (cùng cỡ, đúng tâm ô trống) | 6 | **6** | 6 |
| limit_drag_centred_enlarge10 (phóng ~10%, đúng tâm) | 10 | 0 | 2 |
| limit_drag_mostly_outside_board | 10 | 0 | 1 |
| limit_overlay_exact_cell (1 ô bị phủ đúng màu của chính nó) | 6 | **2** | 6 (4 trùng hợp: ô vốn trống) |

**Confusion matrix** (ô, holdout2, ảnh gate; đầy đủ ở `results/holdout2_report.md`): mọi quân đúng nằm trên đường chéo; **không có ô nào đọc nhầm sang lớp khác**; mọi lỗi là `uncertain`.
| GT \ đọc | empty | quân đúng | uncertain |
|---|---|---|---|
| empty | 9.288 | — | 649 |
| P (w/b) | 1.642 / 1.607 | | 72 / 65 |
| N | 420 / 422 | | 8 / 12 |
| B | 416 / 410 | | 19 / 23 |
| R | 476 / 466 | | 14 / 21 |
| Q | 229 / 220 | | 13 / 8 |
| K | 252 / 252 | | 11 / 9 |
Nguyên nhân uncertain (holdout2): `adjacent_to_overlay` 348, `low_iou` 163, `extra_ink` 133, `bg_mismatch` 106, `ring_nonuniform` 95, `geometry_off` 42, `low_margin` 31, `color_ambiguous` 6.

**Sai sót harness đã biết (khai báo):** khi đổi `expect` của các nhóm popup/kéo/mũi tên sang `reject`, bước chấm lại bằng khung thủ công (`evaluate_manual_box`) vô tình bỏ qua các nhóm đó trong lần chạy holdout2 (và dev lúc đó). Đã sửa `bench.py` (không thuộc phạm vi hash logic) và chạy lại **dev** (cột dev ở trên đã gồm các dòng `+manual_box`; 0 ô sai-tự-tin, 0 chấp nhận nhầm). **holdout2 không chạy lại** (đã tiêu thụ), nên thiếu các dòng `+manual_box` cho nhóm popup lớn/che; hành vi đó được kiểm bằng test đơn vị (`box=` khung GT) chứ không bằng holdout.

## 7. Test (spike) và regression
- `pytest spikes/m0_screenshot/tests`: **89 passed, 2 xfailed** (2 xfail strict = giới hạn thông tin: quân kéo cùng cỡ đúng tâm; ô bị phủ đúng màu của chính nó).
- Bao phủ: quân kéo (giữa ô trống/gần biên/gần quân khác/đỉnh lưới/vùng nhãn/trong suốt/phóng to), popup đục (sáng/tối/đúng màu ô, 2–6 ô, lệch khỏi ranh giới ô), popup bán trong suốt, che nhiều ô (reject toàn ảnh), ô kề bị hạ `uncertain`, highlight chưa học (fail-closed) và hiệu chuẩn highlight bị từ chối đúng, **không tạo placement khi còn ô uncertain / hướng chưa rõ / hướng mâu thuẫn**, âm tính, mờ, độ phân giải thấp, sai theme, orientation + lưới, không từ chối nhầm ảnh hợp lệ, khóa ngưỡng, khóa holdout (cần freeze, chạy một lần, hash), seed/split khác nhau, manifest ảnh thật thiếu → `BLOCKED ON PO DATA`.
- Regression gốc: `pytest` (thư mục gốc) **301 passed, 1 skipped**; `git diff 8352787` trên `movetrace/ tests/ pyproject.toml README.md` rỗng. Không đổi CLI/pipeline nên không cần so sánh output CLI.

## 8. Giới hạn còn tồn tại
1. **Ảnh thật: chưa có gì.** Mọi kết luận chỉ cho synthetic. Hành vi thật của chess.com (quân kéo, highlight, mũi tên, nhãn tọa độ, premove, check đỏ trên vua) là `[UNVERIFIED]`; highlight lạ (đỏ/xanh) sẽ thành `uncertain` (an toàn nhưng làm giảm tỉ lệ chấp nhận).
2. Giới hạn thông tin §3 và `limit_overlay_exact_cell`: không thể loại bỏ bằng hình ảnh; cần hướng dẫn chụp (không kéo quân, không popup) và/hoặc dấu hiệu bổ sung từ ảnh thật.
3. Dấu hiệu "phóng to" nằm sát nhiễu đo (6,7% vs 7,5%); chỉ tin cậy từ ~12%.
4. Tỉ lệ chấp nhận ảnh hợp lệ không hoàn hảo: blur σ ≥ 1 và ô 28–40 px thường bị từ chối (an toàn); JPEG/scale đôi khi `extra_ink`.
5. Vùng nhãn vẫn còn một vết glyph (~36% khối góc) không bị đếm mực lạ; mảnh quân kéo nhỏ chỉ rơi trong vết đó và phần còn lại nằm ngoài bàn cờ không phát hiện được.
6. Sprite tự vẽ: mức tách hình dạng quân, độ nhiễu cỡ/trọng tâm, ngưỡng đều **chưa kiểm** với sprite chess.com; ngưỡng hình học có thể phải đo lại.
7. Hai holdout không độc lập (§5). Hiệu chuẩn cần thêm ảnh highlight; hướng bàn cờ cần nhãn tọa độ hoặc người dùng chọn.

## 9. Go / No-Go
**Không kết luận Go** (quyết định thuộc PO, cần ảnh chess.com thật). Chỉ kết luận về harness + synthetic: trong phạm vi hỗ trợ đã định nghĩa, hardening đạt 0 ô sai-tự-tin, 0 ô bị che mà vẫn tự tin, 0 bàn chấp nhận dù có che/kéo, 0 ảnh âm tính bị chấp nhận trên cả dev và holdout2; các giới hạn thông tin nêu rõ ở §3/§6 vẫn tồn tại và được báo riêng.

## 10. Yêu cầu dữ liệu cho PO (cập nhật)
Như `README.md` (≥ 30 ảnh + nhãn chuẩn, thế khởi đầu mỗi theme) **cộng thêm**: 1 ảnh highlight mỗi theme (`role: "highlight_calibration"`, ô đi/ô đến gồm một ô sáng và một ô tối), và các ảnh có quân đang kéo, popup, mũi tên, premove/ô check để đo hành vi thật.
