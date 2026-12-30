from PyQt6.QtCore import QEvent, QPoint, QPointF, Qt
from PyQt6.QtGui import (
    QColor,
    QFocusEvent,
    QKeyEvent,
    QMouseEvent,
    QPixmap,
    QWheelEvent,
)
from PyQt6.QtWidgets import QLabel, QLineEdit, QVBoxLayout, QWidget

from classes.ui.hotkey_dialog import HotkeyDialog, HotkeyRecorderEdit
from classes.ui.modern_widgets import (
    AnimatedStackedWidget,
    ColorSwatchBar,
    FadeEnabledGroup,
    HoverAnimatedButton,
    LivePreviewWidget,
    ModernComboBox,
    SettingsCard,
    SidebarNavButton,
    SmoothMenu,
    SmoothScrollArea,
    SmoothSlider,
    SmoothVUMeter,
    ToggleSwitch,
)


class TestModernWidgets:
    def test_hover_animated_button_interactions_and_collapse(self, qtbot):
        btn = HoverAnimatedButton(
            "Testar",
            bg="#111111",
            hover_bg="#222222",
            pressed_bg="#333333",
            checked_bg="#444444",
            align_left=True,
            fixed_icon_center_x=22,
        )
        btn.setCheckable(True)
        qtbot.add_widget(btn)
        btn.resize(180, 38)
        btn.show()
        qtbot.wait(10)

        qtbot.mouseMove(btn)
        btn.enterEvent(None)
        qtbot.mousePress(btn, Qt.MouseButton.LeftButton)
        qtbot.mouseRelease(btn, Qt.MouseButton.LeftButton)
        btn.leaveEvent(None)
        btn.grab()

        btn.set_collapsed(True, tooltip="Compacto", animate=True)
        assert btn.toolTip() == "Compacto"
        btn.set_collapsed(False, tooltip="", animate=True)
        btn.set_collapsed(True, tooltip="Snap", animate=False)
        assert btn.textOpacity == 0.0
        btn.grab()

    def test_sidebar_nav_button_states_and_collapse(self, qtbot):
        nav = SidebarNavButton("Câmera", "camera")
        qtbot.add_widget(nav)
        nav.resize(180, 38)
        nav.show()
        nav.setChecked(True)
        nav.grab()
        nav.set_collapsed(True, animate=False)
        assert nav.toolTip() == "Câmera"
        nav.set_collapsed(False, animate=False)
        assert nav.toolTip() == ""

    def test_smooth_slider_mouse_drag_fade_and_disable(self, qtbot):
        slider = SmoothSlider(Qt.Orientation.Horizontal)
        slider.setRange(0, 100)
        slider.setValue(25)
        qtbot.add_widget(slider)
        slider.resize(200, 24)
        slider.show()
        qtbot.wait(10)

        slider.enterEvent(None)
        slider.hoverProgress = 1.0
        slider.grab()

        # Clique e arraste direto na trilha
        qtbot.mousePress(slider, Qt.MouseButton.LeftButton, pos=QPoint(150, 12))
        assert slider.value() > 50
        qtbot.mouseMove(slider, pos=QPoint(50, 12))
        assert slider.value() < 50
        qtbot.mouseRelease(slider, Qt.MouseButton.LeftButton, pos=QPoint(50, 12))
        slider.leaveEvent(None)

        slider.set_visual_value(62.5)
        slider.set_active_fade(0.5)
        slider.grab()

        slider.setEnabled(False)
        slider.grab()
        slider.setEnabled(True)

    def test_toggle_switch_animations_and_painting(self, qtbot):
        sw = ToggleSwitch("Ativar")
        qtbot.add_widget(sw)
        sw.resize(140, 28)
        sw.show()
        sw.enterEvent(None)
        sw.setChecked(True)
        qtbot.wait(30)
        sw.grab()
        sw.leaveEvent(None)
        sw.set_collapsed(True, tooltip="Switch")
        assert sw.text() == ""
        sw.grab()

    def test_settings_card_and_fade_enabled_group(self, qtbot):
        card = SettingsCard("Teste", "sliders")
        qtbot.add_widget(card)
        lbl_ctrl = QLabel("Controle")
        card.add_widget_row("Linha Vertical", lbl_ctrl, hint="Dica", vertical=True)
        card.set_row_visible(lbl_ctrl, False)
        card.set_row_enabled(lbl_ctrl, False)
        card.add_header_widget(QLabel("Ação"))

        group = FadeEnabledGroup()
        sl = SmoothSlider()
        badge = QLabel("1.0x")
        badge.setObjectName("ValueBadge")
        holder = QWidget()
        hlay = QVBoxLayout(holder)
        hlay.addWidget(sl)
        hlay.addWidget(badge)
        group.add_widget_row("Linha V", holder, hint="Sub", vertical=True)
        card.add_custom_widget(group)

        card.show()
        qtbot.wait(10)
        group.set_enabled_animated(False, animate=True)
        group.finish_immediately()
        assert group.isEnabled() is False
        group.set_enabled_animated(True, animate=False)
        assert group.isEnabled() is True

    def test_smooth_vu_meter_ballistics_and_paint_zones(self, qtbot):
        vu = SmoothVUMeter()
        qtbot.add_widget(vu)
        vu.resize(200, 14)
        vu.show()
        vu.set_threshold(0.25)

        for lvl in (0.95, 0.75, 0.35, 0.0):
            vu.set_level(lvl)
            for _ in range(20):
                vu._tick()
            vu.grab()

        vu.setValue(50)
        assert vu.value() == 50
        vu.hide()
        vu.set_level(0.4)
        assert vu._display_value == 0.4

    def test_color_swatch_bar_emits_selected_color(self, qtbot):
        bar = ColorSwatchBar()
        qtbot.add_widget(bar)
        bar.show()
        bar.set_active_color("#2ecc71")
        with qtbot.wait_signal(bar.color_selected):
            next(iter(bar._buttons.values())).click()

    def test_animated_stacked_widget_switches_cleanly(self, qtbot):
        stack = AnimatedStackedWidget(duration_ms=40)
        qtbot.add_widget(stack)
        p1, p2 = QLabel("P1"), QLabel("P2")
        stack.addWidget(p1)
        stack.addWidget(p2)
        stack.show()

        stack.setCurrentIndexAnimated(0)  # no-op
        stack.setCurrentIndexAnimated(1)
        qtbot.wait_until(lambda: stack._fade_anim is None, timeout=500)
        assert stack.currentIndex() == 1
        assert p2.graphicsEffect() is None

    def test_modern_combo_box_popup_and_hover(self, qtbot):
        combo = ModernComboBox()
        combo.addItems(["Opção A", "Opção B", "Opção C"])
        qtbot.add_widget(combo)
        combo.resize(180, 34)
        combo.show()

        combo.enterEvent(None)
        combo.grab()

        # 1. Fade-in ao abrir e fade-out ao selecionar item (hidePopup)
        combo.showPopup()
        popup = combo._get_popup_container()
        assert popup is not None
        assert popup.isVisible() is True
        assert combo._popup_anim is not None
        qtbot.wait_until(lambda: popup.windowOpacity() >= 0.99, timeout=1000)

        combo.hidePopup()
        assert combo._hiding_popup is True
        assert combo._popup_anim is not None
        qtbot.wait_until(lambda: not popup.isVisible(), timeout=1000)
        assert combo._hiding_popup is False
        assert popup.windowOpacity() == 1.0

        # 2. Fade-out também quando fechado por clique externo / Esc (QEvent.Close)
        combo.showPopup()
        qtbot.wait_until(lambda: popup.windowOpacity() >= 0.99, timeout=1000)
        popup.close()
        assert combo._hiding_popup is True
        assert popup.isVisible() is True
        qtbot.wait_until(lambda: not popup.isVisible(), timeout=1000)
        assert combo._hiding_popup is False

        combo.leaveEvent(None)
        combo.grab()

    def test_smooth_menu_show_fade(self, qtbot):
        menu = SmoothMenu()
        menu.addAction("Ação 1")
        qtbot.add_widget(menu)
        menu.show()
        qtbot.wait(20)
        assert menu._fade_anim is not None
        menu.hide()

    def test_smooth_scroll_area_wheel_angle_and_pixel_delta(self, qtbot):
        area = SmoothScrollArea(step_px=60, duration_ms=40)
        inner = QWidget()
        inner.setFixedSize(200, 900)
        area.setWidget(inner)
        area.setFixedSize(220, 200)
        qtbot.add_widget(area)
        area.show()
        qtbot.wait(10)

        # Rolagem via mouse wheel (angleDelta)
        ev_angle = QWheelEvent(
            QPointF(50, 50),
            QPointF(50, 50),
            QPoint(0, 0),
            QPoint(0, -120),
            Qt.MouseButton.NoButton,
            Qt.KeyboardModifier.NoModifier,
            Qt.ScrollPhase.NoScrollPhase,
            False,
        )
        area.wheelEvent(ev_angle)
        qtbot.wait(60)
        assert area.verticalScrollBar().value() > 0

        # Rolagem via trackpad (pixelDelta)
        ev_px = QWheelEvent(
            QPointF(50, 50),
            QPointF(50, 50),
            QPoint(0, -40),
            QPoint(0, 0),
            Qt.MouseButton.NoButton,
            Qt.KeyboardModifier.NoModifier,
            Qt.ScrollPhase.NoScrollPhase,
            False,
        )
        area.wheelEvent(ev_px)
        assert area.verticalScrollBar().value() >= 40

    def test_live_preview_widget_crossfade_wheel_and_hover(self, qtbot):
        preview = LivePreviewWidget(260, 240)
        qtbot.add_widget(preview)
        preview.show()
        qtbot.wait(10)

        pix1 = QPixmap(180, 180)
        pix1.fill(QColor(200, 40, 40))
        pix2 = QPixmap(180, 180)
        pix2.fill(QColor(40, 80, 220))

        preview.setPixmap(pix1)
        preview.start_crossfade(duration_ms=40)
        preview.setPixmap(pix2)
        qtbot.wait_until(lambda: preview._crossfade_anim is None, timeout=500)

        # Hover no canto vazio do painel NÃO exibe a toolbar
        out_move = QMouseEvent(
            QEvent.Type.MouseMove,
            QPointF(5.0, 5.0),
            QPointF(5.0, 5.0),
            Qt.MouseButton.NoButton,
            Qt.MouseButton.NoButton,
            Qt.KeyboardModifier.NoModifier,
        )
        preview.mouseMoveEvent(out_move)
        assert not preview.toolbar.isVisible()

        # Hover sobre o widget live (centro) exibe a toolbar
        in_move = QMouseEvent(
            QEvent.Type.MouseMove,
            QPointF(preview.width() / 2.0, preview.height() / 2.0),
            QPointF(preview.width() / 2.0, preview.height() / 2.0),
            Qt.MouseButton.NoButton,
            Qt.MouseButton.NoButton,
            Qt.KeyboardModifier.NoModifier,
        )
        preview.mouseMoveEvent(in_move)
        assert preview.toolbar.isVisible()

        # Sair para fora do widget live (mas ainda dentro do painel) oculta a toolbar
        preview.mouseMoveEvent(out_move)
        qtbot.wait(150)
        assert not preview.toolbar.isVisible()

        preview.leaveEvent(None)
        qtbot.wait(150)

        with qtbot.wait_signal(preview.wheel_resize):
            preview.wheelEvent(
                QWheelEvent(
                    QPointF(50, 50),
                    QPointF(50, 50),
                    QPoint(0, 0),
                    QPoint(0, 120),
                    Qt.MouseButton.NoButton,
                    Qt.KeyboardModifier.NoModifier,
                    Qt.ScrollPhase.NoScrollPhase,
                    False,
                )
            )
        with qtbot.wait_signal(preview.wheel_zoom):
            preview.wheelEvent(
                QWheelEvent(
                    QPointF(50, 50),
                    QPointF(50, 50),
                    QPoint(0, 0),
                    QPoint(0, -120),
                    Qt.MouseButton.NoButton,
                    Qt.KeyboardModifier.ControlModifier,
                    Qt.ScrollPhase.NoScrollPhase,
                    False,
                )
            )

        preview.setText("Sem sinal")
        assert preview.toolbar.isHidden()
        preview.clear()
        preview.set_hide_toolbar(True)
        assert preview.toolbar.isHidden()

    def test_hotkey_recorder_and_dialog_validation(self, qtbot):
        rec = HotkeyRecorderEdit("alt+a")
        qtbot.add_widget(rec)
        rec.show()
        assert rec.hotkey() == "alt+a"

        # Backspace limpa atalho
        rec.keyPressEvent(
            QKeyEvent(
                QKeyEvent.Type.KeyPress,
                Qt.Key.Key_Backspace,
                Qt.KeyboardModifier.NoModifier,
            )
        )
        assert rec.hotkey() == ""

        # Tecla de função sem modificador (F8)
        rec.keyPressEvent(
            QKeyEvent(
                QKeyEvent.Type.KeyPress,
                Qt.Key.Key_F8,
                Qt.KeyboardModifier.NoModifier,
            )
        )
        assert rec.hotkey() == "f8"

        # Combinação com modificador (Ctrl+Shift+K)
        rec.keyPressEvent(
            QKeyEvent(
                QKeyEvent.Type.KeyPress,
                Qt.Key.Key_K,
                Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.ShiftModifier,
            )
        )
        assert rec.hotkey() == "ctrl+shift+k"

        # Dialog: restaurar padrões e salvar sem conflito
        dlg = HotkeyDialog({"toggle_avatar": "ctrl+alt+a"})
        qtbot.add_widget(dlg)
        dlg.reset_defaults()
        assert dlg.get_hotkeys()["toggle_avatar"] == "alt+a"
        dlg._validate_and_accept()
        assert dlg.result() == HotkeyDialog.DialogCode.Accepted

    def test_modern_message_dialog_variants_and_actions(self, qtbot):
        """Valida renderização Studio Dark e retorno dos diálogos de aviso/confirmação."""
        from classes.ui.modern_widgets import ModernMessageDialog

        dlg_info = ModernMessageDialog("Aviso", "Mensagem de teste", variant="info")
        qtbot.add_widget(dlg_info)
        dlg_info.show()
        assert dlg_info.btn_cancel is None
        dlg_info.btn_confirm.click()
        assert dlg_info.result() == dlg_info.DialogCode.Accepted

        dlg_q = ModernMessageDialog(
            "Confirmar Reset",
            "Deseja apagar?",
            variant="question",
            confirm_text="Apagar Tudo",
            cancel_text="Cancelar",
            destructive=True,
            default_cancel=True,
        )
        qtbot.add_widget(dlg_q)
        dlg_q.show()
        assert dlg_q.btn_cancel is not None
        dlg_q.btn_cancel.click()
        assert dlg_q.result() == dlg_q.DialogCode.Rejected

    def test_smooth_slider_ignores_wheel_and_value_badge_handles_wheel_and_edit(
        self, qtbot
    ):
        """SmoothSlider ignora scroll (para rolar a página), enquanto SliderValueBadge aceita scroll e edição validada."""
        from classes.ui.modern_widgets import SliderValueBadge

        slider = SmoothSlider(Qt.Orientation.Horizontal)
        slider.setRange(100, 500)
        slider.setSingleStep(10)
        slider.setValue(100)
        qtbot.add_widget(slider)

        badge = SliderValueBadge(
            "1.0x",
            slider=slider,
            scale=100.0,
            allow_float=True,
            formatter=lambda v: f"{v / 100:.1f}x",
        )
        slider.valueChanged.connect(lambda v: badge.setText(f"{v / 100:.1f}x"))
        qtbot.add_widget(badge)

        # Scroll direto no SmoothSlider é ignorado e não altera o valor
        ev_slider_wheel = QWheelEvent(
            QPointF(20, 10),
            QPointF(20, 10),
            QPoint(0, 0),
            QPoint(0, 120),
            Qt.MouseButton.NoButton,
            Qt.KeyboardModifier.NoModifier,
            Qt.ScrollPhase.NoScrollPhase,
            False,
        )
        slider.wheelEvent(ev_slider_wheel)
        assert ev_slider_wheel.isAccepted() is False
        assert slider.value() == 100

        # Scroll no indicador (badge) ajusta passo a passo e aceita o evento
        ev_badge_up = QWheelEvent(
            QPointF(20, 10),
            QPointF(20, 10),
            QPoint(0, 0),
            QPoint(0, 120),
            Qt.MouseButton.NoButton,
            Qt.KeyboardModifier.NoModifier,
            Qt.ScrollPhase.NoScrollPhase,
            False,
        )
        badge.wheelEvent(ev_badge_up)
        assert ev_badge_up.isAccepted() is True
        assert slider.value() == 110
        assert badge.text() == "1.1x"

        # Edição manual válida com vírgula decimal -> aplica escala e reformata
        badge.focusInEvent(QFocusEvent(QFocusEvent.Type.FocusIn))
        assert badge.text() == "1.1"
        QLineEdit.setText(badge, "2,5")
        badge._on_return_pressed()
        assert slider.value() == 250
        assert badge.text() == "2.5x"

        # Edição fora do intervalo -> clamp ao máximo (500 -> 5.0x)
        badge.focusInEvent(QFocusEvent(QFocusEvent.Type.FocusIn))
        QLineEdit.setText(badge, "99")
        badge.focusOutEvent(QFocusEvent(QFocusEvent.Type.FocusOut))
        assert slider.value() == 500
        assert badge.text() == "5.0x"

        # Entrada inválida/vazia -> mantém valor atual e restaura formatação
        badge.focusInEvent(QFocusEvent(QFocusEvent.Type.FocusIn))
        QLineEdit.setText(badge, "")
        badge.focusOutEvent(QFocusEvent(QFocusEvent.Type.FocusOut))
        assert slider.value() == 500
        assert badge.text() == "5.0x"

        # Escape cancela edição sem alterar slider
        badge.focusInEvent(QFocusEvent(QFocusEvent.Type.FocusIn))
        QLineEdit.setText(badge, "1.5")
        esc_ev = QKeyEvent(
            QKeyEvent.Type.KeyPress,
            Qt.Key.Key_Escape,
            Qt.KeyboardModifier.NoModifier,
        )
        badge.keyPressEvent(esc_ev)
        badge.focusOutEvent(QFocusEvent(QFocusEvent.Type.FocusOut))
        assert slider.value() == 500
        assert badge.text() == "5.0x"

        # Slider com valores negativos (ex.: Brilho -50..50)
        b_slider = SmoothSlider(Qt.Orientation.Horizontal)
        b_slider.setRange(-50, 50)
        b_slider.setValue(0)
        qtbot.add_widget(b_slider)
        b_badge = SliderValueBadge(
            "0",
            slider=b_slider,
            formatter=lambda v: f"{v:+d}" if v != 0 else "0",
        )
        qtbot.add_widget(b_badge)
        b_badge.focusInEvent(QFocusEvent(QFocusEvent.Type.FocusIn))
        QLineEdit.setText(b_badge, "-25")
        b_badge._on_return_pressed()
        assert b_slider.value() == -25
        assert b_badge.text() == "-25"

        # Animação suave (visualPos) ao mudar valor em slider visível
        slider.resize(200, 24)
        slider.show()
        qtbot.wait(20)
        slider.setValue(200)
        assert slider.value() == 200
        assert slider._value_anim.state() == slider._value_anim.State.Running
        qtbot.wait_until(
            lambda: slider._value_anim.state() != slider._value_anim.State.Running,
            timeout=1000,
        )
        assert slider._current_visual_value() == 200.0
