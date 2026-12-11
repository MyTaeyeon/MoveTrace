"""Cửa sổ chính native: QMainWindow + QWebEngineView hiển thị Web UI local hiện có (không viết lại UI).

* Profile riêng, off-the-record (không lưu cookie/cache/lịch sử xuống đĩa).
* Chỉ cho điều hướng trong origin của server nội bộ; link ngoài (vd. trang chessimg2pos) mở bằng trình duyệt mặc định.
* Quyền: chỉ cấp clipboard (cho nút Copy FEN và Ctrl+V) cho origin nội bộ; mọi quyền khác bị từ chối.
* Nút đóng cửa sổ không tự thoát app: gọi ``close_handler`` (chính sách vòng đời nằm ở ``app.DesktopApp``).
"""
from __future__ import annotations

from typing import Callable

import shiboken6
from PySide6.QtCore import QUrl, Signal
from PySide6.QtGui import QAction, QDesktopServices, QKeySequence
from PySide6.QtWebEngineCore import QWebEnginePage, QWebEngineProfile, QWebEngineSettings
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtWidgets import QMainWindow

try:  # Qt >= 6.8
    from PySide6.QtWebEngineCore import QWebEnginePermission
except ImportError:  # pragma: no cover
    QWebEnginePermission = None


def _same_origin(a: QUrl, b: QUrl) -> bool:
    return a.scheme() == b.scheme() and a.host() == b.host() and a.port() == b.port()


class _ExternalLinkPage(QWebEnginePage):
    """Trang tạm cho target=_blank: mở URL http(s) bằng trình duyệt hệ thống rồi tự huỷ."""

    def __init__(self, profile, opener: Callable[[QUrl], None], parent=None):
        super().__init__(profile, parent)
        self._opener = opener

    def acceptNavigationRequest(self, url, _type, _main):
        self._opener(url)
        self.deleteLater()
        return False


class AppPage(QWebEnginePage):
    def __init__(self, profile, base: QUrl, opener: Callable[[QUrl], None], parent=None):
        super().__init__(profile, parent)
        self.base = base
        self._opener = opener
        if QWebEnginePermission is not None and hasattr(self, "permissionRequested"):
            self.permissionRequested.connect(self._on_permission)

    def acceptNavigationRequest(self, url: QUrl, nav_type, is_main_frame: bool) -> bool:
        if _same_origin(url, self.base) or url.scheme() in ("blob", "data", "about"):
            return True
        if nav_type == QWebEnginePage.NavigationType.NavigationTypeLinkClicked:
            self._opener(url)
        return False

    def createWindow(self, _type):
        return _ExternalLinkPage(self.profile(), self._opener, self)

    def _on_permission(self, perm) -> None:
        ok = (perm.permissionType() == QWebEnginePermission.PermissionType.ClipboardReadWrite
              and _same_origin(perm.origin(), self.base))
        perm.grant() if ok else perm.deny()

    def javaScriptConsoleMessage(self, *_a) -> None:  # không ghi log nội dung trang
        pass


def open_external(url: QUrl) -> None:
    if url.scheme() in ("http", "https"):
        QDesktopServices.openUrl(url)


class MainWindow(QMainWindow):
    page_loaded = Signal(bool)

    def __init__(self, url: str, close_handler: Callable[[], bool] | None = None, opener=open_external):
        super().__init__()
        self.setWindowTitle("MoveTrace")
        self.resize(1200, 860)
        self.close_handler = close_handler
        self.allow_close = False  # True khi app đang thoát
        self.profile = QWebEngineProfile(self)  # không tên = off-the-record
        self.profile.setHttpCacheType(QWebEngineProfile.HttpCacheType.MemoryHttpCache)
        self.profile.setPersistentCookiesPolicy(QWebEngineProfile.PersistentCookiesPolicy.NoPersistentCookies)
        s = self.profile.settings()
        s.setAttribute(QWebEngineSettings.WebAttribute.JavascriptCanAccessClipboard, True)
        s.setAttribute(QWebEngineSettings.WebAttribute.JavascriptCanPaste, True)
        s.setAttribute(QWebEngineSettings.WebAttribute.LocalContentCanAccessRemoteUrls, False)
        s.setAttribute(QWebEngineSettings.WebAttribute.PluginsEnabled, False)
        self.base = QUrl(url)
        self.view = QWebEngineView(self)
        self.page = AppPage(self.profile, self.base, opener, self.view)
        self.view.setPage(self.page)
        self.view.loadFinished.connect(self.page_loaded)
        self.setCentralWidget(self.view)

        menu = self.menuBar().addMenu("&MoveTrace")
        self.act_mascot = QAction("Hiện mascot", self, checkable=True)
        self.act_settings = QAction("Cài đặt mascot…", self)
        self.act_reload = QAction("Tải lại giao diện", self, shortcut=QKeySequence.StandardKey.Refresh)
        self.act_exit = QAction("Thoát MoveTrace", self, shortcut=QKeySequence("Ctrl+Q"))
        self.act_reload.triggered.connect(self.view.reload)
        for a in (self.act_mascot, self.act_settings, None, self.act_reload, None, self.act_exit):
            menu.addSeparator() if a is None else menu.addAction(a)

    def load(self) -> None:
        self.view.setUrl(self.base)

    def closeEvent(self, ev) -> None:
        if self.allow_close or self.close_handler is None:
            ev.accept()
            return
        ev.ignore()
        self.close_handler()

    def dispose(self) -> None:
        """Huỷ page trước profile (tránh cảnh báo/rò của QtWebEngine khi thoát)."""
        self.allow_close = True
        if self.page is None:
            return
        page, self.page = self.page, None
        self.view.setPage(None)
        shiboken6.delete(page)  # xoá ngay, không chờ event loop (lúc thoát có thể không còn vòng lặp)
