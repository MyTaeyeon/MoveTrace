# Benchmark TỔNG HỢP — DEV (tập chỉnh logic)

**Nguồn dữ liệu: SYNTHETIC / DEV (dùng để chỉnh ngưỡng: số liệu lạc quan).** THRESHOLDS_VERSION=`m0-0.3`. Ảnh: 333 (gate: 301).

## Chỉ số gate (không gồm nhóm giới hạn thông tin)

- **Sai-mà-tự-tin (ô): 0** / 17408 ô đã đọc (mục tiêu 0)
- Ô đúng: 16207 (93.10%); uncertain: 1201 (6.90%)
- Ô bị che >=30% (408 ô) mà vẫn trả nhãn tự tin: **0** (mục tiêu 0)
- **Bàn cờ được chấp nhận dù ảnh có quân kéo/popup/mũi tên/che: 0** (mục tiêu 0)
- Toàn bàn: {'ok_exact': 115, 'flagged_uncertain': 144, 'no_grid:no_board': 10, 'rejected_too_many_flagged': 17, 'no_grid:too_small': 6, 'neg_ok': 9}
- Hướng bàn cờ (trên ảnh có lưới): {'correct': 253, 'unknown': 23}
- Sai số lưới (px): {'n': 260, 'max': 4, 'mean': np.float64(0.5673076923076923), 'max_frac_cell': 0.05555555555555555}
- Thời gian/ảnh (s): {'median': 0.16050163799991424, 'p95': 0.2557229279996136, 'max': 0.6188688649999676}

- Nguyên nhân uncertain: {'geometry_off': 44, 'low_margin': 38, 'adjacent_to_overlay': 399, 'extra_ink': 128, 'low_iou': 187, 'color_ambiguous': 8, 'ring_nonuniform': 172, 'bg_mismatch': 225}
- Danh sách sai-mà-tự-tin: []

## Theo nhóm

| nhóm | ảnh | ô sai-tự-tin | ô uncertain | ô đúng | toàn bàn ok-đúng | toàn bàn flagged | reject (>16 ô) | ok-SAI | ĐƯỢC CHẤP NHẬN dù có che/kéo | neg_false_accept | hướng đúng/unknown/SAI |
|---|---|---|---|---|---|---|---|---|---|---|---|
| arrow | 10 | 0 | 71 | 505 | 0 | 9 | 0 | 0 | 0 | 0 | 9/0/0 |
| arrow+manual_box | 1 | 0 | 9 | 55 | 0 | 1 | 0 | 0 | 0 | 0 | 1/0/0 |
| blur | 16 | 0 | 45 | 851 | 9 | 4 | 1 | 0 | 0 | 0 | 12/2/0 |
| blur+manual_box | 2 | 0 | 28 | 100 | 0 | 2 | 0 | 0 | 0 | 0 | 0/2/0 |
| clean | 24 | 0 | 0 | 1536 | 24 | 0 | 0 | 0 | 0 | 0 | 24/0/0 |
| drag_at_label_zone | 14 | 0 | 29 | 867 | 0 | 14 | 0 | 0 | 0 | 0 | 14/0/0 |
| drag_at_vertex | 14 | 0 | 89 | 807 | 0 | 14 | 0 | 0 | 0 | 0 | 14/0/0 |
| drag_cell_edge | 10 | 0 | 53 | 587 | 0 | 10 | 0 | 0 | 0 | 0 | 10/0/0 |
| drag_centre_enlarged_big | 8 | 0 | 14 | 498 | 0 | 8 | 0 | 0 | 0 | 0 | 8/0/0 |
| drag_offcentre_samescale | 10 | 0 | 27 | 613 | 0 | 10 | 0 | 0 | 0 | 0 | 10/0/0 |
| drag_over_piece_big | 8 | 0 | 14 | 498 | 0 | 8 | 0 | 0 | 0 | 0 | 8/0/0 |
| drag_random | 12 | 0 | 42 | 726 | 0 | 12 | 0 | 0 | 0 | 0 | 12/0/0 |
| drag_translucent | 6 | 0 | 20 | 364 | 0 | 6 | 0 | 0 | 0 | 0 | 6/0/0 |
| highlight | 12 | 0 | 0 | 768 | 12 | 0 | 0 | 0 | 0 | 0 | 12/0/0 |
| jpeg | 16 | 0 | 0 | 1024 | 16 | 0 | 0 | 0 | 0 | 0 | 16/0/0 |
| labels_off | 12 | 0 | 0 | 768 | 12 | 0 | 0 | 0 | 0 | 0 | 0/12/0 |
| limit_drag_centred_enlarge10 (GIỚI HẠN THÔNG TIN, ngoài gate) | 10 | 0 | 9 | 631 | 1 | 9 | 0 | 0 | 1 | 0 | 10/0/0 |
| limit_drag_exact (GIỚI HẠN THÔNG TIN, ngoài gate) | 6 | 6 | 0 | 378 | 0 | 0 | 0 | 6 | 6 | 0 | 6/0/0 |
| limit_drag_mostly_outside_board (GIỚI HẠN THÔNG TIN, ngoài gate) | 10 | 0 | 26 | 614 | 2 | 8 | 0 | 0 | 2 | 0 | 10/0/0 |
| limit_overlay_exact_cell (GIỚI HẠN THÔNG TIN, ngoài gate) | 6 | 3 | 0 | 381 | 3 | 0 | 0 | 3 | 6 | 0 | 6/0/0 |
| neg_nobar | 9 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0/0/0 |
| occlusion_popup | 6 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0/0/0 |
| occlusion_popup+manual_box | 6 | 0 | 231 | 153 | 0 | 0 | 6 | 0 | 0 | 0 | 6/0/0 |
| occlusion_small | 10 | 0 | 105 | 535 | 0 | 9 | 1 | 0 | 0 | 0 | 10/0/0 |
| popup_many_nearcolor | 6 | 0 | 116 | 268 | 0 | 0 | 6 | 0 | 0 | 0 | 5/1/0 |
| popup_nearcolor_aligned | 12 | 0 | 61 | 707 | 0 | 12 | 0 | 0 | 0 | 0 | 12/0/0 |
| popup_nearcolor_free | 8 | 0 | 92 | 356 | 0 | 6 | 1 | 0 | 0 | 0 | 6/1/0 |
| popup_nearcolor_free+manual_box | 1 | 0 | 12 | 52 | 0 | 1 | 0 | 0 | 0 | 0 | 1/0/0 |
| popup_semi | 10 | 0 | 128 | 512 | 0 | 8 | 2 | 0 | 0 | 0 | 10/0/0 |
| scale | 24 | 0 | 1 | 1535 | 23 | 1 | 0 | 0 | 0 | 0 | 24/0/0 |
| small_cell | 12 | 0 | 8 | 376 | 3 | 3 | 0 | 0 | 0 | 0 | 6/0/0 |
| small_cell+manual_box | 6 | 0 | 6 | 122 | 0 | 6 | 0 | 0 | 0 | 0 | 1/5/0 |
| special | 16 | 0 | 0 | 1024 | 16 | 0 | 0 | 0 | 0 | 0 | 16/0/0 |

## Confusion matrix ô (hàng=GT, cột=dự đoán; ảnh gate)

| GT \ pred | empty | wP | wN | wB | wR | wQ | wK | bP | bN | bB | bR | bQ | bK | uncertain |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| **empty** | 9486 | · | · | · | · | · | · | · | · | · | · | · | · | 795 |
| **wP** | · | 1591 | · | · | · | · | · | · | · | · | · | · | · | 104 |
| **wN** | · | · | 408 | · | · | · | · | · | · | · | · | · | · | 28 |
| **wB** | · | · | · | 402 | · | · | · | · | · | · | · | · | · | 34 |
| **wR** | · | · | · | · | 463 | · | · | · | · | · | · | · | · | 23 |
| **wQ** | · | · | · | · | · | 211 | · | · | · | · | · | · | · | 16 |
| **wK** | · | · | · | · | · | · | 247 | · | · | · | · | · | · | 18 |
| **bP** | · | · | · | · | · | · | · | 1590 | · | · | · | · | · | 105 |
| **bN** | · | · | · | · | · | · | · | · | 422 | · | · | · | · | 15 |
| **bB** | · | · | · | · | · | · | · | · | · | 446 | · | · | · | 21 |
| **bR** | · | · | · | · | · | · | · | · | · | · | 461 | · | · | 25 |
| **bQ** | · | · | · | · | · | · | · | · | · | · | · | 217 | · | 14 |
| **bK** | · | · | · | · | · | · | · | · | · | · | · | · | 263 | 3 |

## Theo loại quân

| GT | n | đúng | uncertain | sai-mà-tự-tin |
|---|---|---|---|---|
| empty | 10281 | 9486 | 795 | 0 |
| wP | 1695 | 1591 | 104 | 0 |
| wN | 436 | 408 | 28 | 0 |
| wB | 436 | 402 | 34 | 0 |
| wR | 486 | 463 | 23 | 0 |
| wQ | 227 | 211 | 16 | 0 |
| wK | 265 | 247 | 18 | 0 |
| bP | 1695 | 1590 | 105 | 0 |
| bN | 437 | 422 | 15 | 0 |
| bB | 467 | 446 | 21 | 0 |
| bR | 486 | 461 | 25 | 0 |
| bQ | 231 | 217 | 14 | 0 |
| bK | 266 | 263 | 3 | 0 |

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
| limit_drag_mostly_outside_board | 10 | 0 | 0 |
| limit_overlay_exact_cell | 6 | 3 | 3 |
