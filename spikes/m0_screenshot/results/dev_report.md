# Benchmark TỔNG HỢP — DEV (tập chỉnh logic)

**Nguồn dữ liệu: SYNTHETIC / DEV (dùng để chỉnh ngưỡng: số liệu lạc quan).** THRESHOLDS_VERSION=`m0-0.2`. Ảnh: 294 (gate: 272).

## Chỉ số gate (không gồm nhóm giới hạn thông tin)

- **Sai-mà-tự-tin (ô): 0** / 15616 ô đã đọc (mục tiêu 0)
- Ô đúng: 14594 (93.46%); uncertain: 1022 (6.54%)
- Ô bị che >=30% (389 ô) mà vẫn trả nhãn tự tin: **0** (mục tiêu 0)
- Toàn bàn: {'ok_exact': 115, 'flagged_uncertain': 118, 'no_grid:no_board': 9, 'rejected_too_many_flagged': 15, 'no_grid:too_small': 6, 'neg_ok': 9}
- Hướng bàn cờ (trên ảnh có lưới): {'correct': 226, 'unknown': 22}
- Sai số lưới (px): {'n': 233, 'max': np.float64(7.25), 'mean': np.float64(0.5804721030042919), 'max_frac_cell': np.float64(0.10069444444444445)}
- Thời gian/ảnh (s): {'median': 0.1409327909999547, 'p95': 0.22679786000003332, 'max': 0.5956650529999479}

- Nguyên nhân uncertain: {'geometry_off': 43, 'low_margin': 40, 'adjacent_to_overlay': 346, 'extra_ink': 50, 'low_iou': 148, 'color_ambiguous': 6, 'ring_nonuniform': 173, 'bg_mismatch': 216}
- Danh sách sai-mà-tự-tin: []

## Theo nhóm

| nhóm | ảnh | ô sai-tự-tin | ô uncertain | ô đúng | toàn bàn ok-đúng | toàn bàn flagged | reject (>16 ô) | ok-SAI | neg_false_accept | hướng đúng/unknown/SAI |
|---|---|---|---|---|---|---|---|---|---|---|
| arrow | 10 | 0 | 55 | 521 | 0 | 9 | 0 | 0 | 0 | 9/0/0 |
| arrow+manual_box | 1 | 0 | 8 | 56 | 0 | 1 | 0 | 0 | 0 | 1/0/0 |
| blur | 16 | 0 | 45 | 851 | 9 | 4 | 1 | 0 | 0 | 12/2/0 |
| blur+manual_box | 2 | 0 | 28 | 100 | 0 | 2 | 0 | 0 | 0 | 0/2/0 |
| clean | 24 | 0 | 0 | 1536 | 24 | 0 | 0 | 0 | 0 | 24/0/0 |
| drag_cell_edge | 10 | 0 | 35 | 605 | 0 | 10 | 0 | 0 | 0 | 10/0/0 |
| drag_centre_enlarged_big | 8 | 0 | 14 | 498 | 0 | 8 | 0 | 0 | 0 | 8/0/0 |
| drag_offcentre_samescale | 10 | 0 | 23 | 617 | 0 | 10 | 0 | 0 | 0 | 10/0/0 |
| drag_over_piece_big | 8 | 0 | 14 | 498 | 0 | 8 | 0 | 0 | 0 | 8/0/0 |
| drag_random | 12 | 0 | 33 | 735 | 0 | 12 | 0 | 0 | 0 | 12/0/0 |
| drag_translucent | 6 | 0 | 18 | 366 | 0 | 6 | 0 | 0 | 0 | 6/0/0 |
| highlight | 12 | 0 | 0 | 768 | 12 | 0 | 0 | 0 | 0 | 12/0/0 |
| jpeg | 16 | 0 | 0 | 1024 | 16 | 0 | 0 | 0 | 0 | 16/0/0 |
| labels_off | 12 | 0 | 0 | 768 | 12 | 0 | 0 | 0 | 0 | 0/12/0 |
| limit_drag_centred_enlarge10 (GIỚI HẠN THÔNG TIN, ngoài gate) | 10 | 0 | 9 | 631 | 1 | 9 | 0 | 0 | 0 | 10/0/0 |
| limit_drag_exact (GIỚI HẠN THÔNG TIN, ngoài gate) | 6 | 6 | 0 | 378 | 0 | 0 | 0 | 6 | 0 | 6/0/0 |
| limit_overlay_exact_cell (GIỚI HẠN THÔNG TIN, ngoài gate) | 6 | 3 | 0 | 381 | 3 | 0 | 0 | 3 | 0 | 6/0/0 |
| neg_nobar | 9 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0/0/0 |
| occlusion_popup | 6 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0/0/0 |
| occlusion_popup+manual_box | 6 | 0 | 244 | 140 | 0 | 0 | 6 | 0 | 0 | 6/0/0 |
| occlusion_small | 10 | 0 | 98 | 542 | 0 | 10 | 0 | 0 | 0 | 10/0/0 |
| popup_many_nearcolor | 6 | 0 | 121 | 263 | 0 | 0 | 6 | 0 | 0 | 6/0/0 |
| popup_nearcolor_aligned | 12 | 0 | 61 | 707 | 0 | 12 | 0 | 0 | 0 | 12/0/0 |
| popup_nearcolor_free | 8 | 0 | 75 | 437 | 0 | 8 | 0 | 0 | 0 | 8/0/0 |
| popup_semi | 10 | 0 | 135 | 505 | 0 | 8 | 2 | 0 | 0 | 9/1/0 |
| scale | 24 | 0 | 1 | 1535 | 23 | 1 | 0 | 0 | 0 | 24/0/0 |
| small_cell | 12 | 0 | 8 | 376 | 3 | 3 | 0 | 0 | 0 | 6/0/0 |
| small_cell+manual_box | 6 | 0 | 6 | 122 | 0 | 6 | 0 | 0 | 0 | 1/5/0 |
| special | 16 | 0 | 0 | 1024 | 16 | 0 | 0 | 0 | 0 | 16/0/0 |

## Confusion matrix ô (hàng=GT, cột=dự đoán; ảnh gate)

| GT \ pred | empty | wP | wN | wB | wR | wQ | wK | bP | bN | bB | bR | bQ | bK | uncertain |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| **empty** | 8555 | · | · | · | · | · | · | · | · | · | · | · | · | 670 |
| **wP** | · | 1452 | · | · | · | · | · | · | · | · | · | · | · | 79 |
| **wN** | · | · | 363 | · | · | · | · | · | · | · | · | · | · | 23 |
| **wB** | · | · | · | 367 | · | · | · | · | · | · | · | · | · | 26 |
| **wR** | · | · | · | · | 416 | · | · | · | · | · | · | · | · | 19 |
| **wQ** | · | · | · | · | · | 187 | · | · | · | · | · | · | · | 13 |
| **wK** | · | · | · | · | · | · | 223 | · | · | · | · | · | · | 16 |
| **bP** | · | · | · | · | · | · | · | 1414 | · | · | · | · | · | 102 |
| **bN** | · | · | · | · | · | · | · | · | 381 | · | · | · | · | 16 |
| **bB** | · | · | · | · | · | · | · | · | · | 393 | · | · | · | 19 |
| **bR** | · | · | · | · | · | · | · | · | · | · | 411 | · | · | 22 |
| **bQ** | · | · | · | · | · | · | · | · | · | · | · | 199 | · | 13 |
| **bK** | · | · | · | · | · | · | · | · | · | · | · | · | 233 | 4 |

## Theo loại quân

| GT | n | đúng | uncertain | sai-mà-tự-tin |
|---|---|---|---|---|
| empty | 9225 | 8555 | 670 | 0 |
| wP | 1531 | 1452 | 79 | 0 |
| wN | 386 | 363 | 23 | 0 |
| wB | 393 | 367 | 26 | 0 |
| wR | 435 | 416 | 19 | 0 |
| wQ | 200 | 187 | 13 | 0 |
| wK | 239 | 223 | 16 | 0 |
| bP | 1516 | 1414 | 102 | 0 |
| bN | 397 | 381 | 16 | 0 |
| bB | 412 | 393 | 19 | 0 |
| bR | 433 | 411 | 22 | 0 |
| bQ | 212 | 199 | 13 | 0 |
| bK | 237 | 233 | 4 | 0 |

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
| 28 | uncertain |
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
| limit_overlay_exact_cell | 6 | 3 | 3 |
