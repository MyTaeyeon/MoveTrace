"""Theo dõi một ván cờ qua nhiều lần chụp màn hình (brief "Theo dõi ván đấu với bot chess.com qua mascot", D-039).

Python thuần, không Qt: test được độc lập với giao diện desktop.

- :mod:`.inference` — suy ra các nước đã đi giữa hai lần chụp từ thế cờ đã biết + vị trí quân nhận diện được.
- :mod:`.tracker`   — trạng thái ván (các đoạn liền mạch, nguồn gốc từng trường FEN: suy ra / giả định).
- :mod:`.review`    — nhận xét nước của người chơi so với nước tốt nhất của engine (ngưỡng là quy ước Dev).
- :mod:`.mistakes`  — phát hiện lỗi của nước người chơi từ dữ liệu engine + luật cờ (D-040).
- :mod:`.session`   — điều phối: ảnh -> nhận diện -> tracker -> phân tích/giải thích (thành phần tiêm vào).
- :mod:`.report`    — văn bản hiển thị cho mascot.

Không đổi ``EvidencePackage``/``FeatureReport``/schema giải thích; dữ liệu mới nằm trong mô hình riêng của gói này.
"""
