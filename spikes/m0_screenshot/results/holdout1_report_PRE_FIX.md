# Benchmark TỔNG HỢP — HOLDOUT (seed mới, chạy một lần sau freeze)

**Nguồn dữ liệu: SYNTHETIC / HOLDOUT-FRESH-SEEDS — KHÔNG độc lập với tác giả bộ sinh (xem REPORT §Holdout).** THRESHOLDS_VERSION=`m0-0.2`. Ảnh: 293 (gate: 271).

## Chỉ số gate (không gồm nhóm giới hạn thông tin)

- **Sai-mà-tự-tin (ô): 0** / 15616 ô đã đọc (mục tiêu 0)
- Ô đúng: 14646 (93.79%); uncertain: 970 (6.21%)
- Ô bị che >=30% (376 ô) mà vẫn trả nhãn tự tin: **0** (mục tiêu 0)
- Toàn bàn: {'ok_exact': 113, 'flagged_uncertain': 121, 'no_grid:no_board': 8, 'rejected_too_many_flagged': 14, 'no_grid:too_small': 6, 'neg_ok': 9}
- Hướng bàn cờ (trên ảnh có lưới): {'correct': 225, 'unknown': 23}
- Sai số lưới (px): {'n': 234, 'max': 3, 'mean': np.float64(0.5726495726495726), 'max_frac_cell': 0.041666666666666664}
- Thời gian/ảnh (s): {'median': 0.15340433200003645, 'p95': 0.2675983870001346, 'max': 0.5772726620000412}

- Nguyên nhân uncertain: {'extra_ink': 43, 'adjacent_to_overlay': 333, 'geometry_off': 39, 'low_margin': 33, 'low_iou': 148, 'color_ambiguous': 5, 'ring_nonuniform': 155, 'bg_mismatch': 214}
- Danh sách sai-mà-tự-tin: []

## Theo nhóm

| nhóm | ảnh | ô sai-tự-tin | ô uncertain | ô đúng | toàn bàn ok-đúng | toàn bàn flagged | reject (>16 ô) | ok-SAI | neg_false_accept | hướng đúng/unknown/SAI |
|---|---|---|---|---|---|---|---|---|---|---|
| arrow | 10 | 0 | 59 | 581 | 0 | 10 | 0 | 0 | 0 | 10/0/0 |
| blur | 16 | 0 | 43 | 853 | 8 | 5 | 1 | 0 | 0 | 11/3/0 |
| blur+manual_box | 2 | 0 | 32 | 96 | 0 | 2 | 0 | 0 | 0 | 0/2/0 |
| clean | 24 | 0 | 6 | 1530 | 22 | 2 | 0 | 0 | 0 | 24/0/0 |
| drag_cell_edge | 10 | 0 | 16 | 624 | 2 | 8 | 0 | 0 | 0 | 10/0/0 |
| drag_centre_enlarged_big | 8 | 0 | 14 | 498 | 0 | 8 | 0 | 0 | 0 | 8/0/0 |
| drag_offcentre_samescale | 10 | 0 | 24 | 616 | 0 | 10 | 0 | 0 | 0 | 10/0/0 |
| drag_over_piece_big | 8 | 0 | 8 | 504 | 0 | 8 | 0 | 0 | 0 | 8/0/0 |
| drag_random | 12 | 0 | 20 | 748 | 0 | 12 | 0 | 0 | 0 | 12/0/0 |
| drag_translucent | 6 | 0 | 14 | 370 | 0 | 6 | 0 | 0 | 0 | 6/0/0 |
| highlight | 12 | 0 | 0 | 768 | 12 | 0 | 0 | 0 | 0 | 12/0/0 |
| jpeg | 16 | 0 | 0 | 1024 | 16 | 0 | 0 | 0 | 0 | 16/0/0 |
| labels_off | 12 | 0 | 0 | 768 | 12 | 0 | 0 | 0 | 0 | 0/12/0 |
| limit_drag_centred_enlarge10 (GIỚI HẠN THÔNG TIN, ngoài gate) | 10 | 2 | 11 | 627 | 0 | 8 | 0 | 2 | 0 | 10/0/0 |
| limit_drag_exact (GIỚI HẠN THÔNG TIN, ngoài gate) | 6 | 6 | 0 | 378 | 0 | 0 | 0 | 6 | 0 | 6/0/0 |
| limit_overlay_exact_cell (GIỚI HẠN THÔNG TIN, ngoài gate) | 6 | 4 | 0 | 380 | 2 | 0 | 0 | 4 | 0 | 6/0/0 |
| neg_nobar | 9 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0/0/0 |
| occlusion_popup | 6 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0/0/0 |
| occlusion_popup+manual_box | 6 | 0 | 249 | 135 | 0 | 0 | 6 | 0 | 0 | 6/0/0 |
| occlusion_small | 10 | 0 | 91 | 549 | 0 | 10 | 0 | 0 | 0 | 10/0/0 |
| popup_many_nearcolor | 6 | 0 | 125 | 259 | 0 | 0 | 6 | 0 | 0 | 6/0/0 |
| popup_nearcolor_aligned | 12 | 0 | 65 | 703 | 0 | 12 | 0 | 0 | 0 | 12/0/0 |
| popup_nearcolor_free | 8 | 0 | 76 | 436 | 0 | 8 | 0 | 0 | 0 | 8/0/0 |
| popup_semi | 10 | 0 | 112 | 528 | 0 | 9 | 1 | 0 | 0 | 10/0/0 |
| scale | 24 | 0 | 2 | 1534 | 22 | 2 | 0 | 0 | 0 | 24/0/0 |
| small_cell | 12 | 0 | 7 | 377 | 3 | 3 | 0 | 0 | 0 | 5/1/0 |
| small_cell+manual_box | 6 | 0 | 7 | 121 | 0 | 6 | 0 | 0 | 0 | 1/5/0 |
| special | 16 | 0 | 0 | 1024 | 16 | 0 | 0 | 0 | 0 | 16/0/0 |

## Confusion matrix ô (hàng=GT, cột=dự đoán; ảnh gate)

| GT \ pred | empty | wP | wN | wB | wR | wQ | wK | bP | bN | bB | bR | bQ | bK | uncertain |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| **empty** | 8617 | · | · | · | · | · | · | · | · | · | · | · | · | 641 |
| **wP** | · | 1401 | · | · | · | · | · | · | · | · | · | · | · | 83 |
| **wN** | · | · | 375 | · | · | · | · | · | · | · | · | · | · | 15 |
| **wB** | · | · | · | 371 | · | · | · | · | · | · | · | · | · | 29 |
| **wR** | · | · | · | · | 434 | · | · | · | · | · | · | · | · | 17 |
| **wQ** | · | · | · | · | · | 194 | · | · | · | · | · | · | · | 7 |
| **wK** | · | · | · | · | · | · | 234 | · | · | · | · | · | · | 10 |
| **bP** | · | · | · | · | · | · | · | 1414 | · | · | · | · | · | 85 |
| **bN** | · | · | · | · | · | · | · | · | 372 | · | · | · | · | 20 |
| **bB** | · | · | · | · | · | · | · | · | · | 372 | · | · | · | 27 |
| **bR** | · | · | · | · | · | · | · | · | · | · | 416 | · | · | 28 |
| **bQ** | · | · | · | · | · | · | · | · | · | · | · | 208 | · | 4 |
| **bK** | · | · | · | · | · | · | · | · | · | · | · | · | 238 | 4 |

## Theo loại quân

| GT | n | đúng | uncertain | sai-mà-tự-tin |
|---|---|---|---|---|
| empty | 9258 | 8617 | 641 | 0 |
| wP | 1484 | 1401 | 83 | 0 |
| wN | 390 | 375 | 15 | 0 |
| wB | 400 | 371 | 29 | 0 |
| wR | 451 | 434 | 17 | 0 |
| wQ | 201 | 194 | 7 | 0 |
| wK | 244 | 234 | 10 | 0 |
| bP | 1499 | 1414 | 85 | 0 |
| bN | 392 | 372 | 20 | 0 |
| bB | 399 | 372 | 27 | 0 |
| bR | 444 | 416 | 28 | 0 |
| bQ | 212 | 208 | 4 | 0 |
| bK | 242 | 238 | 4 | 0 |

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
| limit_drag_centred_enlarge10 | 10 | 2 | 2 |
| limit_drag_exact | 6 | 6 | 6 |
| limit_overlay_exact_cell | 6 | 4 | 4 |
