# Benchmark TỔNG HỢP — HOLDOUT2 (seed mới, chạy một lần sau freeze)

**Nguồn dữ liệu: SYNTHETIC / HOLDOUT-FRESH-SEEDS — KHÔNG độc lập với tác giả bộ sinh (xem REPORT §Holdout).** THRESHOLDS_VERSION=`m0-0.3`. Ảnh: 325 (gate: 293).

## Chỉ số gate (không gồm nhóm giới hạn thông tin)

- **Sai-mà-tự-tin (ô): 0** / 17024 ô đã đọc (mục tiêu 0)
- Ô đúng: 16100 (94.57%); uncertain: 924 (5.43%)
- Ô bị che >=30% (241 ô) mà vẫn trả nhãn tự tin: **0** (mục tiêu 0)
- **Bàn cờ được chấp nhận dù ảnh có quân kéo/popup/mũi tên/che: 0** (mục tiêu 0)
- Toàn bàn: {'ok_exact': 114, 'flagged_uncertain': 146, 'no_grid:no_board': 8, 'rejected_too_many_flagged': 10, 'no_grid:too_small': 6, 'neg_ok': 9}
- Hướng bàn cờ (trên ảnh có lưới): {'correct': 248, 'unknown': 22}
- Sai số lưới (px): {'n': 262, 'max': np.float64(5.75), 'mean': np.float64(0.566793893129771), 'max_frac_cell': np.float64(0.0798611111111111)}
- Thời gian/ảnh (s): {'median': 0.17913575900001888, 'p95': 0.24811290300021938, 'max': 0.6625926550000258}

- Nguyên nhân uncertain: {'geometry_off': 42, 'adjacent_to_overlay': 348, 'extra_ink': 133, 'low_margin': 31, 'low_iou': 163, 'color_ambiguous': 6, 'ring_nonuniform': 95, 'bg_mismatch': 106}
- Danh sách sai-mà-tự-tin: []

## Theo nhóm

| nhóm | ảnh | ô sai-tự-tin | ô uncertain | ô đúng | toàn bàn ok-đúng | toàn bàn flagged | reject (>16 ô) | ok-SAI | ĐƯỢC CHẤP NHẬN dù có che/kéo | neg_false_accept | hướng đúng/unknown/SAI |
|---|---|---|---|---|---|---|---|---|---|---|---|
| arrow | 10 | 0 | 71 | 569 | 0 | 10 | 0 | 0 | 0 | 0 | 10/0/0 |
| blur | 16 | 0 | 53 | 843 | 9 | 3 | 2 | 0 | 0 | 0 | 12/2/0 |
| blur+manual_box | 2 | 0 | 24 | 104 | 0 | 2 | 0 | 0 | 0 | 0 | 0/2/0 |
| clean | 24 | 0 | 0 | 1536 | 24 | 0 | 0 | 0 | 0 | 0 | 24/0/0 |
| drag_at_label_zone | 14 | 0 | 25 | 871 | 0 | 14 | 0 | 0 | 0 | 0 | 14/0/0 |
| drag_at_vertex | 14 | 0 | 88 | 808 | 0 | 14 | 0 | 0 | 0 | 0 | 14/0/0 |
| drag_cell_edge | 10 | 0 | 66 | 574 | 0 | 10 | 0 | 0 | 0 | 0 | 10/0/0 |
| drag_centre_enlarged_big | 8 | 0 | 14 | 498 | 0 | 8 | 0 | 0 | 0 | 0 | 8/0/0 |
| drag_offcentre_samescale | 10 | 0 | 18 | 622 | 0 | 10 | 0 | 0 | 0 | 0 | 10/0/0 |
| drag_over_piece_big | 8 | 0 | 10 | 502 | 0 | 8 | 0 | 0 | 0 | 0 | 8/0/0 |
| drag_random | 12 | 0 | 42 | 726 | 0 | 12 | 0 | 0 | 0 | 0 | 12/0/0 |
| drag_translucent | 6 | 0 | 24 | 360 | 0 | 6 | 0 | 0 | 0 | 0 | 6/0/0 |
| highlight | 12 | 0 | 0 | 768 | 12 | 0 | 0 | 0 | 0 | 0 | 12/0/0 |
| jpeg | 16 | 0 | 3 | 1021 | 15 | 1 | 0 | 0 | 0 | 0 | 16/0/0 |
| labels_off | 12 | 0 | 0 | 768 | 12 | 0 | 0 | 0 | 0 | 0 | 0/12/0 |
| limit_drag_centred_enlarge10 (GIỚI HẠN THÔNG TIN, ngoài gate) | 10 | 0 | 15 | 625 | 2 | 8 | 0 | 0 | 2 | 0 | 10/0/0 |
| limit_drag_exact (GIỚI HẠN THÔNG TIN, ngoài gate) | 6 | 6 | 0 | 378 | 0 | 0 | 0 | 6 | 6 | 0 | 6/0/0 |
| limit_drag_mostly_outside_board (GIỚI HẠN THÔNG TIN, ngoài gate) | 10 | 0 | 19 | 621 | 1 | 9 | 0 | 0 | 1 | 0 | 10/0/0 |
| limit_overlay_exact_cell (GIỚI HẠN THÔNG TIN, ngoài gate) | 6 | 2 | 0 | 382 | 4 | 0 | 0 | 2 | 6 | 0 | 6/0/0 |
| neg_nobar | 9 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0/0/0 |
| occlusion_popup | 6 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0/0/0 |
| occlusion_small | 10 | 0 | 98 | 542 | 0 | 9 | 1 | 0 | 0 | 0 | 10/0/0 |
| popup_many_nearcolor | 6 | 0 | 115 | 269 | 0 | 0 | 6 | 0 | 0 | 0 | 6/0/0 |
| popup_nearcolor_aligned | 12 | 0 | 55 | 713 | 0 | 12 | 0 | 0 | 0 | 0 | 12/0/0 |
| popup_nearcolor_free | 8 | 0 | 95 | 417 | 0 | 7 | 1 | 0 | 0 | 0 | 8/0/0 |
| popup_semi | 10 | 0 | 109 | 531 | 0 | 10 | 0 | 0 | 0 | 0 | 10/0/0 |
| scale | 24 | 0 | 2 | 1534 | 22 | 2 | 0 | 0 | 0 | 0 | 24/0/0 |
| small_cell | 12 | 0 | 6 | 378 | 4 | 2 | 0 | 0 | 0 | 0 | 5/1/0 |
| small_cell+manual_box | 6 | 0 | 6 | 122 | 0 | 6 | 0 | 0 | 0 | 0 | 1/5/0 |
| special | 16 | 0 | 0 | 1024 | 16 | 0 | 0 | 0 | 0 | 0 | 16/0/0 |

## Confusion matrix ô (hàng=GT, cột=dự đoán; ảnh gate)

| GT \ pred | empty | wP | wN | wB | wR | wQ | wK | bP | bN | bB | bR | bQ | bK | uncertain |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| **empty** | 9288 | · | · | · | · | · | · | · | · | · | · | · | · | 649 |
| **wP** | · | 1642 | · | · | · | · | · | · | · | · | · | · | · | 72 |
| **wN** | · | · | 420 | · | · | · | · | · | · | · | · | · | · | 8 |
| **wB** | · | · | · | 416 | · | · | · | · | · | · | · | · | · | 19 |
| **wR** | · | · | · | · | 476 | · | · | · | · | · | · | · | · | 14 |
| **wQ** | · | · | · | · | · | 229 | · | · | · | · | · | · | · | 13 |
| **wK** | · | · | · | · | · | · | 252 | · | · | · | · | · | · | 11 |
| **bP** | · | · | · | · | · | · | · | 1607 | · | · | · | · | · | 65 |
| **bN** | · | · | · | · | · | · | · | · | 422 | · | · | · | · | 12 |
| **bB** | · | · | · | · | · | · | · | · | · | 410 | · | · | · | 23 |
| **bR** | · | · | · | · | · | · | · | · | · | · | 466 | · | · | 21 |
| **bQ** | · | · | · | · | · | · | · | · | · | · | · | 220 | · | 8 |
| **bK** | · | · | · | · | · | · | · | · | · | · | · | · | 252 | 9 |

## Theo loại quân

| GT | n | đúng | uncertain | sai-mà-tự-tin |
|---|---|---|---|---|
| empty | 9937 | 9288 | 649 | 0 |
| wP | 1714 | 1642 | 72 | 0 |
| wN | 428 | 420 | 8 | 0 |
| wB | 435 | 416 | 19 | 0 |
| wR | 490 | 476 | 14 | 0 |
| wQ | 242 | 229 | 13 | 0 |
| wK | 263 | 252 | 11 | 0 |
| bP | 1672 | 1607 | 65 | 0 |
| bN | 434 | 422 | 12 | 0 |
| bB | 433 | 410 | 23 | 0 |
| bR | 487 | 466 | 21 | 0 |
| bQ | 228 | 220 | 8 | 0 |
| bK | 261 | 252 | 9 | 0 |

## Ô nhỏ (ngưỡng MIN_CELL_PX=24)

| cell px | trạng thái |
|---|---|
| 16 | too_small |
| 16 | too_small |
| 20 | too_small |
| 20 | too_small |
| 24 | too_small |
| 24 | too_small |
| 28 | uncertain |
| 28 | ok |
| 32 | uncertain |
| 32 | ok |
| 40 | ok |
| 40 | ok |

## Nhóm GIỚI HẠN THÔNG TIN (ngoài gate)

Ảnh giống hệt (từng pixel/hình học) một ảnh hợp lệ nên KHÔNG thể phân biệt bằng hình ảnh; báo cáo để không che giấu.

| nhóm | ảnh | ô sai-mà-tự-tin | toàn bàn ok-SAI |
|---|---|---|---|
| limit_drag_centred_enlarge10 | 10 | 0 | 0 |
| limit_drag_exact | 6 | 6 | 6 |
| limit_drag_mostly_outside_board | 10 | 0 | 0 |
| limit_overlay_exact_cell | 6 | 2 | 2 |
