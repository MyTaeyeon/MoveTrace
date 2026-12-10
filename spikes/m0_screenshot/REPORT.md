# Báo cáo M0 — Chess.com Screenshot Recognition Spike

**Trạng thái: PARTIAL — SYNTHETIC ONLY** (kèm "BLOCKED ON PO DATA" cho phần ảnh thật).
Không có screenshot chess.com nào trong repo/môi trường nên **chưa thể kết luận khả năng nhận diện ảnh chess.com thực tế**. Mọi số liệu dưới đây là trên ảnh **tổng hợp, sprite tự vẽ**, không phải ảnh chess.com.

## 1. Đã làm
Spike độc lập `spikes/m0_screenshot/` (xem `README.md`): hiệu chuẩn template từ thế cờ ban đầu → tìm lưới 8×8 → chia 64 ô → silhouette + màu nội thất → so khớp 12 template → từ chối khi không chắc; hướng bàn cờ bằng glyph tọa độ; harness benchmark (confusion matrix, lỗi theo loại quân, nguyên nhân uncertain, hướng, sai số lưới, thời gian, reuse profile, cross-theme); chế độ `--manifest` cho ảnh thật.
Không sửa file nào của `movetrace/`, `tests/`, `pyproject.toml`, `README.md` gốc. Không có CNN/ONNX/LLM. Không dùng tài sản chess.com.

## 2. Phương pháp đánh giá (và giới hạn của nó)
- GT lấy từ bộ dựng (đầu vào độc lập với bộ nhận diện).
- Hai tập seed khác nhau (`dev` 193 ảnh, `test` 192 ảnh) + `cross` 12 ảnh, ~10.500 ô mỗi tập. **Không phải holdout sạch**: ngưỡng và logic hướng được chỉnh trong lúc xem kết quả của cả hai tập (đặc biệt là logic orientation sau lần chạy đầu). Số liệu lạc quan hơn thực tế.
- Sprite do tôi tự vẽ nên mức tách loại quân có thể dễ hơn/khó hơn bộ quân chess.com thật; bố cục nhãn tọa độ (số hạng trên-trái, chữ cột dưới-phải), màu highlight, hành vi quân kéo là **giả định chưa kiểm với chess.com**.
- Hiệu chuẩn và kiểm tra dùng cùng "họ" sprite/renderer → reuse profile ở đây chỉ chứng minh chuẩn hoá theo kích thước ô, không chứng minh với ảnh thật.

## 3. Kết quả tổng hợp (chi tiết: `results/synthetic_{dev,test}.md`, `synthetic_extra.md`, `synthetic_summary.json`)
| Chỉ số | dev | test |
|---|---|---|
| **Ô sai-mà-tự-tin (gate)** | **1** / 10.496 | **0** / 10.496 |
| Ô đúng / uncertain | 96,43% / 3,56% | 96,54% / 3,46% |
| Toàn bàn: ok-đúng / ok-SAI / uncertain | 119 / 0 / 49 | 120 / 0 / 48 |
| Ảnh âm tính (không có bàn cờ, lưới 6/10/12) bị chấp nhận nhầm | 0/9 | 0/9 |
| Không tìm được lưới (cần khung thủ công) | 10 (popup lớn…) + 6 ô quá nhỏ | 9 + 6 |
| Hướng bàn cờ (ảnh có lưới): đúng / unknown / **sai** | 147 / 21 / **0** | 145 / 23 / **0** |
| Sai số lưới | max 2,75 px (0,034 ô), TB 0,58 px | max 4,0 px (0,05 ô), TB 0,60 px |
| Thời gian/ảnh (profile đã có) | median 0,14 s, p95 0,23 s, max 0,60 s | 0,14 / 0,25 / 0,65 s |
| Hiệu chuẩn (một lần/theme) | ~2 s (tìm cặp màu ô tự động) | |
| Cross-theme (profile theme khác) | 12/12 ảnh bị từ chối (`no_board`), 0 sai-tự-tin | |
| Reuse profile (calibrate ô 48/80/120 px → kiểm ở 56–100 px) | 47/48 ảnh ok, 0 sai-tự-tin, 1 ô uncertain | |

Confusion matrix 13 lớp + `uncertain` và bảng theo từng loại quân nằm trong `results/synthetic_*.md` (tập test: **không có ô nào đọc nhầm sang lớp khác**; mọi lỗi đều là `uncertain`; tỉ lệ uncertain cao nhất ở tốt wP 5,8% và ô trống 2,9%, chủ yếu do mũi tên/che/quân kéo).

Theo điều kiện (test, ô sai-tự-tin = 0 ở tất cả nhóm gate): clean 24/24 bàn ok; special (2 vua, 16 hậu, nhiều xe…) 16/16; highlight 12/12; scale 0,5–2,5× 24/24; JPEG q30–90 15/16; blur σ0,6–2,5 11/16 (σ cao → uncertain/no_board, không đoán); ô ≤24 px → `too_small` (28/32/40 px: 4/12 bàn đủ chắc); mũi tên/che/quân kéo 0/30 bàn "ok" (đúng ý: không được tự tin); che lớn → không định vị được lưới, **với khung thủ công** vẫn 0 sai-tự-tin.
Hướng với nhãn tắt: `unknown` 12/12 (không tự chọn).

## 4. Các phát hiện quan trọng
1. **Sai-mà-tự-tin ≠ 0 ở tập dev (nhóm `drag`)**: quân đang kéo đặt gần chính giữa một ô trống (GT: trống) bị đọc là `bN` (IoU 0,91, tỉ lệ diện tích 0,96 — nằm trong khoảng của quân đặt thật 0,86–1,19). Về hình ảnh nó **không thể phân biệt** với quân đứng trên ô; siết ngưỡng diện tích không giải quyết. Chess.com có vẽ quân kéo to hơn/có bóng/ô nguồn đánh dấu hay không là `[UNVERIFIED]`. Đề xuất: bước người dùng xác nhận bàn cờ dựng lại (đã có trong thiết kế) là lớp bảo vệ bắt buộc; hướng dẫn "chụp khi không đang kéo quân"; xác minh đặc điểm quân kéo trên ảnh thật.
2. **Giới hạn đã biết (nhóm stress, ngoài gate)**: popup đục **màu trùng màu ô** che 1–2 ô → ô bị đọc `empty` tự tin (dev 4 ô/3 bàn, test 6 ô/2 bàn). Chặn được popup tối/sáng khác màu (khoảng lệch > 90), nhưng không phân biệt được với highlight/ô thường nếu màu gần. Test `test_known_limitation_near_color_popup` ghi lại (xfail strict).
3. **Màu ô không xác định hướng** (a1 và h8 đều tối): hướng chỉ lấy từ glyph tọa độ; khi tắt tọa độ/glyph bị che/ảnh nhỏ → `unknown`. Hiệu chuẩn không được dùng ảnh thế khởi đầu Đen-ở-dưới: bị chặn bằng kiểm độ sáng (`CalibrationError`, có test).
4. Glyph NCC cần loại pixel của quân (quân chạm góc nhãn làm sai template) — đã xử lý; nếu chess.com đặt nhãn khác giả định, logic tự dò góc (`rank_corner/file_corner`) có thể thất bại → `labels_found=False` → hướng luôn `unknown` (an toàn).
5. Lưới: dung sai biên ~±1 px ở ảnh sạch, tới 4 px (5% ô) ở ảnh blur mạnh; lấy mẫu co 4% mỗi cạnh ô để chịu sai lệch này.
6. Vấn đề hiệu năng hiệu chuẩn (2 s) do thử 28 cặp màu; không ảnh hưởng nhận diện thường (0,14 s).

## 5. Go / No-Go
- **Không kết luận Go.** (a) Chưa có ảnh chess.com thật; (b) ngay trên tổng hợp, tiêu chí "0 sai-mà-tự-tin" bị vi phạm ở dev (quân kéo) và ở nhóm stress.
- **Kết luận được (chỉ về harness + tổng hợp):** phương pháp tất định + từ chối hoạt động đúng thiết kế trên ảnh sạch, scale, JPEG, highlight, nhãn bật/tắt, cross-theme, âm tính, che/mũi tên (không có lỗi tự tin ngoài hai giới hạn đã nêu); thời gian xử lý phù hợp local.
- **Chưa kết luận được:** độ chính xác trên chess.com thật; tính tổng quát hoá của template từ thế khởi đầu (K/Q mỗi màu chỉ thấy trên một màu ô); độ tin cậy glyph tọa độ thật; hành vi highlight/quân kéo/premove thật; ngưỡng cuối.

## 6. Việc cần PO
1. Cung cấp ≥ 30 screenshot + ảnh thế khởi đầu cho mỗi theme + nhãn chuẩn (định dạng ở `README.md`/`m0spike/real.py`; cần cả hai hướng, nhãn bật/tắt, có highlight, mũi tên, quân đang kéo, ≥2 độ phân giải/zoom). Để trong `spikes/m0_screenshot/data/` (không commit).
2. Sau khi có ảnh: chạy `python -m m0spike.bench --manifest data/real/manifest.json`, hiệu chỉnh ngưỡng trên **tập tách riêng** với tập kiểm.
3. Quyết định chấp nhận/không chấp nhận giới hạn #1/#2 ở trên (hoặc yêu cầu thêm cue: kích thước quân kéo, ô nguồn).

## 7. Rủi ro còn lại
Bản quyền sprite (không dùng); tuỳ biến theme chess.com thật chưa thấy; ảnh nén/blur mạnh; overlay trùng màu ô; phụ thuộc người dùng thực sự xem bàn cờ dựng lại; ngưỡng chọn trên dữ liệu tổng hợp.
