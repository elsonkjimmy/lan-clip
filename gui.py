#!/usr/bin/env python3
"""PyQt6 desktop GUI for LAN Clip."""

from __future__ import annotations

import sys
import threading

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QIcon, QPixmap
from PyQt6.QtWidgets import (
    QApplication,
    QComboBox,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QMainWindow,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from clipboard import detect_backend, get_clipboard
from network import get_candidate_ips, get_lan_ip, get_mdns_hostname, render_qr_png
from server import STATIC_DIR, ClipboardState, create_server, make_handler

_STYLESHEET = """
QMainWindow, QWidget {
  background-color: #090d16;
  color: #f8fafc;
  font-family: system-ui, -apple-system, sans-serif;
  font-size: 13px;
}
QGroupBox {
  background-color: #141d2f;
  border: 1px solid #26344d;
  border-radius: 14px;
  margin-top: 12px;
  padding: 14px;
  font-weight: 600;
}
QGroupBox::title {
  subcontrol-origin: margin;
  left: 14px;
  padding: 0 8px;
  color: #38bdf8;
}
QPlainTextEdit, QListWidget, QComboBox {
  background-color: #0b1222;
  color: #f8fafc;
  border: 1px solid #26344d;
  border-radius: 10px;
  padding: 10px;
}
QPlainTextEdit:focus, QComboBox:focus {
  border: 1px solid #38bdf8;
}
QPushButton {
  background-color: #24324a;
  color: #f8fafc;
  border: 1px solid #334155;
  border-radius: 10px;
  padding: 9px 15px;
  font-weight: 600;
}
QPushButton:hover {
  background-color: #334155;
}
QPushButton#primary {
  background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #38bdf8, stop:1 #0284c7);
  color: #f8fafc;
  border: none;
}
QPushButton#primary:hover {
  background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #7dd3fc, stop:1 #0ea5e9);
}
"""


class LanClipWindow(QMainWindow):
    """Main desktop window displaying QR code, phone clipboard, and history."""

    phone_received = pyqtSignal(str, list)

    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("LAN Clip")
        self.resize(760, 620)
        icon_path = STATIC_DIR / "icon.svg"
        if icon_path.is_file():
            self.setWindowIcon(QIcon(str(icon_path)))

        self.backend = detect_backend()
        self.state = ClipboardState(
            self.backend,
            on_change=lambda text, history: self.phone_received.emit(text, history),
        )
        self.server = create_server("0.0.0.0", 8765, make_handler(self.state))
        self.port = self.server.server_address[1]
        self._server_thread = threading.Thread(
            target=self.server.serve_forever, daemon=True
        )
        self._server_thread.start()

        self._build_ui()
        self.phone_received.connect(self._on_phone_received)
        self._populate_interfaces()
        self._load_initial_clipboard()

    def _build_ui(self) -> None:
        root = QWidget()
        self.setCentralWidget(root)
        main_layout = QVBoxLayout(root)
        main_layout.setSpacing(12)
        main_layout.setContentsMargins(16, 16, 16, 16)

        # Connection & QR box
        conn_box = QGroupBox("Connexion téléphone (même réseau Wi-Fi)")
        conn_layout = QHBoxLayout(conn_box)

        self.qr_label = QLabel()
        self.qr_label.setFixedSize(148, 148)
        self.qr_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.qr_label.setStyleSheet(
            "background-color: #ffffff; border-radius: 8px; padding: 4px;"
        )
        conn_layout.addWidget(self.qr_label)

        info_col = QVBoxLayout()
        iface_row = QHBoxLayout()
        iface_row.addWidget(QLabel("Interface réseau :"))
        self.iface_combo = QComboBox()
        self.iface_combo.currentIndexChanged.connect(self._update_url_display)
        iface_row.addWidget(self.iface_combo, 1)
        info_col.addLayout(iface_row)

        url_row = QHBoxLayout()
        self.url_label = QLabel()
        self.url_label.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse
        )
        self.url_label.setStyleSheet(
            "font-size: 15px; font-weight: bold; color: #38bdf8;"
        )
        copy_url_btn = QPushButton("Copier l'URL")
        copy_url_btn.clicked.connect(self._copy_url)
        url_row.addWidget(self.url_label, 1)
        url_row.addWidget(copy_url_btn)
        info_col.addLayout(url_row)

        self.status_label = QLabel(
            f"Serveur actif (port {self.port}, backend : {self.backend.name})"
        )
        self.status_label.setStyleSheet("color: #22c55e;")
        info_col.addWidget(self.status_label)

        tip_label = QLabel(
            f"Si la page ne s'ouvre pas sur votre téléphone, autorisez le port :\n"
            f"sudo ufw allow {self.port}/tcp"
        )
        tip_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        tip_label.setStyleSheet("color: #94a3b8; font-size: 12px;")
        info_col.addWidget(tip_label)
        info_col.addStretch()

        conn_layout.addLayout(info_col, 1)
        main_layout.addWidget(conn_box)

        # Two-way clipboard panels
        panels_row = QHBoxLayout()

        phone_box = QGroupBox("Reçu du téléphone (Téléphone → PC)")
        phone_layout = QVBoxLayout(phone_box)
        self.phone_text = QPlainTextEdit()
        self.phone_text.setReadOnly(True)
        self.phone_text.setPlaceholderText(
            "Le texte envoyé depuis votre téléphone apparaîtra ici en direct..."
        )
        phone_layout.addWidget(self.phone_text)
        phone_btns = QHBoxLayout()
        copy_phone_btn = QPushButton("Copier dans le presse-papiers")
        copy_phone_btn.setObjectName("primary")
        copy_phone_btn.clicked.connect(self._copy_phone_text)
        clear_phone_btn = QPushButton("Effacer")
        clear_phone_btn.clicked.connect(self.phone_text.clear)
        phone_btns.addWidget(copy_phone_btn, 1)
        phone_btns.addWidget(clear_phone_btn)
        phone_layout.addLayout(phone_btns)
        panels_row.addWidget(phone_box, 1)

        pc_box = QGroupBox("Envoyer vers le téléphone (PC → Téléphone)")
        pc_layout = QVBoxLayout(pc_box)
        self.pc_text = QPlainTextEdit()
        self.pc_text.setPlaceholderText(
            "Tapez ou collez ici pour partager avec votre téléphone..."
        )
        pc_layout.addWidget(self.pc_text)
        pc_btns = QHBoxLayout()
        send_pc_btn = QPushButton("Envoyer au téléphone")
        send_pc_btn.setObjectName("primary")
        send_pc_btn.clicked.connect(self._send_to_phone)
        read_pc_btn = QPushButton("Lire presse-papiers PC")
        read_pc_btn.clicked.connect(self._load_initial_clipboard)
        pc_btns.addWidget(send_pc_btn, 1)
        pc_btns.addWidget(read_pc_btn)
        pc_layout.addLayout(pc_btns)
        panels_row.addWidget(pc_box, 1)

        main_layout.addLayout(panels_row, 2)

        # History box
        hist_box = QGroupBox("Historique récent (cliquez pour copier)")
        hist_layout = QVBoxLayout(hist_box)
        self.history_list = QListWidget()
        self.history_list.itemClicked.connect(self._on_history_clicked)
        hist_layout.addWidget(self.history_list)
        main_layout.addWidget(hist_box, 1)

    def _populate_interfaces(self) -> None:
        candidates = get_candidate_ips()
        if not candidates:
            candidates = [("default", get_lan_ip())]
        for iface, ip_addr in candidates:
            self.iface_combo.addItem(f"{iface} ({ip_addr})", ip_addr)
        mdns = get_mdns_hostname()
        self.iface_combo.addItem(f"Lien fixe mDNS ({mdns})", mdns)
        self._update_url_display()

    def _current_url(self) -> str:
        ip_addr = self.iface_combo.currentData() or get_lan_ip()
        return f"http://{ip_addr}:{self.port}"

    def _update_url_display(self) -> None:
        url = self._current_url()
        self.url_label.setText(url)
        png = render_qr_png(url)
        if png:
            pixmap = QPixmap()
            pixmap.loadFromData(png, "PNG")
            self.qr_label.setPixmap(
                pixmap.scaled(
                    140,
                    140,
                    Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.SmoothTransformation,
                )
            )
        else:
            self.qr_label.setText("QR indisponible")

    def _load_initial_clipboard(self) -> None:
        try:
            text = get_clipboard(self.backend)
            if text:
                self.pc_text.setPlainText(text)
        except Exception:  # noqa: BLE001
            pass

    def _copy_to_qt_and_system(self, text: str) -> None:
        if not text:
            return
        qt_clip = QApplication.clipboard()
        if qt_clip is not None:
            qt_clip.setText(text)
        self.state.write(text, notify=False)

    def _on_phone_received(self, text: str, history: list[str]) -> None:
        self.phone_text.setPlainText(text)
        qt_clip = QApplication.clipboard()
        if qt_clip is not None:
            qt_clip.setText(text)
        self._refresh_history(history)
        self.status_label.setText(f"Reçu du téléphone ({len(text)} caractères)")

    def _refresh_history(self, history: list[str]) -> None:
        self.history_list.clear()
        for item in history:
            preview = item.replace("\n", " ")[:120]
            self.history_list.addItem(preview)
            list_item = self.history_list.item(self.history_list.count() - 1)
            if list_item is not None:
                list_item.setData(Qt.ItemDataRole.UserRole, item)

    def _copy_url(self) -> None:
        self._copy_to_qt_and_system(self._current_url())
        self.status_label.setText("URL copiée dans le presse-papiers !")

    def _copy_phone_text(self) -> None:
        text = self.phone_text.toPlainText()
        if text:
            self._copy_to_qt_and_system(text)
            self.status_label.setText("Texte du téléphone copié sur le PC !")

    def _send_to_phone(self) -> None:
        text = self.pc_text.toPlainText()
        if not text:
            return
        history = self.state.write(text, notify=False)
        qt_clip = QApplication.clipboard()
        if qt_clip is not None:
            qt_clip.setText(text)
        self._refresh_history(history)
        self.status_label.setText("Prêt pour le téléphone !")

    def _on_history_clicked(self, item: object) -> None:
        full_text = item.data(Qt.ItemDataRole.UserRole)  # type: ignore[attr-defined]
        if isinstance(full_text, str):
            self.phone_text.setPlainText(full_text)
            self._copy_to_qt_and_system(full_text)
            self.status_label.setText("Élément d'historique copié !")

    def closeEvent(self, event: object) -> None:  # noqa: N802
        self.server.shutdown()
        self.server.server_close()
        super().closeEvent(event)  # type: ignore[arg-type]


def main() -> None:
    app = QApplication(sys.argv)
    app.setStyleSheet(_STYLESHEET)
    window = LanClipWindow()
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
