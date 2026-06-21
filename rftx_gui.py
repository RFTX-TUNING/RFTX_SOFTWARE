"""RFTX TUNING GUI — RFTX-TUNING. USE AT YOUR OWN RISK."""

import sys
import os
import time
from PyQt5.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QPushButton,
    QLabel, QProgressBar, QComboBox, QMessageBox, QFileDialog, QTabWidget,
    QTextEdit, QSplashScreen, QToolTip, QGridLayout, QLineEdit
)
from PyQt5.QtGui import QFont, QPixmap, QIcon, QPalette, QColor
from PyQt5.QtCore import Qt, QThread, pyqtSignal
from RFTX_FLASHER import BMWFlasher, HSFZ_DEFAULT_HOST, HSFZ_ECU_TARGETS, FLASHABLE_HSFZ_TARGETS
from tune_matcher import TuneMatcher
from bmw_irom_patcher import detect_irom, describe_irom, patch_irom, patch_irom_file
from bmw_mevd_cal_patcher import (
    classify_mevd_security,
    detect_mevd_cal,
    patch_cal,
    patch_cal_file,
    MEVD17_CAL_SIZE,
)
import logging

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler("RFTX.log"),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger('RFTX.GUI')


class MSportTheme:
    """Subtle cyan-on-charcoal theme inspired by BMW M Sport trim."""

    BG_DEEP = "#0A0A0C"
    BG_WINDOW = "#121418"
    BG_PANEL = "#1A1D22"
    BG_INPUT = "#232830"
    BG_HOVER = "#2A3038"
    ACCENT = "#00C8E8"
    ACCENT_DIM = "#008FA8"
    ACCENT_BRIGHT = "#5CE1FF"
    ACCENT_BORDER = "#1E6B7A"
    TEXT = "#E8EAED"
    TEXT_MUTED = "#9CA3AD"
    TEXT_DIM = "#6B7280"
    ERROR = "#FF6B6B"
    WARNING_TEXT = "#E8C547"
    WARNING_BG = "#1E1B14"
    WARNING_BORDER = "#7A6520"
    DANGER_BG = "#221518"
    DANGER_BORDER = "#8B3040"

    @classmethod
    def apply_palette(cls, widget) -> None:
        palette = QPalette()
        palette.setColor(QPalette.Window, QColor(cls.BG_WINDOW))
        palette.setColor(QPalette.WindowText, QColor(cls.TEXT))
        palette.setColor(QPalette.Base, QColor(cls.BG_INPUT))
        palette.setColor(QPalette.AlternateBase, QColor(cls.BG_PANEL))
        palette.setColor(QPalette.Text, QColor(cls.TEXT))
        palette.setColor(QPalette.Button, QColor(cls.BG_PANEL))
        palette.setColor(QPalette.ButtonText, QColor(cls.TEXT))
        palette.setColor(QPalette.Highlight, QColor(cls.ACCENT_DIM))
        palette.setColor(QPalette.HighlightedText, QColor(cls.BG_DEEP))
        widget.setPalette(palette)

    @classmethod
    def global_stylesheet(cls) -> str:
        return f"""
            QMainWindow, QWidget {{
                background-color: {cls.BG_WINDOW};
                color: {cls.TEXT};
            }}
            QLabel {{
                color: {cls.TEXT};
            }}
            QComboBox, QLineEdit {{
                padding: 6px;
                background: {cls.BG_INPUT};
                color: {cls.TEXT};
                border: 1px solid {cls.ACCENT_BORDER};
                border-radius: 4px;
            }}
            QComboBox:hover, QLineEdit:hover {{
                border-color: {cls.ACCENT};
            }}
            QComboBox::drop-down {{
                border: none;
            }}
            QComboBox QAbstractItemView {{
                background: {cls.BG_INPUT};
                color: {cls.TEXT};
                selection-background-color: {cls.ACCENT_DIM};
            }}
            QTextEdit {{
                background: {cls.BG_INPUT};
                color: {cls.TEXT};
                padding: 10px;
                border: 1px solid {cls.ACCENT_BORDER};
                border-radius: 4px;
            }}
            QScrollBar:vertical {{
                background: {cls.BG_PANEL};
                width: 10px;
            }}
            QScrollBar::handle:vertical {{
                background: {cls.ACCENT_BORDER};
                border-radius: 4px;
                min-height: 24px;
            }}
            QScrollBar::handle:vertical:hover {{
                background: {cls.ACCENT};
            }}
        """

    @classmethod
    def header_style(cls) -> str:
        return f"""
            QWidget {{
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                    stop:0 {cls.BG_PANEL}, stop:1 {cls.BG_DEEP});
                border-left: 4px solid {cls.ACCENT};
                border-bottom: 2px solid {cls.ACCENT_DIM};
                border-radius: 6px;
                padding: 10px;
            }}
        """

    @classmethod
    def tabs_style(cls) -> str:
        return f"""
            QTabWidget::pane {{
                border: 1px solid {cls.ACCENT_BORDER};
                background: {cls.BG_PANEL};
                margin: 5px;
                border-radius: 4px;
            }}
            QTabBar::tab {{
                background: {cls.BG_INPUT};
                color: {cls.TEXT_MUTED};
                padding: 10px 18px;
                border: 1px solid {cls.ACCENT_BORDER};
                border-bottom: none;
                border-top-left-radius: 4px;
                border-top-right-radius: 4px;
                margin-right: 3px;
            }}
            QTabBar::tab:selected {{
                background: {cls.BG_PANEL};
                color: {cls.ACCENT_BRIGHT};
                border-color: {cls.ACCENT};
                border-bottom: 2px solid {cls.ACCENT};
            }}
            QTabBar::tab:hover {{
                background: {cls.BG_HOVER};
                color: {cls.TEXT};
            }}
        """

    @classmethod
    def button_style(cls) -> str:
        return f"""
            QPushButton {{
                background: {cls.BG_INPUT};
                color: {cls.TEXT};
                border: 1px solid {cls.ACCENT};
                border-radius: 4px;
                padding: 8px 14px;
                font: 12pt "Segoe UI Semibold", "Segoe UI";
            }}
            QPushButton:hover {{
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                    stop:0 {cls.ACCENT_DIM}, stop:1 {cls.ACCENT});
                color: {cls.BG_DEEP};
                border-color: {cls.ACCENT_BRIGHT};
            }}
            QPushButton:pressed {{
                background: {cls.ACCENT_DIM};
                color: {cls.TEXT};
            }}
            QPushButton:disabled {{
                background: {cls.BG_PANEL};
                color: {cls.TEXT_DIM};
                border-color: {cls.ACCENT_BORDER};
            }}
        """

    @classmethod
    def progress_style(cls) -> str:
        return f"""
            QProgressBar {{
                background: {cls.BG_INPUT};
                border: 1px solid {cls.ACCENT_BORDER};
                border-radius: 5px;
                text-align: center;
                color: {cls.TEXT};
            }}
            QProgressBar::chunk {{
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                    stop:0 {cls.ACCENT_DIM}, stop:1 {cls.ACCENT_BRIGHT});
                border-radius: 4px;
            }}
        """

    @classmethod
    def ecu_value_style(cls) -> str:
        return (
            f"color: {cls.TEXT_MUTED}; background: {cls.BG_INPUT}; "
            f"padding: 8px; border-radius: 4px; border: 1px solid {cls.ACCENT_BORDER};"
        )

    @classmethod
    def section_title_style(cls) -> str:
        return f"color: {cls.ACCENT_BRIGHT}; padding: 10px; letter-spacing: 1px;"

    @classmethod
    def notice_warning_style(cls) -> str:
        return (
            f"color: {cls.WARNING_TEXT}; background: {cls.WARNING_BG}; padding: 10px; "
            f"border: 1px solid {cls.WARNING_BORDER}; border-left: 4px solid {cls.ACCENT}; "
            f"border-radius: 4px;"
        )

    @classmethod
    def notice_danger_style(cls) -> str:
        return (
            f"color: {cls.ERROR}; background: {cls.DANGER_BG}; padding: 10px; "
            f"border: 1px solid {cls.DANGER_BORDER}; border-left: 4px solid {cls.ERROR}; "
            f"border-radius: 4px;"
        )

    @classmethod
    def panel_style(cls) -> str:
        return (
            f"background: {cls.BG_INPUT}; color: {cls.TEXT}; padding: 10px; "
            f"border: 1px solid {cls.ACCENT_BORDER}; border-radius: 4px;"
        )

    @classmethod
    def footer_style(cls) -> str:
        return (
            f"color: {cls.TEXT_DIM}; padding: 10px; "
            f"border-top: 1px solid {cls.ACCENT_BORDER}; letter-spacing: 0.5px;"
        )

    @classmethod
    def splash_style(cls) -> str:
        return f"background-color: {cls.BG_DEEP}; border: 2px solid {cls.ACCENT_DIM};"


class FlasherThread(QThread):
    """Thread for running BMWFlasher operations."""
    progress = pyqtSignal(float)
    log = pyqtSignal(str)
    finished = pyqtSignal(bool, str, dict)
    status = pyqtSignal(str)

    def __init__(self, flasher, operation, **kwargs):
        super().__init__()
        self.flasher = flasher
        self.operation = operation
        self.kwargs = kwargs

    def run(self):
        try:
            if self.operation == "connect":
                self.status.emit("Connecting to ECU...")
                success = self.flasher.connect(
                    port_name=self.kwargs.get("port"),
                    interface=self.kwargs.get("interface"),
                    enet_host=self.kwargs.get("enet_host"),
                    enet_target=self.kwargs.get("enet_target"),
                )
                self.finished.emit(success, "Connected to ECU" if success else "Failed to connect to ECU", {})
            elif self.operation == "read_info":
                self.status.emit("Reading ECU information...")
                info = self.flasher.read_ecu_info()
                self.finished.emit(True, "ECU info read successfully", info)
            elif self.operation == "backup":
                self.status.emit("Backing up ECU...")
                def progress_callback(percent):
                    self.progress.emit(percent)
                try:
                    backup_file = self.flasher.backup_ecu(self.kwargs.get("backup_path"), progress_callback)
                    self.finished.emit(True, f"Backup saved to {backup_file}", {})
                finally:
                    self.flasher.restore_vehicle_after_diagnostic()
            elif self.operation == "flash":
                self.status.emit("Flashing ECU... Monitor the progress bar. Do not disconnect the cable or power during flashing.")
                def progress_callback(percent):
                    self.progress.emit(percent)
                try:
                    self.flasher.flash_ecu(self.kwargs.get("flash_file"), progress_callback)
                    self.finished.emit(True, "Flash completed successfully", {})
                finally:
                    self.flasher.restore_vehicle_after_diagnostic()
            elif self.operation == "flash_cal":
                self.status.emit("Partial cal flash in progress... Do not disconnect power.")
                def progress_callback(percent):
                    self.progress.emit(percent)
                try:
                    self.flasher.flash_cal_only(
                        self.kwargs.get("flash_file", ""),
                        progress_callback,
                    )
                    self.finished.emit(True, "Cal flash completed successfully", {})
                finally:
                    self.flasher.restore_vehicle_after_diagnostic()
            elif self.operation == "flash_cal_patch":
                self.status.emit("Patching and flashing cal sector (Wave1)...")
                def progress_callback(percent):
                    self.progress.emit(percent)
                try:
                    self.flasher.flash_cal_patch(
                        self.kwargs.get("stock_cal_path"),
                        progress_callback,
                    )
                    self.finished.emit(True, "Cal patch flash completed successfully", {})
                finally:
                    self.flasher.restore_vehicle_after_diagnostic()
            elif self.operation == "read_dtcs":
                self.status.emit("Reading DTCs...")
                dtcs = self.flasher.read_dtcs()
                self.finished.emit(True, "DTCs read successfully", {"dtcs": dtcs})
            elif self.operation == "clear_dtcs":
                self.status.emit("Clearing DTCs...")
                success = self.flasher.clear_dtcs()
                self.finished.emit(success, "DTCs cleared successfully" if success else "Failed to clear DTCs", {})
            elif self.operation == "reset":
                self.status.emit("Resetting ECU...")
                success = self.flasher.reset_ecu()
                self.finished.emit(success, "ECU reset successfully" if success else "Failed to reset ECU", {})
        except Exception as e:
            self.finished.emit(False, f"Error: {str(e)}", {})

class RFTXMainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.flasher = BMWFlasher()
        os.makedirs("tunes", exist_ok=True)
        self.tune_matcher = TuneMatcher(tunes_directory="tunes")
        self.init_ui()
        self.setup_logging()
        self.thread = None
        self.ecu_info = {}

    def init_ui(self):
        self.setWindowTitle("RFTX TUNING – BMW ECU Flasher")
        self.setGeometry(100, 100, 1100, 800)
        self.setWindowIcon(QIcon("icon.png"))  # Optional: add an icon.png file

        T = MSportTheme
        MSportTheme.apply_palette(self)
        self.setStyleSheet(T.global_stylesheet())

        # Central widget and layout
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        main_layout = QVBoxLayout(central_widget)
        main_layout.setContentsMargins(10, 10, 10, 10)
        main_layout.setSpacing(10)

        # Header — M Sport stripe accent
        header_widget = QWidget()
        header_widget.setStyleSheet(T.header_style())
        header_layout = QHBoxLayout(header_widget)
        stripe_label = QLabel("///")
        stripe_label.setFont(QFont("Segoe UI", 14, QFont.Bold))
        stripe_label.setStyleSheet(f"color: {T.ACCENT}; padding: 0 6px 0 2px; border: none; background: transparent;")
        header_layout.addWidget(stripe_label)
        header_label = QLabel("RFTX TUNING")
        header_label.setFont(QFont("Segoe UI", 24, QFont.Bold))
        header_label.setStyleSheet(f"color: {T.TEXT}; padding: 5px; border: none; background: transparent;")
        header_layout.addWidget(header_label)
        m_sport_tag = QLabel("M SPORT")
        m_sport_tag.setFont(QFont("Segoe UI", 9, QFont.Bold))
        m_sport_tag.setStyleSheet(
            f"color: {T.BG_DEEP}; background: {T.ACCENT}; padding: 3px 8px; "
            f"border-radius: 3px; letter-spacing: 2px; border: none;"
        )
        header_layout.addWidget(m_sport_tag)
        header_layout.addStretch()
        credit_label = QLabel("ENET Mod: Chavezsd92")
        credit_label.setFont(QFont("Segoe UI", 9))
        credit_label.setStyleSheet(f"color: {T.TEXT_MUTED}; padding: 5px; border: none; background: transparent;")
        header_layout.addWidget(credit_label)
        main_layout.addWidget(header_widget)

        # Tabs
        self.tabs = QTabWidget()
        self.tabs.setStyleSheet(T.tabs_style())
        main_layout.addWidget(self.tabs)

        button_style = T.button_style()

        # Home Tab
        home_widget = QWidget()
        home_layout = QVBoxLayout(home_widget)
        home_layout.setSpacing(10)
        home_label = QLabel("Connect to Your BMW ECU")
        home_label.setFont(QFont("Segoe UI", 16))
        home_label.setAlignment(Qt.AlignCenter)
        home_label.setStyleSheet(T.section_title_style())
        home_layout.addWidget(home_label)

        port_group = QWidget()
        port_layout = QVBoxLayout(port_group)

        interface_row = QHBoxLayout()
        interface_label = QLabel("Interface:")
        interface_label.setFont(QFont("Segoe UI", 12))
        self.interface_combo = QComboBox()
        self.interface_combo.addItem("K+DCAN (Serial)", BMWFlasher.INTERFACE_KDCAN)
        self.interface_combo.addItem("ENET (HSFZ)", BMWFlasher.INTERFACE_ENET)
        self.interface_combo.addItem("ENET (DoIP)", BMWFlasher.INTERFACE_DOIP)
        self.interface_combo.addItem("ENET CAN Tunnel", BMWFlasher.INTERFACE_ENET_CAN)
        self.interface_combo.setStyleSheet(
            f"padding: 6px; background: {T.BG_INPUT}; color: {T.TEXT}; "
            f"border: 1px solid {T.ACCENT_BORDER}; border-radius: 4px;"
        )
        self.interface_combo.currentIndexChanged.connect(self.on_interface_changed)
        interface_row.addWidget(interface_label)
        interface_row.addWidget(self.interface_combo)
        port_layout.addLayout(interface_row)

        self.kdcan_row = QWidget()
        kdcan_layout = QHBoxLayout(self.kdcan_row)
        port_label = QLabel("COM Port:")
        port_label.setFont(QFont("Segoe UI", 12))
        self.port_combo = QComboBox()
        self.port_combo.addItems(self.flasher.find_available_ports())
        self.port_combo.setStyleSheet(
            f"padding: 6px; background: {T.BG_INPUT}; color: {T.TEXT}; "
            f"border: 1px solid {T.ACCENT_BORDER}; border-radius: 4px;"
        )
        kdcan_layout.addWidget(port_label)
        kdcan_layout.addWidget(self.port_combo)
        port_layout.addWidget(self.kdcan_row)

        self.enet_row = QWidget()
        enet_layout = QHBoxLayout(self.enet_row)
        enet_label = QLabel("Gateway IP:")
        enet_label.setFont(QFont("Segoe UI", 12))
        self.enet_host_input = QLineEdit(HSFZ_DEFAULT_HOST)
        self.enet_host_input.setStyleSheet(
            f"padding: 6px; background: {T.BG_INPUT}; color: {T.TEXT}; "
            f"border: 1px solid {T.ACCENT_BORDER}; border-radius: 4px;"
        )
        self.enet_target_label = QLabel("ECU Target:")
        self.enet_target_label.setFont(QFont("Segoe UI", 12))
        self.enet_target_combo = QComboBox()
        for name, addr in HSFZ_ECU_TARGETS.items():
            self.enet_target_combo.addItem(f"{name} (0x{addr:02X})", addr)
        dme_index = self.enet_target_combo.findData(HSFZ_ECU_TARGETS["DME (Engine)"])
        if dme_index >= 0:
            self.enet_target_combo.setCurrentIndex(dme_index)
        self.enet_target_combo.setStyleSheet(
            f"padding: 6px; background: {T.BG_INPUT}; color: {T.TEXT}; "
            f"border: 1px solid {T.ACCENT_BORDER}; border-radius: 4px;"
        )
        self.discover_enet_button = QPushButton("Discover")
        self.discover_enet_button.setStyleSheet(button_style)
        self.discover_enet_button.clicked.connect(self.on_discover_enet_clicked)
        enet_layout.addWidget(enet_label)
        enet_layout.addWidget(self.enet_host_input)
        enet_layout.addWidget(self.enet_target_label)
        enet_layout.addWidget(self.enet_target_combo)
        enet_layout.addWidget(self.discover_enet_button)
        port_layout.addWidget(self.enet_row)
        self.enet_row.setVisible(False)

        connect_row = QHBoxLayout()
        self.connect_button = QPushButton("Connect")
        self.connect_button.setStyleSheet(button_style)
        self.connect_button.setToolTip("Connect to the ECU using the selected interface")
        self.connect_button.clicked.connect(self.on_connect_clicked)
        connect_row.addStretch()
        connect_row.addWidget(self.connect_button)
        connect_row.addStretch()
        port_layout.addLayout(connect_row)

        home_layout.addWidget(port_group)

        # ECU Info Display
        ecu_info_widget = QWidget()
        ecu_info_layout = QGridLayout(ecu_info_widget)
        ecu_info_layout.setSpacing(10)
        labels = ["VIN:", "ECU ID:", "Software Version:", "Hardware Version:", "ECU Type:", "Bootloader Mode:"]
        self.ecu_info_labels = {}
        for i, text in enumerate(labels):
            label = QLabel(text)
            label.setFont(QFont("Segoe UI", 12))
            label.setStyleSheet(f"color: {T.TEXT};")
            value = QLabel("Not connected")
            value.setFont(QFont("Segoe UI", 12))
            value.setStyleSheet(T.ecu_value_style())
            ecu_info_layout.addWidget(label, i, 0)
            ecu_info_layout.addWidget(value, i, 1)
            self.ecu_info_labels[text.strip(":")] = value
        home_layout.addWidget(ecu_info_widget)
        home_layout.addStretch()
        self.tabs.addTab(home_widget, "Home")

        # Flash Tab
        flash_widget = QWidget()
        flash_layout = QVBoxLayout(flash_widget)
        flash_layout.setSpacing(10)
        flash_label = QLabel("Flash Your ECU")
        flash_label.setFont(QFont("Segoe UI", 16))
        flash_label.setAlignment(Qt.AlignCenter)
        flash_label.setStyleSheet(T.section_title_style())
        flash_layout.addWidget(flash_label)

        self.mg1_notice_label = QLabel(
            "MG1 / MD1 OBD flash over ENET: COMING SOON — use the iROM Patcher tab for "
            "bench unlock workflow. USE AT YOUR OWN RISK."
        )
        self.mg1_notice_label.setWordWrap(True)
        self.mg1_notice_label.setFont(QFont("Segoe UI", 10))
        self.mg1_notice_label.setStyleSheet(T.notice_warning_style())
        self.mg1_notice_label.setVisible(False)
        flash_layout.addWidget(self.mg1_notice_label)

        flash_button_group = QWidget()
        flash_button_layout = QHBoxLayout(flash_button_group)
        self.select_file_button = QPushButton("Select .bin File")
        self.select_file_button.setStyleSheet(button_style)
        self.select_file_button.setToolTip("Choose a .bin tune file to flash")
        self.select_file_button.clicked.connect(self.on_select_file_clicked)
        self.flash_button = QPushButton("Flash ECU")
        self.flash_button.setStyleSheet(button_style)
        self.flash_button.setToolTip("Start flashing the selected .bin file to the ECU")
        self.flash_button.setEnabled(False)
        self.flash_button.clicked.connect(self.on_flash_clicked)
        flash_button_layout.addWidget(self.select_file_button)
        flash_button_layout.addWidget(self.flash_button)
        flash_layout.addWidget(flash_button_group)

        self.selected_file_label = QLabel("No file selected")
        self.selected_file_label.setFont(QFont("Segoe UI", 12))
        self.selected_file_label.setStyleSheet(f"color: {T.TEXT_MUTED}; padding: 5px;")
        flash_layout.addWidget(self.selected_file_label)

        self.progress_bar = QProgressBar()
        self.progress_bar.setTextVisible(True)
        self.progress_bar.setStyleSheet(T.progress_style())
        flash_layout.addWidget(self.progress_bar)

        self.status_label = QLabel("")
        self.status_label.setFont(QFont("Segoe UI", 12))
        self.status_label.setStyleSheet(f"color: {T.ERROR}; padding: 5px;")
        self.status_label.setAlignment(Qt.AlignCenter)
        flash_layout.addWidget(self.status_label)

        self.tune_list = QTextEdit()
        self.tune_list.setReadOnly(True)
        self.tune_list.setPlaceholderText("Matching tunes will appear here after ECU info is read")
        self.tune_list.setStyleSheet(T.panel_style())
        flash_layout.addWidget(self.tune_list)
        flash_layout.addStretch()
        self.tabs.addTab(flash_widget, "Flash")

        # iROM Patcher Tab (offline — no ECU connection required)
        irom_widget = QWidget()
        irom_layout = QVBoxLayout(irom_widget)
        irom_layout.setSpacing(10)
        irom_title = QLabel("iROM Unlock / OBD Patch Tool")
        irom_title.setFont(QFont("Segoe UI", 16))
        irom_title.setAlignment(Qt.AlignCenter)
        irom_title.setStyleSheet(T.section_title_style())
        irom_layout.addWidget(irom_title)

        irom_credit = QLabel("iROM patch logic based on BMW IROM PATCHER by Jtootie")
        irom_credit.setFont(QFont("Segoe UI", 9))
        irom_credit.setStyleSheet(f"color: {T.TEXT_MUTED}; padding: 2px;")
        irom_credit.setAlignment(Qt.AlignCenter)
        irom_layout.addWidget(irom_credit)

        irom_warning = QLabel(
            "USE AT YOUR OWN RISK. Patching or flashing the wrong file can permanently "
            "damage your ECU. Always keep an original backup. Intended for bench/boot-mode "
            "workflow until MG1 OBD programming is released."
        )
        irom_warning.setWordWrap(True)
        irom_warning.setFont(QFont("Segoe UI", 10))
        irom_warning.setStyleSheet(T.notice_danger_style())
        irom_layout.addWidget(irom_warning)

        irom_button_row = QHBoxLayout()
        self.irom_select_button = QPushButton("Select iROM .bin")
        self.irom_select_button.setStyleSheet(button_style)
        self.irom_select_button.clicked.connect(self.on_irom_select_clicked)
        self.irom_patch_button = QPushButton("Patch & Save...")
        self.irom_patch_button.setStyleSheet(button_style)
        self.irom_patch_button.setEnabled(False)
        self.irom_patch_button.clicked.connect(self.on_irom_patch_clicked)
        irom_button_row.addWidget(self.irom_select_button)
        irom_button_row.addWidget(self.irom_patch_button)
        irom_layout.addLayout(irom_button_row)

        self.irom_file_label = QLabel("No file selected")
        self.irom_file_label.setFont(QFont("Segoe UI", 11))
        self.irom_file_label.setStyleSheet(f"color: {T.TEXT_MUTED}; padding: 5px;")
        irom_layout.addWidget(self.irom_file_label)

        self.irom_info_text = QTextEdit()
        self.irom_info_text.setReadOnly(True)
        self.irom_info_text.setPlaceholderText("Select an iROM BIN to see detection details and patch preview")
        self.irom_info_text.setStyleSheet(T.panel_style())
        irom_layout.addWidget(self.irom_info_text)
        self.irom_input_path = None
        self.tabs.addTab(irom_widget, "iROM Patcher")

        # Cal Patcher Tab (MEVD17.2 Wave1 — offline patch + OBD partial cal flash)
        cal_widget = QWidget()
        cal_layout = QVBoxLayout(cal_widget)
        cal_layout.setSpacing(10)
        cal_title = QLabel("MEVD17.2 Wave1 Cal Patcher")
        cal_title.setFont(QFont("Segoe UI", 16))
        cal_title.setAlignment(Qt.AlignCenter)
        cal_title.setStyleSheet(T.section_title_style())
        cal_layout.addWidget(cal_title)

        cal_warning = QLabel(
            "USE AT YOUR OWN RISK. Cal patching and partial flashing can permanently "
            "damage your ECU. Wave1 OBD cal flash requires ENET to DME 0x12, ignition ON, "
            "engine OFF, Park, and stable 12V+ power. Add cal_refs/stock.bin + patched.bin "
            "to derive patch rules for your SWFK."
        )
        cal_warning.setWordWrap(True)
        cal_warning.setFont(QFont("Segoe UI", 10))
        cal_warning.setStyleSheet(T.notice_danger_style())
        cal_layout.addWidget(cal_warning)

        cal_offline_row = QHBoxLayout()
        self.cal_select_button = QPushButton("Select Cal .bin")
        self.cal_select_button.setStyleSheet(button_style)
        self.cal_select_button.clicked.connect(self.on_cal_select_clicked)
        self.cal_patch_save_button = QPushButton("Patch & Save...")
        self.cal_patch_save_button.setStyleSheet(button_style)
        self.cal_patch_save_button.setEnabled(False)
        self.cal_patch_save_button.clicked.connect(self.on_cal_patch_save_clicked)
        cal_offline_row.addWidget(self.cal_select_button)
        cal_offline_row.addWidget(self.cal_patch_save_button)
        cal_layout.addLayout(cal_offline_row)

        cal_online_row = QHBoxLayout()
        self.cal_flash_patch_button = QPushButton("Patch && Flash Cal (Wave1 OBD)")
        self.cal_flash_patch_button.setStyleSheet(button_style)
        self.cal_flash_patch_button.setEnabled(False)
        self.cal_flash_patch_button.clicked.connect(self.on_cal_flash_patch_clicked)
        self.cal_flash_only_button = QPushButton("Flash Cal Only")
        self.cal_flash_only_button.setStyleSheet(button_style)
        self.cal_flash_only_button.setEnabled(False)
        self.cal_flash_only_button.clicked.connect(self.on_cal_flash_only_clicked)
        cal_online_row.addWidget(self.cal_flash_patch_button)
        cal_online_row.addWidget(self.cal_flash_only_button)
        cal_layout.addLayout(cal_online_row)

        self.cal_file_label = QLabel("No cal file selected")
        self.cal_file_label.setFont(QFont("Segoe UI", 11))
        self.cal_file_label.setStyleSheet(f"color: {T.TEXT_MUTED}; padding: 5px;")
        cal_layout.addWidget(self.cal_file_label)

        self.cal_info_text = QTextEdit()
        self.cal_info_text.setReadOnly(True)
        self.cal_info_text.setPlaceholderText(
            "Connect to read SVK/Wave level, or select a cal BIN for offline patch preview"
        )
        self.cal_info_text.setStyleSheet(T.panel_style())
        cal_layout.addWidget(self.cal_info_text)
        self.cal_input_path = None
        self.cal_flash_file_path = None
        self.tabs.addTab(cal_widget, "Cal Patcher")

        # DTC Tab
        dtc_widget = QWidget()
        dtc_layout = QVBoxLayout(dtc_widget)
        dtc_layout.setSpacing(10)
        self.read_dtc_button = QPushButton("Read DTCs")
        self.read_dtc_button.setStyleSheet(button_style)
        self.read_dtc_button.setToolTip("Read Diagnostic Trouble Codes from the ECU")
        self.read_dtc_button.clicked.connect(self.on_read_dtc_clicked)
        self.clear_dtc_button = QPushButton("Clear DTCs")
        self.clear_dtc_button.setStyleSheet(button_style)
        self.clear_dtc_button.setToolTip("Clear all Diagnostic Trouble Codes from the ECU")
        self.clear_dtc_button.clicked.connect(self.on_clear_dtc_clicked)
        dtc_layout.addWidget(self.read_dtc_button)
        dtc_layout.addWidget(self.clear_dtc_button)
        self.dtc_list = QTextEdit()
        self.dtc_list.setReadOnly(True)
        self.dtc_list.setPlaceholderText("DTCs will appear here after reading")
        self.dtc_list.setStyleSheet(T.panel_style())
        dtc_layout.addWidget(self.dtc_list)
        dtc_layout.addStretch()
        self.tabs.addTab(dtc_widget, "DTC")

        # Logs Tab
        logs_widget = QWidget()
        logs_layout = QVBoxLayout(logs_widget)
        logs_layout.setSpacing(10)
        self.log_text = QTextEdit()
        self.log_text.setReadOnly(True)
        self.log_text.setPlaceholderText("Operation logs will appear here")
        self.log_text.setStyleSheet(T.panel_style())
        logs_layout.addWidget(self.log_text)
        self.tabs.addTab(logs_widget, "Logs")

        # Settings Tab
        settings_widget = QWidget()
        settings_layout = QVBoxLayout(settings_widget)
        settings_layout.setSpacing(10)
        self.backup_button = QPushButton("Backup ECU")
        self.backup_button.setStyleSheet(button_style)
        self.backup_button.setToolTip("Create a backup of the ECU's current firmware")
        self.backup_button.clicked.connect(self.on_backup_clicked)
        self.reset_button = QPushButton("Reset ECU")
        self.reset_button.setStyleSheet(button_style)
        self.reset_button.setToolTip("Reset the ECU to its default state")
        self.reset_button.clicked.connect(self.on_reset_clicked)
        settings_layout.addWidget(self.backup_button)
        settings_layout.addWidget(self.reset_button)
        settings_layout.addStretch()
        self.tabs.addTab(settings_widget, "Settings")

        # Help Tab
        help_widget = QWidget()
        help_layout = QVBoxLayout(help_widget)
        help_layout.setSpacing(10)
        help_title = QLabel("RFTX TUNING – User Guide")
        help_title.setFont(QFont("Segoe UI", 16))
        help_title.setAlignment(Qt.AlignCenter)
        help_title.setStyleSheet(T.section_title_style())
        help_layout.addWidget(help_title)

        help_text = QTextEdit()
        help_text.setReadOnly(True)
        help_text.setStyleSheet(T.panel_style())
        help_text.setHtml(f"""
            <h2 style='color: {T.ACCENT};'>How to Use RFTX TUNING</h2>
            <p>RFTX TUNING is a free tool for flashing BMW ECUs. Follow these steps to use the software safely and effectively.</p>
            <h3 style='color: {T.ACCENT_BRIGHT};'>Requirements</h3>
            <ul>
                <li><b>Hardware</b>: K+DCAN cable, ENET cable, or ENET CAN tunnel adapter; BMW vehicle with supported ECU (e.g., MSD80, MEVD17.2), stable 12V+ power supply.</li>
                <li><b>Files</b>: Valid .bin tune files in a <code>tunes/</code> directory. Optional: <code>tune_info.json</code> for tune matching.</li>
            </ul>
            <h3 style='color: {T.ACCENT_BRIGHT};'>Step-by-Step Guide</h3>
            <ol>
                <li><b>Connect to ECU</b>:
                    <ul>
                        <li>Go to the <b>Home</b> tab.</li>
                        <li>Select your interface: <b>K+DCAN</b> (COM port), <b>ENET (HSFZ)</b> for older F-series, <b>ENET (DoIP)</b> for newer F/G-series, or <b>ENET CAN Tunnel</b>.</li>
                        <li>For ENET/DoIP, click <b>Discover</b> to auto-detect the vehicle, IP, and protocol. For HSFZ, also select the target ECU (e.g., DME).</li>
                        <li>Click <b>Connect</b>. Ensure the vehicle’s battery is stable.</li>
                        <li>ECU information (VIN, ECU ID, etc.) will appear.</li>
                    </ul>
                </li>
                <li><b>Flash ECU</b>:
                    <ul>
                        <li>Go to the <b>Flash</b> tab.</li>
                        <li>Matching tunes will be listed based on ECU info.</li>
                        <li>Click <b>Select .bin File</b>, choose a .bin file, then click <b>Flash ECU</b>.</li>
                        <li><b>MG1/MD1</b>: OBD flash is <b>COMING SOON</b> — use <b>iROM Patcher</b> tab instead.</li>
                        <li>Ensure the battery is stable. Monitor the progress bar. Do not disconnect the cable or power during flashing.</li>
                    </ul>
                </li>
                <li><b>iROM Patcher</b> (bench workflow):
                    <ul>
                        <li>Go to the <b>iROM Patcher</b> tab (no vehicle connection required).</li>
                        <li>Click <b>Select iROM .bin</b>, then <b>Patch &amp; Save</b> to create an unlock/OBD-patched copy.</li>
                        <li>Flash the patched BIN using your bench/boot-mode tool.</li>
                    </ul>
                </li>
                <li><b>Backup ECU</b>:
                    <ul>
                        <li>Go to the <b>Settings</b> tab.</li>
                        <li>Click <b>Backup ECU</b>, choose a save location, and confirm.</li>
                        <li>Save the .bin file as a backup of the current ECU firmware.</li>
                    </ul>
                </li>
                <li><b>Read/Clear DTCs</b>:
                    <ul>
                        <li>Go to the <b>DTC</b> tab.</li>
                        <li>Click <b>Read DTCs</b> to view Diagnostic Trouble Codes.</li>
                        <li>Click <b>Clear DTCs</b> to remove them.</li>
                    </ul>
                </li>
                <li><b>Reset ECU</b>:
                    <ul>
                        <li>Go to the <b>Settings</b> tab.</li>
                        <li>Click <b>Reset ECU</b> to reset the ECU to its default state.</li>
                    </ul>
                </li>
                <li><b>View Logs</b>:
                    <ul>
                        <li>Go to the <b>Logs</b> tab to view operation details.</li>
                        <li>Logs are also saved to <code>RFTX.log</code>.</li>
                    </ul>
                </li>
            </ol>
            <h3 style='color: {T.ACCENT_BRIGHT};'>MG1 / MD1 (B48, B58, etc.)</h3>
            <p><b>OBD programming over ENET: COMING SOON.</b> These ECUs use authentication-protected
            flash and cannot be fully programmed over OBD with RFTX yet.</p>
            <p><b>Available now — iROM Patcher tab:</b></p>
            <ol>
                <li>Read the ECU on a <b>bench in boot mode (BSL)</b> to obtain the full BIN.</li>
                <li>Open the <b>iROM Patcher</b> tab, select the BIN, and click <b>Patch &amp; Save</b>.</li>
                <li>Write the patched BIN back using your bench/boot-mode tool.</li>
            </ol>
            <p>iROM patch logic is based on <b>BMW IROM PATCHER by Jtootie</b> (unlock + OBD bypass in the image).</p>
            <h3 style='color: {T.ACCENT_BRIGHT};'>Safety Warnings</h3>
            <ul>
                <li><b>USE AT YOUR OWN RISK</b>: ECU flashing and iROM patching can brick your ECU, void warranties, and may violate local laws. You assume all responsibility.</li>
                <li><b>Stable Power</b>: Ensure a stable 12V+ power supply (e.g., car battery or charger) during flashing to avoid ECU damage.</li>
                <li><b>Valid Tunes</b>: Use .bin files compatible with your ECU type (e.g., MSD80, MEVD17.2).</li>
                <li><b>Backups</b>: Always keep an original BIN before patching or flashing.</li>
            </ul>
            <h3 style='color: {T.ACCENT_BRIGHT};'>Credits</h3>
            <ul>
                <li><b>RFTX-TUNING</b> — RFTX Software source code and original programming</li>
                <li><b>Chavezsd92</b> — ENET Mod</li>
                <li><b>Jtootie</b> — BMW IROM PATCHER (iROM unlock/OBD patch logic)</li>
            </ul>
            <h3 style='color: {T.ACCENT_BRIGHT};'>Contact Support</h3>
            <p>For help, contact us at: rftxtuning@gmail.com</p>
        """)
        help_layout.addWidget(help_text)
        self.tabs.addTab(help_widget, "Help")

        # About Us Tab
        about_widget = QWidget()
        about_layout = QVBoxLayout(about_widget)
        about_layout.setSpacing(10)
        about_title = QLabel("About RFTX TUNING")
        about_title.setFont(QFont("Segoe UI", 16))
        about_title.setAlignment(Qt.AlignCenter)
        about_title.setStyleSheet(T.section_title_style())
        about_layout.addWidget(about_title)

        about_text = QTextEdit()
        about_text.setReadOnly(True)
        about_text.setStyleSheet(T.panel_style())
        about_text.setHtml(f"""
            <h2 style='color: {T.ACCENT};'>About RFTX TUNING</h2>
            <p>RFTX TUNING is dedicated to making BMW ECU tuning accessible and affordable.</p>
            <p><b>Our Goal</b>: Free and low-cost tuning tools for the BMW community.</p>
            <p><b>MG1 / MD1 OBD Flash</b>: <span style='color:{T.WARNING_TEXT};'>COMING SOON</span> — use the
            <b>iROM Patcher</b> tab for bench unlock workflow in the meantime.</p>
            <h3 style='color: {T.ACCENT_BRIGHT};'>Credits</h3>
            <ul>
                <li><b>RFTX-TUNING</b> — RFTX Software source code and original programming</li>
                <li><b>Chavezsd92</b> — ENET Mod</li>
                <li><b>Jtootie</b> — BMW IROM PATCHER (iROM unlock/OBD patch logic)</li>
            </ul>
            <h3 style='color: {T.ERROR};'>Disclaimer</h3>
            <p><b>USE AT YOUR OWN RISK.</b> ECU flashing, diagnostic access, and iROM patching can
            permanently damage your vehicle's ECU or cause dashboard faults. RFTX-TUNING and its
            contributors are not liable for any damage, data loss, or legal consequences. Always
            maintain stable power, keep backups, and verify file compatibility before proceeding.</p>
            <p>Contact: rftxtuning@gmail.com</p>
        """)
        about_layout.addWidget(about_text)
        self.tabs.addTab(about_widget, "About Us")

        # Footer
        footer = QLabel(
            "RFTX-TUNING | ENET Mod: Chavezsd92 | iROM: Jtootie | USE AT YOUR OWN RISK | v1.1.1"
        )
        footer.setFont(QFont("Segoe UI", 9))
        footer.setAlignment(Qt.AlignCenter)
        footer.setStyleSheet(T.footer_style())
        main_layout.addWidget(footer)

    def setup_logging(self):
        """Redirect logging to the GUI log tab."""
        class LogHandler(logging.Handler):
            def __init__(self, text_widget):
                super().__init__()
                self.text_widget = text_widget

            def emit(self, record):
                msg = self.format(record)
                self.text_widget.append(msg)
                self.text_widget.ensureCursorVisible()

        log_handler = LogHandler(self.log_text)
        log_handler.setFormatter(logging.Formatter('%(asctime)s - %(levelname)s - %(message)s'))
        logger.addHandler(log_handler)

    def show_splash(self):
        """Show loading splash screen."""
        T = MSportTheme
        splash = QSplashScreen(QPixmap(400, 200))
        splash.setStyleSheet(T.splash_style())
        label = QLabel(f"///\nRFTX TUNING\nM SPORT", splash)
        label.setFont(QFont("Segoe UI", 18, QFont.Bold))
        label.setAlignment(Qt.AlignCenter)
        label.setStyleSheet(
            f"color: {T.ACCENT_BRIGHT}; background: transparent; "
            f"border: none; letter-spacing: 2px;"
        )
        label.resize(400, 200)
        splash.show()
        QApplication.processEvents()
        time.sleep(2)  # Simulate initialization
        splash.close()

    def on_interface_changed(self):
        """Toggle connection settings based on selected interface."""
        interface = self.interface_combo.currentData()
        is_kdcan = interface == BMWFlasher.INTERFACE_KDCAN
        is_enet = interface in (
            BMWFlasher.INTERFACE_ENET,
            BMWFlasher.INTERFACE_DOIP,
            BMWFlasher.INTERFACE_ENET_CAN,
        )
        self.kdcan_row.setVisible(is_kdcan)
        self.enet_row.setVisible(is_enet)
        # ECU target only applies to HSFZ routing
        self.enet_target_combo.setVisible(interface == BMWFlasher.INTERFACE_ENET)
        self.enet_target_label.setVisible(interface == BMWFlasher.INTERFACE_ENET)

    def on_discover_enet_clicked(self):
        """Scan the network for BMW ENET (HSFZ) and DoIP vehicles."""
        self.discover_enet_button.setEnabled(False)
        self.status_label.setText("Scanning for vehicles (HSFZ + DoIP)...")
        QApplication.processEvents()
        try:
            vehicles = self.flasher.discover_vehicles()
        except Exception as e:
            vehicles = []
            logger.error(f"Discovery error: {e}")
        self.discover_enet_button.setEnabled(True)
        self.status_label.setText("")

        if not vehicles:
            QMessageBox.warning(
                self,
                "Vehicle Discovery",
                "No vehicles found.\n\n"
                "Checklist:\n"
                "- ENET cable connected to OBD port and laptop\n"
                "- Ignition ON (terminal 15)\n"
                "- Laptop NIC set to automatic (link-local 169.254.x.x) IP\n"
                "- Firewall not blocking UDP 6811 / 13400",
            )
            return

        # Prefer the first discovered vehicle; auto-select matching interface
        vehicle = vehicles[0]
        self.enet_host_input.setText(vehicle["ip"])

        target_interface = (
            BMWFlasher.INTERFACE_DOIP
            if vehicle["protocol"] == "doip"
            else BMWFlasher.INTERFACE_ENET
        )
        idx = self.interface_combo.findData(target_interface)
        if idx >= 0:
            self.interface_combo.setCurrentIndex(idx)

        summary = "\n".join(
            f"  {v['ip']}  [{v['protocol'].upper()}]"
            + (f"  VIN: {v['vin']}" if v.get("vin") else "")
            for v in vehicles
        )
        QMessageBox.information(
            self,
            "Vehicle Discovery",
            f"Found {len(vehicles)} vehicle(s):\n{summary}\n\n"
            f"Selected {vehicle['ip']} via {vehicle['protocol'].upper()}.",
        )

    def on_connect_clicked(self):
        if self.thread and self.thread.isRunning():
            QMessageBox.warning(self, "Error", "Another operation is in progress")
            return

        interface = self.interface_combo.currentData()
        connect_kwargs = {"interface": interface}

        if interface == BMWFlasher.INTERFACE_KDCAN:
            port = self.port_combo.currentText()
            if not port:
                QMessageBox.warning(self, "Error", "Please select a COM port")
                return
            connect_kwargs["port"] = port
        else:
            enet_host = self.enet_host_input.text().strip()
            # DoIP can auto-discover, so a blank IP is allowed there
            if not enet_host and interface != BMWFlasher.INTERFACE_DOIP:
                QMessageBox.warning(self, "Error", "Please enter the ENET gateway IP address")
                return
            if enet_host:
                connect_kwargs["enet_host"] = enet_host
            if interface == BMWFlasher.INTERFACE_ENET:
                connect_kwargs["enet_target"] = self.enet_target_combo.currentData()
            elif interface == BMWFlasher.INTERFACE_ENET_CAN:
                connect_kwargs["port"] = enet_host

        self.flasher.interface = interface
        self.thread = FlasherThread(self.flasher, "connect", **connect_kwargs)
        self.thread.finished.connect(self.on_connect_finished)
        self.thread.status.connect(self.status_label.setText)
        self.connect_button.setEnabled(False)
        self.thread.start()

    def on_connect_finished(self, success, message, data):
        self.connect_button.setEnabled(True)
        self.status_label.setText("")
        self.thread = None
        if success:
            QMessageBox.information(self, "Success", message)
            self.thread = FlasherThread(self.flasher, "read_info")
            self.thread.finished.connect(self.on_info_read)
            self.thread.status.connect(self.status_label.setText)
            self.thread.start()
        else:
            QMessageBox.critical(self, "Error", message)

    def on_info_read(self, success, message, data):
        self.status_label.setText("")
        self.thread = None
        if success:
            self.ecu_info = data
            self.ecu_info_labels["VIN"].setText(self.ecu_info.get('vin') or 'Unknown')
            self.ecu_info_labels["ECU ID"].setText(self.ecu_info.get('ecu_id') or 'Unknown')
            self.ecu_info_labels["Software Version"].setText(self.ecu_info.get('sw_version') or 'Unknown')
            self.ecu_info_labels["Hardware Version"].setText(self.ecu_info.get('hw_version') or 'Unknown')
            ecu_type_display = self.ecu_info.get('ecu_type') or 'Unknown'
            wave = self.ecu_info.get('security_wave')
            if wave:
                ecu_type_display = f"{ecu_type_display} ({wave})"
            system_name = self.ecu_info.get('system_name')
            if system_name and system_name.upper() not in ecu_type_display.upper():
                ecu_type_display = f"{ecu_type_display} — {system_name}"
            swfk = self.ecu_info.get('swfk_version')
            if swfk:
                ecu_type_display = f"{ecu_type_display}\nSWFK: {swfk}"
            self.ecu_info_labels["ECU Type"].setText(ecu_type_display)
            self.ecu_info_labels["Bootloader Mode"].setText(str(self.ecu_info.get('in_bootloader', False)))
            ecu_type = (self.ecu_info.get('ecu_type') or '').upper()
            self.mg1_notice_label.setVisible(ecu_type in ('MG1', 'MD1'))
            self._update_cal_patcher_ui()
            try:
                tunes = self.tune_matcher.find_matching_tunes(
                    self.ecu_info.get('vin') or '',
                    self.ecu_info.get('ecu_id') or '',
                    self.ecu_info.get('sw_version') or '',
                    ecu_type=self.ecu_info.get('ecu_type'),
                    swfk_version=self.ecu_info.get('swfk_version'),
                )
            except Exception as e:
                logger.error(f"Tune matching failed: {e}")
                tunes = []
            self.tune_list.clear()
            if not tunes:
                self.tune_list.setPlainText("No matching tunes found")
            else:
                self.tune_list.setPlainText("\n".join(
                    f"{tune['tune_type']} ({tune['match_confidence']}%): {tune['full_path']}"
                    for tune in tunes
                ))
        else:
            QMessageBox.critical(self, "Error", message)

    def _ecu_type_is_authenticated(self) -> bool:
        """True for MG1/MD1 and similar auth-protected ECUs."""
        ecu_type = (self.ecu_info.get('ecu_type') or self.flasher.ecu_type or '').upper()
        return ecu_type in ('MG1', 'MD1')

    def _is_mevd_wave1(self) -> bool:
        ecu_type = (self.ecu_info.get('ecu_type') or self.flasher.ecu_type or '').upper()
        if not ecu_type.startswith('MEVD17'):
            return False
        wave = self.ecu_info.get('security_wave') or self.flasher.security_wave
        if not wave and self.flasher.svk_info:
            wave = classify_mevd_security(self.flasher.svk_info)
        return wave == 'Wave1'

    def _update_cal_patcher_ui(self) -> None:
        lines = []
        svk = self.flasher.svk_info or {}
        if svk:
            for key in ("swfl_version", "swfk_version", "bootloader", "hwel"):
                if svk.get(key):
                    lines.append(f"{key}: {svk[key]}")
        wave = self.ecu_info.get('security_wave') or self.flasher.security_wave
        if wave:
            lines.append(f"Security: {wave}")
        ecu_type = (self.ecu_info.get('ecu_type') or self.flasher.ecu_type or 'Unknown')
        lines.append(f"ECU type: {ecu_type}")
        if self._is_mevd_wave1():
            lines.append("Wave1 OBD cal patch/flash: ENABLED")
            self.cal_flash_patch_button.setEnabled(self.flasher.connected)
            self.cal_flash_only_button.setEnabled(
                self.flasher.connected and bool(self.cal_flash_file_path)
            )
        else:
            if ecu_type.upper().startswith('MEVD17'):
                lines.append(f"{wave or 'Unknown'} security — OBD cal flash disabled (bench unlock required)")
            else:
                lines.append("Connect a Wave1 MEVD17.2 DME for online cal flash")
            self.cal_flash_patch_button.setEnabled(False)
            self.cal_flash_only_button.setEnabled(False)
        if lines and not self.cal_input_path:
            self.cal_info_text.setPlainText("\n".join(lines))

    def _build_svk_info_for_cal(self) -> dict:
        svk = dict(self.flasher.svk_info or {})
        if self.ecu_info.get('swfk_version'):
            svk['swfk_version'] = self.ecu_info['swfk_version']
        if self.ecu_info.get('swfl_version'):
            svk['swfl_version'] = self.ecu_info['swfl_version']
        if self.ecu_info.get('bootloader'):
            svk['bootloader'] = self.ecu_info['bootloader']
        return svk

    def on_cal_select_clicked(self):
        file_name, _ = QFileDialog.getOpenFileName(
            self, "Select Cal BIN", "", "Binary Files (*.bin);;All Files (*)"
        )
        if not file_name:
            return
        if not os.path.exists(file_name) or os.path.getsize(file_name) == 0:
            QMessageBox.critical(self, "Error", "Invalid or empty .bin file")
            return
        with open(file_name, "rb") as f:
            data = f.read()
        self.cal_input_path = file_name
        self.cal_flash_file_path = file_name
        size_kb = len(data) / 1024
        self.cal_file_label.setText(
            f"Selected: {os.path.basename(file_name)} ({size_kb:.1f} KB)"
        )
        svk_info = self._build_svk_info_for_cal()
        profile = detect_mevd_cal(data, svk_info)
        lines = [f"File: {file_name}", f"Size: {len(data):,} bytes"]
        if profile:
            lines.append(f"Profile: {profile.ecu.name}")
            lines.append(f"SWFK: {profile.ecu.swfk_id}-{profile.ecu.swfk_version}")
            patched, logs = patch_cal(
                data, profile, is_full_flash=len(data) > MEVD17_CAL_SIZE
            )
            lines.append("")
            lines.append("Patch preview:")
            lines.extend(f"  {line}" for line in logs)
            if patched != data:
                lines.append("")
                lines.append("Ready to patch — click 'Patch & Save' or use online flash buttons.")
            self.cal_patch_save_button.setEnabled(True)
        else:
            lines.append("")
            lines.append("No matching MEVD17 cal profile (check SWFK/SVK or file size).")
            self.cal_patch_save_button.setEnabled(False)
        self.cal_info_text.setPlainText("\n".join(lines))
        if self._is_mevd_wave1() and self.flasher.connected:
            self.cal_flash_only_button.setEnabled(True)

    def on_cal_patch_save_clicked(self):
        if not self.cal_input_path:
            QMessageBox.warning(self, "Error", "Select a cal .bin file first")
            return
        default_name = os.path.splitext(os.path.basename(self.cal_input_path))[0] + "_CAL_PATCHED.bin"
        save_path, _ = QFileDialog.getSaveFileName(
            self, "Save Patched Cal", default_name, "Binary Files (*.bin)"
        )
        if not save_path:
            return
        reply = QMessageBox.warning(
            self,
            "Confirm Cal Patch",
            "USE AT YOUR OWN RISK.\n\n"
            "This writes a cal unlock patch copy.\n"
            "Flashing the wrong file can permanently damage your ECU.\n\n"
            "Continue?",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if reply != QMessageBox.Yes:
            return
        try:
            changed, logs = patch_cal_file(
                self.cal_input_path, save_path, self._build_svk_info_for_cal()
            )
            self.cal_info_text.setPlainText("\n".join([f"Saved: {save_path}", ""] + logs))
            if changed:
                QMessageBox.information(self, "Cal Patch Complete", f"Patched file saved to:\n{save_path}")
            else:
                QMessageBox.warning(
                    self,
                    "No Changes",
                    "File saved but no patch bytes were applied.\n"
                    "Add cal_refs/stock.bin + patched.bin to derive rules.",
                )
        except Exception as e:
            QMessageBox.critical(self, "Patch Failed", str(e))

    def on_cal_flash_patch_clicked(self):
        if self.thread and self.thread.isRunning():
            QMessageBox.warning(self, "Error", "Another operation is in progress")
            return
        if not self.flasher.connected:
            QMessageBox.warning(self, "Error", "Please connect to the ECU first")
            return
        if not self._require_flashable_target():
            return
        if not self._is_mevd_wave1():
            QMessageBox.critical(
                self,
                "Wave1 Required",
                "Online cal patch flash requires Wave1 MEVD17.2 security.\n"
                "Wave2/3 ECUs need bench unlock first.",
            )
            return
        reply = QMessageBox.warning(
            self,
            "Confirm Cal Patch Flash",
            "This will read the cal sector, apply the unlock patch, and partial-flash it.\n\n"
            "• Ignition ON, engine OFF\n"
            "• Park, stationary\n"
            "• Battery on stable 12V+ charger\n\n"
            "Proceed?",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if reply != QMessageBox.Yes:
            return
        stock_path = self.cal_input_path if self.cal_input_path else None
        self.thread = FlasherThread(
            self.flasher, "flash_cal_patch", stock_cal_path=stock_path
        )
        self.thread.progress.connect(self.progress_bar.setValue)
        self.thread.finished.connect(self.on_cal_operation_finished)
        self.thread.status.connect(self.status_label.setText)
        self.cal_flash_patch_button.setEnabled(False)
        self.cal_flash_only_button.setEnabled(False)
        self.thread.start()

    def on_cal_flash_only_clicked(self):
        if self.thread and self.thread.isRunning():
            QMessageBox.warning(self, "Error", "Another operation is in progress")
            return
        if not self.flasher.connected:
            QMessageBox.warning(self, "Error", "Please connect to the ECU first")
            return
        if not self._require_flashable_target():
            return
        if not self._is_mevd_wave1():
            QMessageBox.critical(self, "Wave1 Required", "Cal-only flash requires Wave1 security.")
            return
        if not self.cal_flash_file_path:
            file_name, _ = QFileDialog.getOpenFileName(
                self, "Select Cal Tune File", "", "Binary Files (*.bin)"
            )
            if not file_name:
                return
            self.cal_flash_file_path = file_name
        reply = QMessageBox.warning(
            self,
            "Confirm Cal Flash",
            "Partial flash of calibration sector only.\n\nProceed?",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if reply != QMessageBox.Yes:
            return
        self.thread = FlasherThread(
            self.flasher,
            "flash_cal",
            flash_file=self.cal_flash_file_path,
        )
        self.thread.progress.connect(self.progress_bar.setValue)
        self.thread.finished.connect(self.on_cal_operation_finished)
        self.thread.status.connect(self.status_label.setText)
        self.cal_flash_patch_button.setEnabled(False)
        self.cal_flash_only_button.setEnabled(False)
        self.thread.start()

    def on_cal_operation_finished(self, success, message, data):
        self.status_label.setText("")
        self.thread = None
        self._update_cal_patcher_ui()
        if success:
            QMessageBox.information(self, "Success", message)
        else:
            QMessageBox.critical(self, "Error", message)

    def on_irom_select_clicked(self):
        file_name, _ = QFileDialog.getOpenFileName(
            self, "Select iROM BIN", "", "Binary Files (*.bin);;All Files (*)"
        )
        if not file_name:
            return
        if not os.path.exists(file_name) or os.path.getsize(file_name) == 0:
            QMessageBox.critical(self, "Error", "Invalid or empty .bin file")
            return
        with open(file_name, "rb") as f:
            data = f.read()
        self.irom_input_path = file_name
        self.irom_file_label.setText(f"Selected: {os.path.basename(file_name)} ({len(data) / 1024 / 1024:.2f} MB)")
        lines = [f"File: {file_name}", f"Size: {len(data):,} bytes"]
        generation = detect_irom(data)
        if generation:
            meta = describe_irom(data)
            lines.append(f"Generation: {generation}")
            for key in ("firmware_version", "engine", "chassis", "prg"):
                if meta.get(key):
                    lines.append(f"{key.replace('_', ' ').title()}: {meta[key]}")
            patched, logs = patch_irom(data)
            lines.append("")
            lines.append("Patch preview:")
            lines.extend(f"  {line}" for line in logs)
            if patched != data:
                lines.append("")
                lines.append("Ready to patch — click 'Patch & Save' to write the unlocked BIN.")
            else:
                lines.append("")
                lines.append("No changes needed (already patched or patch not applicable).")
            self.irom_patch_button.setEnabled(True)
        else:
            lines.append("")
            lines.append("No supported iROM signature found (Gen1/Gen2).")
            lines.append("This tool patches Bosch iROM images for bench unlock workflow.")
            self.irom_patch_button.setEnabled(False)
        self.irom_info_text.setPlainText("\n".join(lines))

    def on_irom_patch_clicked(self):
        if not self.irom_input_path:
            QMessageBox.warning(self, "Error", "Select an iROM .bin file first")
            return
        default_name = os.path.splitext(os.path.basename(self.irom_input_path))[0] + "_PATCHED.bin"
        save_path, _ = QFileDialog.getSaveFileName(
            self, "Save Patched iROM", default_name, "Binary Files (*.bin)"
        )
        if not save_path:
            return
        reply = QMessageBox.warning(
            self,
            "Confirm iROM Patch",
            "USE AT YOUR OWN RISK.\n\n"
            "This will write an unlock/OBD-patched copy of your BIN.\n"
            "Flashing the wrong file can permanently damage your ECU.\n\n"
            "Only use patched files with the correct bench/boot-mode workflow.\n\n"
            "Continue?",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if reply != QMessageBox.Yes:
            return
        try:
            changed, logs = patch_irom_file(self.irom_input_path, save_path)
            result_lines = [f"Saved: {save_path}", ""] + logs
            if changed:
                result_lines.append("")
                result_lines.append("Patch applied successfully.")
            else:
                result_lines.append("")
                result_lines.append("File saved (no byte changes were required).")
            self.irom_info_text.setPlainText("\n".join(result_lines))
            QMessageBox.information(self, "iROM Patch Complete", f"Patched file saved to:\n{save_path}")
        except Exception as e:
            QMessageBox.critical(self, "Patch Failed", str(e))

    def on_select_file_clicked(self):
        if not self.flasher.connected:
            QMessageBox.warning(self, "Error", "Please connect to the ECU first")
            return
        file_name, _ = QFileDialog.getOpenFileName(self, "Select Tune File", "", "Binary Files (*.bin)")
        if file_name:
            if not os.path.exists(file_name) or os.path.getsize(file_name) == 0:
                QMessageBox.critical(self, "Error", "Invalid or empty .bin file")
                return
            with open(file_name, "rb") as f:
                bin_preview = f.read()
            generation = detect_irom(bin_preview)
            label = os.path.basename(file_name)
            if generation:
                meta = describe_irom(bin_preview)
                details = [f"Detected: {generation}"]
                for key in ("firmware_version", "engine", "chassis"):
                    if meta.get(key):
                        details.append(f"{key.replace('_', ' ').title()}: {meta[key]}")
                patched, logs = patch_irom(bin_preview)
                if patched != bin_preview:
                    details.append("Unlock/OBD patch will be applied at flash time")
                elif any("already applied" in line for line in logs):
                    details.append("Unlock/OBD patch already present in file")
                label += f" [{generation}]"
                QMessageBox.information(
                    self,
                    "iROM Tune Detected",
                    "\n".join(details)
                    + "\n\nThis patches the flash image (unlock + OBD bypass) based on "
                    "BMW IROM PATCHER by Jtootie.\n"
                    "USE AT YOUR OWN RISK — bench/boot workflow recommended for MG1.",
                )
            self.selected_file_label.setText(f"Selected: {label}")
            self.selected_file = file_name
            self.flash_button.setEnabled(not self._ecu_type_is_authenticated())
            if self._ecu_type_is_authenticated():
                self.flash_button.setToolTip("MG1/MD1 OBD flash — COMING SOON. Use iROM Patcher tab.")
        else:
            self.selected_file_label.setText("No file selected")
            self.flash_button.setEnabled(False)
            self.selected_file = None

    def _require_flashable_target(self) -> bool:
        if self.flasher.interface != BMWFlasher.INTERFACE_ENET:
            return True
        if self.flasher.enet_target in FLASHABLE_HSFZ_TARGETS:
            return True
        QMessageBox.critical(
            self,
            "Wrong ECU Target",
            "Flash and backup require the DME (Engine) target at 0x12.\n\n"
            f"You are connected to 0x{self.flasher.enet_target:02X}. "
            "Disconnect, select DME (Engine), and reconnect before flashing.",
        )
        return False

    def on_flash_clicked(self):
        if self.thread and self.thread.isRunning():
            QMessageBox.warning(self, "Error", "Another operation is in progress")
            return
        if not self.flasher.connected:
            QMessageBox.warning(self, "Error", "Please connect to the ECU first")
            return
        if not hasattr(self, 'selected_file') or not self.selected_file:
            QMessageBox.critical(self, "Error", "Please select a .bin file first")
            return
        if not self._require_flashable_target():
            return
        if self._ecu_type_is_authenticated():
            QMessageBox.information(
                self,
                "MG1 / MD1 — Coming Soon",
                "OBD flash programming for MG1/MD1 over ENET is COMING SOON in RFTX.\n\n"
                "For now, use the iROM Patcher tab:\n"
                "  1. Bench/boot read → full BIN\n"
                "  2. Patch & Save in iROM Patcher (credit: Jtootie)\n"
                "  3. Write back via bench tool\n\n"
                "USE AT YOUR OWN RISK.",
            )
            return
        reply = QMessageBox.warning(
            self, "Programming Preconditions",
            "Before flashing, confirm:\n\n"
            "• Ignition ON (do not start the engine)\n"
            "• Engine OFF / not idling\n"
            "• Vehicle in Park, stationary (0 km/h)\n"
            "• Battery on a stable 12V+ charger\n\n"
            "Power loss or wrong conditions during flash can damage the ECU.\n"
            "Do you want to proceed?",
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No
        )
        if reply == QMessageBox.Yes:
            self.thread = FlasherThread(self.flasher, "flash", flash_file=self.selected_file)
            self.thread.progress.connect(self.progress_bar.setValue)
            self.thread.finished.connect(self.on_operation_finished)
            self.thread.status.connect(self.status_label.setText)
            self.select_file_button.setEnabled(False)
            self.flash_button.setEnabled(False)
            self.thread.start()

    def on_backup_clicked(self):
        if self.thread and self.thread.isRunning():
            QMessageBox.warning(self, "Error", "Another operation is in progress")
            return
        if not self.flasher.connected:
            QMessageBox.warning(self, "Error", "Please connect to the ECU first")
            return
        if not self._require_flashable_target():
            return
        if self._ecu_type_is_authenticated():
            QMessageBox.information(
                self,
                "MG1 / MD1 — Coming Soon",
                "OBD backup for MG1/MD1 over ENET is COMING SOON in RFTX.\n\n"
                "Use a bench/boot-mode read to obtain the full BIN, then patch it "
                "in the iROM Patcher tab.\n\n"
                "USE AT YOUR OWN RISK.",
            )
            return
        file_name, _ = QFileDialog.getSaveFileName(self, "Save Backup File", "", "Binary Files (*.bin)")
        if file_name:
            self.thread = FlasherThread(self.flasher, "backup", backup_path=file_name)
            self.thread.progress.connect(self.progress_bar.setValue)
            self.thread.finished.connect(self.on_operation_finished)
            self.thread.status.connect(self.status_label.setText)
            self.backup_button.setEnabled(False)
            self.thread.start()

    def on_read_dtc_clicked(self):
        if self.thread and self.thread.isRunning():
            QMessageBox.warning(self, "Error", "Another operation is in progress")
            return
        if not self.flasher.connected:
            QMessageBox.warning(self, "Error", "Please connect to the ECU first")
            return
        self.thread = FlasherThread(self.flasher, "read_dtcs")
        self.thread.finished.connect(self.on_dtc_read)
        self.thread.status.connect(self.status_label.setText)
        self.read_dtc_button.setEnabled(False)
        self.thread.start()

    def on_dtc_read(self, success, message, data):
        self.read_dtc_button.setEnabled(True)
        self.status_label.setText("")
        self.thread = None
        if success:
            dtcs = data.get("dtcs", [])
            self.dtc_list.clear()
            if not dtcs:
                self.dtc_list.append("No DTCs found")
            else:
                for dtc in dtcs:
                    self.dtc_list.append(f"{dtc['text']} - Status: {bin(dtc['status'])[2:].zfill(8)}")
        else:
            QMessageBox.critical(self, "Error", message)

    def on_clear_dtc_clicked(self):
        if self.thread and self.thread.isRunning():
            QMessageBox.warning(self, "Error", "Another operation is in progress")
            return
        if not self.flasher.connected:
            QMessageBox.warning(self, "Error", "Please connect to the ECU first")
            return
        self.thread = FlasherThread(self.flasher, "clear_dtcs")
        self.thread.finished.connect(self.on_operation_finished)
        self.thread.status.connect(self.status_label.setText)
        self.clear_dtc_button.setEnabled(False)
        self.thread.start()

    def on_reset_clicked(self):
        if self.thread and self.thread.isRunning():
            QMessageBox.warning(self, "Error", "Another operation is in progress")
            return
        if not self.flasher.connected:
            QMessageBox.warning(self, "Error", "Please connect to the ECU first")
            return
        self.thread = FlasherThread(self.flasher, "reset")
        self.thread.finished.connect(self.on_operation_finished)
        self.thread.status.connect(self.status_label.setText)
        self.reset_button.setEnabled(False)
        self.thread.start()

    def on_operation_finished(self, success, message, data):
        self.select_file_button.setEnabled(True)
        self.flash_button.setEnabled(
            hasattr(self, 'selected_file') and self.selected_file is not None
            and not self._ecu_type_is_authenticated()
        )
        self.backup_button.setEnabled(True)
        self.read_dtc_button.setEnabled(True)
        self.clear_dtc_button.setEnabled(True)
        self.reset_button.setEnabled(True)
        self.progress_bar.setValue(0)
        self.status_label.setText("")
        self.thread = None
        if success:
            QMessageBox.information(self, "Success", message)
        else:
            detail = message
            if "programming session" in message.lower() or "precondition" in message.lower():
                detail += (
                    "\n\nIf the dashboard showed chassis/drivetrain warnings, "
                    "turn ignition fully OFF, wait 30 seconds, then restart — "
                    "they should clear once normal communication is restored."
                )
            QMessageBox.critical(self, "Error", detail)

    def closeEvent(self, event):
        self.flasher.disconnect()
        self.tune_matcher.cleanup()
        event.accept()

if __name__ == "__main__":
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    MSportTheme.apply_palette(app)
    window = RFTXMainWindow()
    window.show_splash()
    window.show()
    sys.exit(app.exec_())