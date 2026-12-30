from PyQt6.QtCore import QEvent, QSize, Qt
from PyQt6.QtGui import QKeySequence
from PyQt6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
)

from classes.core.hotkey_manager import format_hotkey_display, parse_hotkey_win32
from classes.ui.icons import get_icon
from classes.ui.modern_widgets import ModernMessageDialog
from classes.ui.theme import COLORS, apply_windows_dark_titlebar, get_app_stylesheet
from utils.functions import DEFAULT_HOTKEYS, IS_WINDOWS

HOTKEY_LABELS = [
    ("toggle_visibility", "Mostrar / Ocultar Câmera"),
    ("toggle_camera", "Trocar Câmera"),
    ("toggle_avatar", "Alternar Modo Avatar"),
    ("toggle_mic", "Mutar / Desmutar Microfone"),
    ("toggle_format", "Alternar Formato"),
    ("toggle_border_mode", "Modo da Borda (Sólida / Áudio)"),
    ("toggle_border_visibility", "Exibir / Ocultar Borda"),
    ("toggle_click_through", "Travar Posição (Click-Through)"),
    ("next_widget_preset", "Próximo Widget da Biblioteca"),
    ("cycle_corner", "Mover para o Próximo Canto"),
    ("toggle_freeze", "Congelar Câmera / Modo Volto Já"),
    ("resize_up", "Aumentar Tamanho (+20px)"),
    ("resize_down", "Diminuir Tamanho (-20px)"),
]

_MODIFIER_KEYS = {
    Qt.Key.Key_Control,
    Qt.Key.Key_Shift,
    Qt.Key.Key_Alt,
    Qt.Key.Key_AltGr,
    Qt.Key.Key_Meta,
}

_QT_KEY_NAMES: dict[int, str] = {
    int(Qt.Key.Key_Equal): "=",
    int(Qt.Key.Key_Plus): "=",
    int(Qt.Key.Key_Minus): "-",
    int(Qt.Key.Key_Space): "space",
    int(Qt.Key.Key_Tab): "tab",
    int(Qt.Key.Key_Return): "enter",
    int(Qt.Key.Key_Enter): "enter",
    int(Qt.Key.Key_Backspace): "backspace",
    int(Qt.Key.Key_Delete): "delete",
    int(Qt.Key.Key_Insert): "insert",
    int(Qt.Key.Key_Home): "home",
    int(Qt.Key.Key_End): "end",
    int(Qt.Key.Key_PageUp): "pageup",
    int(Qt.Key.Key_PageDown): "pagedown",
    int(Qt.Key.Key_Up): "up",
    int(Qt.Key.Key_Down): "down",
    int(Qt.Key.Key_Left): "left",
    int(Qt.Key.Key_Right): "right",
    int(Qt.Key.Key_Comma): ",",
    int(Qt.Key.Key_Period): ".",
    int(Qt.Key.Key_Slash): "/",
    int(Qt.Key.Key_Semicolon): ";",
    int(Qt.Key.Key_Apostrophe): "'",
    int(Qt.Key.Key_BracketLeft): "[",
    int(Qt.Key.Key_BracketRight): "]",
    int(Qt.Key.Key_Backslash): "\\",
    int(Qt.Key.Key_QuoteLeft): "`",
}
for _i in range(1, 13):
    _QT_KEY_NAMES[int(getattr(Qt.Key, f"Key_F{_i}"))] = f"f{_i}"

# Mapeia nativeVirtualKey do Windows para teclas físicas (resolve Shift+1 -> '1' em vez de '!')
_WIN_VK_TO_TOKEN: dict[int, str] = {
    0xBB: "=",
    0x6B: "=",
    0xBD: "-",
    0x6D: "-",
    0x20: "space",
    0xBC: ",",
    0xBE: ".",
    0xBF: "/",
    0xBA: ";",
    0xDE: "'",
    0xDB: "[",
    0xDD: "]",
    0xDC: "\\",
    0xC0: "`",
}
for _c in range(ord("A"), ord("Z") + 1):
    _WIN_VK_TO_TOKEN[_c] = chr(_c).lower()
for _d in range(ord("0"), ord("9") + 1):
    _WIN_VK_TO_TOKEN[_d] = chr(_d)
for _n in range(1, 13):
    _WIN_VK_TO_TOKEN[0x6F + _n] = f"f{_n}"


def _normalize_qt_sequence(seq_str: str) -> str:
    if not seq_str:
        return ""
    first = seq_str.split(",")[0].strip()
    return first.lower().replace(" ", "")


class HotkeyRecorderEdit(QLineEdit):
    """
    Campo de captura direta de atalhos globais (substitui QKeySequenceEdit):
    - Sem bug de borda/padding duplo do QKeySequenceEdit
    - Captura instantaneamente combinações com modificadores (Ctrl/Alt/Shift + tecla)
      ou teclas de função (F1..F12), usando VK físico no Windows para evitar problemas
      com Shift+número ('!'/'@') e teclas acentuadas
    - Exibe estado claro de gravação quando focado e formatação legível ('Ctrl+Alt+S')
    """

    def __init__(self, initial_hotkey: str = "", parent=None):
        super().__init__(parent)
        self.setReadOnly(True)
        self.setFixedHeight(34)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._hotkey_str: str = ""
        self._recording_placeholder = "Pressione o novo atalho..."
        self._idle_placeholder = "Desativado (clique para definir)"
        self.setPlaceholderText(self._idle_placeholder)
        self.set_hotkey(initial_hotkey)

    def set_hotkey(self, hotkey_str: str):
        """Define o atalho normalizado (ex.: 'ctrl+alt+s') e atualiza o texto exibido."""
        self._hotkey_str = _normalize_qt_sequence(hotkey_str)
        self.setText(format_hotkey_display(self._hotkey_str))

    def hotkey(self) -> str:
        """Retorna o atalho no formato interno normalizado (ex.: 'alt+s' ou '')."""
        return self._hotkey_str

    def setKeySequence(self, seq: QKeySequence):
        """Compatibilidade com a interface de QKeySequenceEdit."""
        raw = seq.toString(QKeySequence.SequenceFormat.PortableText)
        self.set_hotkey(raw)

    def keySequence(self) -> QKeySequence:
        """Compatibilidade com a interface de QKeySequenceEdit."""
        return QKeySequence(self._hotkey_str) if self._hotkey_str else QKeySequence()

    def clear(self):
        self._hotkey_str = ""
        super().clear()

    def event(self, ev):
        # Impede que mnemônicos do QDialog (ex.: Alt+C do Cancelar ou Alt+O do OK)
        # roubem a combinação enquanto o usuário está gravando o atalho
        if ev.type() == QEvent.Type.ShortcutOverride and self.hasFocus():
            ev.accept()
            return True
        return super().event(ev)

    def focusInEvent(self, event):
        super().focusInEvent(event)
        self.setPlaceholderText(self._recording_placeholder)
        self.selectAll()

    def focusOutEvent(self, event):
        super().focusOutEvent(event)
        self.setPlaceholderText(self._idle_placeholder)
        self.deselect()
        # Restaura texto salvo caso tenha saído durante preview parcial de modificadores
        self.setText(format_hotkey_display(self._hotkey_str))

    def _extract_key_token(self, event) -> str | None:
        key = event.key()
        if key in _MODIFIER_KEYS or key == Qt.Key.Key_unknown:
            return None

        # 1. Tenta pelo virtual key nativo do Windows (mais confiável com Shift/ABNT2)
        if IS_WINDOWS:
            nvk = int(event.nativeVirtualKey())
            if nvk in _WIN_VK_TO_TOKEN:
                return _WIN_VK_TO_TOKEN[nvk]

        # 2. Fallback pelo Qt.Key (funciona em Linux/macOS e testes sintéticos QKeyEvent)
        if Qt.Key.Key_A <= key <= Qt.Key.Key_Z:
            return chr(int(key)).lower()
        if Qt.Key.Key_0 <= key <= Qt.Key.Key_9:
            return chr(int(key))
        if int(key) in _QT_KEY_NAMES:
            return _QT_KEY_NAMES[int(key)]
        return None

    def keyPressEvent(self, event):
        key = event.key()
        mods = event.modifiers()

        # Esc cancela gravação sem fechar o diálogo; Backspace/Delete sem modificador limpa
        if key == Qt.Key.Key_Escape:
            self.clearFocus()
            event.accept()
            return
        if key in (Qt.Key.Key_Backspace, Qt.Key.Key_Delete) and mods == Qt.KeyboardModifier.NoModifier:
            self.clear()
            event.accept()
            return

        mod_tokens: list[str] = []
        if mods & Qt.KeyboardModifier.ControlModifier:
            mod_tokens.append("ctrl")
        if mods & Qt.KeyboardModifier.AltModifier:
            mod_tokens.append("alt")
        if mods & Qt.KeyboardModifier.ShiftModifier:
            mod_tokens.append("shift")

        # Preview ao vivo enquanto segura apenas modificadores
        if key in _MODIFIER_KEYS:
            if mod_tokens:
                preview = "+".join(format_hotkey_display(m) for m in mod_tokens)
                self.setText(f"{preview}+...")
            event.accept()
            return

        key_token = self._extract_key_token(event)
        if key_token is None:
            event.accept()
            return

        # Exige pelo menos 1 modificador OU tecla F1..F12 para evitar capturar letras comuns
        is_fn_key = key_token.startswith("f") and key_token[1:].isdigit()
        if not mod_tokens and not is_fn_key:
            self.setText("Use Ctrl/Alt/Shift + tecla")
            event.accept()
            return

        combo = "+".join([*mod_tokens, key_token])
        if parse_hotkey_win32(combo) is not None:
            self.set_hotkey(combo)
            self.clearFocus()
        event.accept()

    def keyReleaseEvent(self, event):
        # Se soltou modificadores sem completar um atalho, restaura o valor atual
        if event.key() in _MODIFIER_KEYS and self.text().endswith("..."):
            self.setText(format_hotkey_display(self._hotkey_str))
        event.accept()


class HotkeyDialog(QDialog):
    """
    Diálogo modal moderno para personalizar ou desativar os atalhos globais do PiP Cam,
    com detecção automática de conflitos duplicados e botão de restaurar padrões.
    """

    def __init__(self, current_hotkeys: dict[str, str], parent=None):
        super().__init__(parent)
        self.setWindowTitle("Atalhos Globais")
        self.setStyleSheet(get_app_stylesheet())
        self.setMinimumWidth(520)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(12)

        title = QLabel("Atalhos Globais")
        title.setObjectName("PageTitle")
        layout.addWidget(title)

        info = QLabel(
            "Clique em um campo (ou no X para limpar) e pressione a combinação desejada "
            "(ex.: Ctrl+Alt+S ou F9). Clique em OK para aplicar."
        )
        info.setObjectName("PageSubtitle")
        info.setWordWrap(True)
        layout.addWidget(info)

        card = QFrame()
        card.setObjectName("SettingsCard")
        form = QFormLayout(card)
        form.setContentsMargins(14, 14, 14, 14)
        form.setVerticalSpacing(8)
        form.setHorizontalSpacing(14)

        self.editors: dict[str, HotkeyRecorderEdit] = {}

        for action_key, label_text in HOTKEY_LABELS:
            row = QHBoxLayout()
            row.setSpacing(6)
            raw_val = current_hotkeys.get(
                action_key, DEFAULT_HOTKEYS.get(action_key, "")
            )
            editor = HotkeyRecorderEdit(raw_val)

            btn_clear = QPushButton()
            btn_clear.setObjectName("IconButton")
            btn_clear.setFixedSize(34, 34)
            btn_clear.setIcon(get_icon("x", color=COLORS["text_secondary"], size=14))
            btn_clear.setIconSize(QSize(14, 14))
            btn_clear.setCursor(Qt.CursorShape.PointingHandCursor)
            btn_clear.setToolTip("Limpar e gravar novo atalho")
            btn_clear.clicked.connect(
                lambda _checked=False, ed=editor: self._clear_and_focus(ed)
            )

            row.addWidget(editor, 1)
            row.addWidget(btn_clear)
            form.addRow(label_text, row)
            self.editors[action_key] = editor

        layout.addWidget(card)

        footer = QHBoxLayout()
        self.btn_defaults = QPushButton("Restaurar Padrões")
        self.btn_defaults.setIcon(
            get_icon("refresh", color=COLORS["text_secondary"], size=14)
        )
        self.btn_defaults.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_defaults.clicked.connect(self.reset_defaults)
        footer.addWidget(self.btn_defaults)
        footer.addStretch()

        self.buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        self.buttons.accepted.connect(self._validate_and_accept)
        self.buttons.rejected.connect(self.reject)
        footer.addWidget(self.buttons)
        layout.addLayout(footer)

    def _clear_and_focus(self, editor: HotkeyRecorderEdit):
        """Limpa o campo e já dá foco nele para gravar o novo atalho imediatamente."""
        editor.clear()
        editor.setFocus()

    def showEvent(self, event):
        super().showEvent(event)
        apply_windows_dark_titlebar(self)

    def reset_defaults(self):
        for action_key, editor in self.editors.items():
            editor.set_hotkey(DEFAULT_HOTKEYS.get(action_key, ""))

    def get_hotkeys(self) -> dict[str, str]:
        return {
            action_key: editor.hotkey()
            for action_key, editor in self.editors.items()
        }

    def _validate_and_accept(self):
        hotkeys = self.get_hotkeys()
        seen: dict[str, str] = {}
        label_map = dict(HOTKEY_LABELS)

        for action, combo in hotkeys.items():
            if not combo:
                continue
            if combo in seen:
                ModernMessageDialog.warning(
                    self,
                    "Atalho Duplicado",
                    f"O atalho '{format_hotkey_display(combo)}' está atribuído para:\n"
                    f"• {label_map.get(seen[combo], seen[combo])}\n"
                    f"• {label_map.get(action, action)}\n\n"
                    "Escolha combinações diferentes ou limpe uma delas.",
                )
                return
            seen[combo] = action

        self.accept()
