"""Giao diện web local của MoveTrace (nhập ảnh bàn cờ). Không phụ thuộc framework web.

Chỉ dùng stdlib cho server; Pillow (extra ``[vision]``) chỉ được import khi giải mã ảnh,
nên ``movetrace "<FEN>"`` không cần Pillow.
"""
