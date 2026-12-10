"""Mọi ngưỡng của spike ở một chỗ. THRESHOLDS_VERSION đổi khi đổi bất kỳ giá trị nào.

Các ngưỡng được chọn trên tập DEV tổng hợp (seed khác tập TEST). Chưa được hiệu chỉnh trên ảnh chess.com thật.
"""

THRESHOLDS_VERSION = "m0-0.3"

MIN_CELL_PX = 24          # ô nhỏ hơn -> từ chối (too_small), không đoán
CELL_N = 48               # chuẩn hoá mỗi ô về 48x48
SIL_N = 24                # silhouette 24x24 (khối 2x2)
RING_W = 3                # viền ô dùng ước lượng màu nền
RING_UNIFORM_TOL = 20     # pixel viền "cùng màu nền" nếu lệch <= giá trị này
RING_UNIFORM_FRAC = 0.70
BG_TOL = 26               # màu nền ô so với màu ô kỳ vọng (L-inf)
# (m0-0.2) bỏ TINT_MAX_DIST/TINT_MAX_CELLS: ô lệch màu nền chỉ hợp lệ nếu khớp màu highlight ĐÃ HỌC từ ảnh hiệu chuẩn
MASK_T = 40               # pixel khác nền > T là "mực"
SEED_LO, SEED_HI = 10, 38 # cửa sổ trung tâm để lấy hạt giống thành phần liên thông
CORNER = 16               # khối góc (nhãn tọa độ) 16x16 trên ô 48x48
EXTRA_INK_MAX = 0.012     # mực ngoài thành phần chính (không tính góc) tối đa / diện tích ô
SHIFTS = 2                # dịch silhouette +-2 px (trên 24) khi so khớp
TAU_IOU = 0.80
TAU_MARGIN = 0.06         # chênh IoU giữa loại quân #1 và #2
TAU_COLOR = 0.50          # |lum - mid| / (range/2)
AREA_MIN, AREA_MAX = 0.55, 1.60  # diện tích silhouette / diện tích template cùng loại
EMPTY_SEED_MAX = 0        # số pixel mực trong cửa sổ trung tâm để coi là ô trống
GRID_MIN_PARITY = 0.78    # tỉ lệ ô khớp màu kỳ vọng theo parity
GRID_SQUARE_TOL = 0.03    # |Sx - Sy| / S
COLOR_TOL = 28            # dung sai nhận màu ô khi tìm lưới
ORI_MIN = 0.60
ORI_GAP = 0.25
LABEL_PRESENCE = 0.02     # tỉ lệ mực trong góc để coi là có glyph
LABEL_T = 20            # ngưỡng mực riêng cho glyph nhãn (mảnh, tương phản thấp)
CELL_INSET = 0.04        # co ô lấy mẫu mỗi cạnh (tỉ lệ cạnh ô)
GLYPH_MIN = 0.70          # NCC tối thiểu để giải mã một glyph
GLYPH_GAP = 0.0           # chênh NCC giữa glyph #1 và #2
ORI_MIN_DECODED = 9      # trên 16 glyph
ORI_MIN_VOTES = 9         # phiếu ủng hộ hướng thắng
ORI_MAX_OTHER = 3         # phiếu tối đa cho hướng còn lại
GEOM_CENTROID_PX = 2.0    # lệch trọng tâm tối đa (px trên ô 48x48); đo quân đặt đúng: max 1.41 -> biên 1.4x (REPORT §3)
GEOM_SCALE_TOL = 0.075    # lệch cỡ tối đa; đo quân đặt đúng (không mờ mạnh): max 0.067 -> chỉ bắt được quân kéo phóng >= ~8%
MAX_FLAGGED = 16          # nhiều hơn số ô bị đánh dấu -> reject toàn ảnh (không xác định được phạm vi lỗi)
EXTENT_Q = 0.03          # phân vị đo cỡ quân (bền với nhô mảnh/halo mờ; thử 0.002 cho nhiễu cỡ lớn hơn: 0.21)
GLYPH_INK_MIN = 0.12        # ngưỡng mực để coi pixel thuộc glyph khi dựng vết nhãn
GLYPH_FOOTPRINT_PX = 2     # giãn vết glyph (px trên ô 48x48): lưới lệch tối đa đo được ~1.8px; phủ 36% khối góc (3px: 46%) mà tỉ lệ chấp nhận ảnh hợp lệ trên dev như nhau
