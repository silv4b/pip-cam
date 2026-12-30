import ctypes

from utils.functions import IS_WINDOWS

# ==========================================
# Tokens Semânticos do Design System (Studio Dark)
# ==========================================
COLORS = {
    "bg_canvas": "#0F1117",
    "bg_sidebar": "#13161F",
    "bg_card": "#161A24",
    "bg_card_alt": "#161A24",
    "bg_input": "#222736",
    "bg_input_hover": "#2A3042",
    "border_subtle": "rgba(255, 255, 255, 0.08)",
    "border_strong": "rgba(255, 255, 255, 0.15)",
    "text_primary": "#F1F5F9",
    "text_secondary": "#94A3B8",
    "text_muted": "#64748B",
    "accent": "#5B7CFA",
    "accent_hover": "#708EFF",
    "accent_pressed": "#4766E6",
    "accent_soft": "rgba(91, 124, 250, 0.16)",
    "success": "#2ECC71",
    "success_soft": "rgba(46, 204, 113, 0.18)",
    "danger": "#EF4444",
    "danger_hover": "#F87171",
    "danger_soft": "rgba(239, 68, 68, 0.16)",
    "warning": "#F59E0B",
}

PRESET_BORDER_COLORS = [
    ("#5B7CFA", "Índigo"),
    ("#2ECC71", "Esmeralda"),
    ("#F43F5E", "Rosa"),
    ("#F59E0B", "Âmbar"),
    ("#A855F7", "Violeta"),
    ("#06B6D4", "Ciano"),
    ("#F8FAFC", "Branco"),
]


def apply_windows_dark_titlebar(widget) -> None:
    """
    Ativa a barra de título escura nativa no Windows 10/11 (DWMWA_USE_IMMERSIVE_DARK_MODE),
    pinta a caption bar com a mesma cor do canvas (#0F1117) no Windows 11 e solicita ao
    DWM a atualização imediata do frame não-cliente (bordas padrão do Windows).
    """
    if not IS_WINDOWS:
        return
    try:
        hwnd = ctypes.c_void_p(int(widget.winId()))
        dwmapi = ctypes.windll.dwmapi
        dark = ctypes.c_int(1)
        # Windows 10 20H1+ e Windows 11
        dwmapi.DwmSetWindowAttribute(hwnd, 20, ctypes.byref(dark), ctypes.sizeof(dark))
        # Windows 11: cor exata da caption bar em COLORREF (0x00BBGGRR) -> #0F1117
        caption_color = ctypes.c_int(0x0017110F)
        dwmapi.DwmSetWindowAttribute(
            hwnd, 35, ctypes.byref(caption_color), ctypes.sizeof(caption_color)
        )
        # Se a janela já estiver visível, força recálculo imediato do frame/bordas do Windows
        if widget.isVisible():
            SWP_NOSIZE = 0x0001
            SWP_NOMOVE = 0x0002
            SWP_NOZORDER = 0x0004
            SWP_NOACTIVATE = 0x0010
            SWP_FRAMECHANGED = 0x0020
            ctypes.windll.user32.SetWindowPos(
                hwnd,
                ctypes.c_void_p(0),
                0,
                0,
                0,
                0,
                SWP_NOSIZE
                | SWP_NOMOVE
                | SWP_NOZORDER
                | SWP_NOACTIVATE
                | SWP_FRAMECHANGED,
            )
    except Exception:  # noqa: BLE001, S110
        pass


def force_windows_normal_state(widget) -> None:
    """
    Chama Win32 ShowWindow(hwnd, SW_SHOWNORMAL) apenas quando o Windows efetivamente
    maximizou/minimizou a janela (contornando SW_SHOWDEFAULT do plugin qwindows após hide()),
    sem interferir no frame inicial de janelas já em estado normal.
    """
    if not IS_WINDOWS:
        return
    try:
        hwnd = ctypes.c_void_p(int(widget.winId()))
        user32 = ctypes.windll.user32
        if user32.IsZoomed(hwnd) or user32.IsIconic(hwnd):
            user32.ShowWindow(hwnd, 1)  # SW_SHOWNORMAL = 1
    except Exception:  # noqa: BLE001, S110
        pass


def get_app_stylesheet() -> str:
    """Retorna o QSS global moderno do PiP Cam baseado nos tokens de COLORS."""
    c = COLORS
    return f"""
    QWidget {{
        font-family: "Segoe UI Variable Text", "Segoe UI", "Inter", sans-serif;
        font-size: 13px;
        color: {c["text_primary"]};
    }}

    QWidget#LauncherWindow, QDialog, QMessageBox {{
        background-color: {c["bg_canvas"]};
    }}
    QMessageBox QLabel {{
        color: {c["text_primary"]};
    }}

    QFrame#TopDivider {{
        background-color: {c["border_subtle"]};
        border: none;
    }}

    QFrame#Sidebar {{
        background-color: {c["bg_sidebar"]};
        border-right: 1px solid {c["border_subtle"]};
    }}

    QFrame#SettingsCard {{
        background-color: {c["bg_card"]};
        border: 1px solid {c["border_subtle"]};
        border-radius: 12px;
    }}

    QFrame#PreviewStageCard {{
        background-color: {c["bg_card_alt"]};
        border: 1px solid {c["border_subtle"]};
        border-radius: 14px;
    }}

    QLabel#PageTitle {{
        font-size: 18px;
        font-weight: 600;
        color: {c["text_primary"]};
    }}

    QLabel#PageSubtitle {{
        font-size: 12px;
        color: {c["text_secondary"]};
    }}

    QLabel#CardTitle {{
        font-size: 13px;
        font-weight: 600;
        color: {c["text_primary"]};
        letter-spacing: 0.2px;
    }}

    QLabel#FieldLabel {{
        font-size: 13px;
        color: {c["text_primary"]};
    }}
    QLabel#FieldLabel:disabled {{
        color: {c["text_muted"]};
    }}

    QLabel#FieldHint {{
        font-size: 11px;
        color: {c["text_secondary"]};
    }}

    QLabel#ValueBadge {{
        background-color: {c["bg_input"]};
        color: {c["text_primary"]};
        border: 1px solid {c["border_subtle"]};
        border-radius: 6px;
        padding: 2px 6px;
        font-family: "Cascadia Mono", "Consolas", monospace;
        font-size: 11px;
        font-weight: 600;
    }}
    QLabel#ValueBadge:disabled {{
        background-color: #1A1E2B;
        color: {c["text_muted"]};
        border-color: rgba(255, 255, 255, 0.04);
    }}

    QLabel#StatusPill {{
        background-color: {c["bg_input"]};
        color: {c["text_secondary"]};
        border: 1px solid {c["border_subtle"]};
        border-radius: 10px;
        padding: 3px 10px;
        font-size: 11px;
        font-weight: 600;
    }}

    QScrollArea {{
        background: transparent;
        border: none;
    }}
    QScrollArea > QWidget > QWidget {{
        background: transparent;
    }}

    /* Scrollbars minimalistas (vertical, horizontal e canto) */
    QScrollBar:vertical {{
        background: transparent;
        width: 7px;
        margin: 4px 1px 4px 1px;
        border: none;
    }}
    QScrollBar::handle:vertical {{
        background: rgba(148, 163, 184, 0.25);
        min-height: 28px;
        border-radius: 3px;
    }}
    QScrollBar::handle:vertical:hover {{
        background: rgba(148, 163, 184, 0.48);
    }}
    QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical,
    QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{
        background: transparent;
        height: 0px;
        border: none;
    }}

    QScrollBar:horizontal {{
        background: transparent;
        height: 7px;
        margin: 1px 4px 1px 4px;
        border: none;
    }}
    QScrollBar::handle:horizontal {{
        background: rgba(148, 163, 184, 0.25);
        min-width: 28px;
        border-radius: 3px;
    }}
    QScrollBar::handle:horizontal:hover {{
        background: rgba(148, 163, 184, 0.48);
    }}
    QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal,
    QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal {{
        background: transparent;
        width: 0px;
        border: none;
    }}

    QAbstractScrollArea::corner {{
        background: transparent;
        border: none;
    }}

    /* Inputs e ComboBoxes modernos */
    QLineEdit, QComboBox {{
        background-color: {c["bg_input"]};
        color: {c["text_primary"]};
        border: 1px solid {c["border_subtle"]};
        border-radius: 8px;
        padding: 4px 10px;
        min-height: 20px;
        selection-background-color: {c["accent"]};
    }}
    QComboBox {{
        padding-right: 30px;
    }}
    QLineEdit:hover, QComboBox:hover {{
        background-color: {c["bg_input_hover"]};
        border: 1px solid {c["border_strong"]};
    }}
    QLineEdit:focus, QComboBox:focus, QComboBox:on {{
        border: 1px solid {c["accent"]};
    }}
    QLineEdit:disabled, QComboBox:disabled {{
        background-color: #1A1E2B;
        color: {c["text_muted"]};
        border: 1px solid rgba(255, 255, 255, 0.04);
    }}
    QLineEdit#ValueBadge {{
        background-color: {c["bg_input"]};
        color: {c["text_primary"]};
        border: 1px solid {c["border_subtle"]};
        border-radius: 6px;
        padding: 2px 4px;
        min-height: 0px;
        font-family: "Cascadia Mono", "Consolas", monospace;
        font-size: 11px;
        font-weight: 600;
    }}
    QLineEdit#ValueBadge:hover {{
        background-color: {c["bg_input_hover"]};
        border: 1px solid {c["border_strong"]};
    }}
    QLineEdit#ValueBadge:focus {{
        background-color: {c["bg_input_hover"]};
        border: 1px solid {c["accent"]};
    }}
    QLineEdit#ValueBadge:disabled {{
        background-color: #1A1E2B;
        color: {c["text_muted"]};
        border: 1px solid rgba(255, 255, 255, 0.04);
    }}
    QComboBox::drop-down {{
        subcontrol-origin: padding;
        subcontrol-position: top right;
        width: 28px;
        border: none;
        background: transparent;
    }}
    QComboBox::down-arrow {{
        image: none;
        width: 0px;
        height: 0px;
    }}
    QComboBox QAbstractItemView {{
        background-color: {c["bg_card"]};
        color: {c["text_primary"]};
        border: 1px solid {c["border_strong"]};
        border-radius: 10px;
        padding: 5px;
        outline: 0;
    }}
    QComboBox QAbstractItemView::item {{
        min-height: 28px;
        padding: 4px 10px;
        border-radius: 6px;
        color: {c["text_primary"]};
        background-color: transparent;
    }}
    QComboBox QAbstractItemView::item:hover {{
        background-color: {c["bg_input_hover"]};
        color: #FFFFFF;
    }}
    QComboBox QAbstractItemView::item:selected {{
        background-color: {c["accent_soft"]};
        color: #FFFFFF;
    }}

    /* Sliders finos e modernos */
    QSlider:horizontal {{
        min-height: 24px;
    }}
    QSlider::groove:horizontal {{
        height: 4px;
        background: #2C3347;
        border-radius: 2px;
    }}
    QSlider::sub-page:horizontal {{
        background: {c["accent"]};
        border-radius: 2px;
    }}
    QSlider::handle:horizontal {{
        background: #FFFFFF;
        border: 2px solid {c["accent"]};
        width: 12px;
        height: 12px;
        margin: -6px 0;
        border-radius: 8px;
    }}
    QSlider::handle:horizontal:hover {{
        background: #FFFFFF;
        border: 3px solid {c["accent_hover"]};
        width: 10px;
        height: 10px;
        margin: -6px 0;
        border-radius: 8px;
    }}

    /* Botões */
    QPushButton {{
        background-color: {c["bg_input"]};
        color: {c["text_primary"]};
        border: 1px solid {c["border_subtle"]};
        border-radius: 8px;
        padding: 6px 12px;
        font-weight: 500;
    }}
    QPushButton:hover {{
        background-color: {c["bg_input_hover"]};
        border: 1px solid {c["border_strong"]};
    }}
    QPushButton:pressed {{
        background-color: #1D2230;
    }}
    QPushButton:checked {{
        background-color: {c["accent_soft"]};
        color: #FFFFFF;
        border: 1px solid {c["accent"]};
    }}

    QPushButton#PrimaryButton {{
        background-color: {c["accent"]};
        color: #FFFFFF;
        border: none;
        border-radius: 10px;
        font-size: 14px;
        font-weight: 600;
        padding: 10px 18px;
    }}
    QPushButton#PrimaryButton:hover {{
        background-color: {c["accent_hover"]};
    }}
    QPushButton#PrimaryButton:pressed {{
        background-color: {c["accent_pressed"]};
    }}

    QPushButton#DangerIconButton {{
        background-color: {c["danger_soft"]};
        color: {c["danger"]};
        border: 1px solid rgba(239, 68, 68, 0.28);
        border-radius: 10px;
    }}
    QPushButton#DangerIconButton:hover {{
        background-color: {c["danger"]};
        color: #FFFFFF;
        border: 1px solid {c["danger"]};
    }}

    QPushButton#IconButton {{
        background-color: {c["bg_input"]};
        border: 1px solid {c["border_subtle"]};
        border-radius: 8px;
        padding: 0px;
    }}
    QPushButton#IconButton:hover {{
        background-color: {c["bg_input_hover"]};
        border: 1px solid {c["border_strong"]};
    }}

    /* Menus de Contexto e Tooltips */
    QMenu {{
        background-color: {c["bg_card"]};
        color: {c["text_primary"]};
        border: 1px solid {c["border_strong"]};
        border-radius: 10px;
        padding: 6px;
    }}
    QMenu::item {{
        padding: 7px 22px 7px 12px;
        border-radius: 6px;
    }}
    QMenu::item:selected {{
        background-color: {c["accent_soft"]};
        color: #FFFFFF;
    }}
    QMenu::separator {{
        height: 1px;
        background: {c["border_subtle"]};
        margin: 5px 8px;
    }}

    QToolTip {{
        background-color: #1E2433;
        color: {c["text_primary"]};
        border: 1px solid {c["border_strong"]};
        border-radius: 6px;
        padding: 5px 8px;
        font-size: 12px;
    }}

    QListWidget {{
        background-color: {c["bg_card"]};
        border: 1px solid {c["border_subtle"]};
        border-radius: 10px;
        padding: 6px;
        outline: none;
    }}
    QListWidget::item {{
        padding: 7px 10px;
        border-radius: 6px;
    }}
    QListWidget::item:hover {{
        background-color: {c["bg_input"]};
    }}
    QListWidget::item:selected {{
        background-color: {c["accent_soft"]};
        color: {c["text_primary"]};
    }}
    """
