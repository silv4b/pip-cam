from classes.ui.floating_toolbar import FloatingToolbar


class TestFloatingToolbar:
    def test_toolbar_creation(self, qtbot):
        """Verifica que a FloatingToolbar é criada e inicia oculta (hide() é chamado no __init__)."""
        toolbar = FloatingToolbar()
        qtbot.add_widget(toolbar)
        assert toolbar.isHidden()

    def test_all_buttons_exist(self, qtbot):
        """Confirma que todos os 8 botões de controle estão presentes na toolbar."""
        toolbar = FloatingToolbar()
        qtbot.add_widget(toolbar)

        assert toolbar.btn_minus is not None
        assert toolbar.btn_plus is not None
        assert toolbar.btn_format is not None
        assert toolbar.btn_close is not None
        assert toolbar.btn_mic is not None
        assert toolbar.btn_avatar is not None
        assert toolbar.btn_border_mode is not None
        assert toolbar.btn_cam is not None

    def test_close_signal(self, qtbot):
        """Testa que clicar no botão de fechar emite o sinal close_requested."""
        toolbar = FloatingToolbar()
        qtbot.add_widget(toolbar)

        with qtbot.wait_signal(toolbar.close_requested):
            toolbar.btn_close.click()

    def test_resize_plus_signal(self, qtbot):
        """Confirma que o botão '+' emite resize_requested com valor positivo (20) para aumentar o widget."""
        toolbar = FloatingToolbar()
        qtbot.add_widget(toolbar)

        with qtbot.wait_signal(toolbar.resize_requested) as blocker:
            toolbar.btn_plus.click()
        assert blocker.args == [20]

    def test_resize_minus_signal(self, qtbot):
        """Confirma que o botão '-' emite resize_requested com valor negativo (-20) para diminuir o widget."""
        toolbar = FloatingToolbar()
        qtbot.add_widget(toolbar)

        with qtbot.wait_signal(toolbar.resize_requested) as blocker:
            toolbar.btn_minus.click()
        assert blocker.args == [-20]

    def test_camera_toggle_signal(self, qtbot):
        """Testa que o botão de câmera emite o sinal camera_toggled ao ser clicado."""
        toolbar = FloatingToolbar()
        qtbot.add_widget(toolbar)

        with qtbot.wait_signal(toolbar.camera_toggled):
            toolbar.btn_cam.click()

    def test_mic_toggle_signal(self, qtbot):
        """Testa que o botão de microfone emite o sinal mic_toggled ao ser clicado."""
        toolbar = FloatingToolbar()
        qtbot.add_widget(toolbar)

        with qtbot.wait_signal(toolbar.mic_toggled):
            toolbar.btn_mic.click()

    def test_avatar_toggle_signal(self, qtbot):
        """Testa que o botão de avatar emite o sinal avatar_toggled ao ser clicado."""
        toolbar = FloatingToolbar()
        qtbot.add_widget(toolbar)

        with qtbot.wait_signal(toolbar.avatar_toggled):
            toolbar.btn_avatar.click()

    def test_format_toggle_signal(self, qtbot):
        """Testa que o botão de formato emite o sinal format_toggled ao ser clicado."""
        toolbar = FloatingToolbar()
        qtbot.add_widget(toolbar)

        with qtbot.wait_signal(toolbar.format_toggled):
            toolbar.btn_format.click()

    def test_border_mode_toggle_signal(self, qtbot):
        """Testa que o botão de modo de borda (Discord/áudio) emite o sinal border_mode_toggled ao ser clicado."""
        toolbar = FloatingToolbar()
        qtbot.add_widget(toolbar)

        with qtbot.wait_signal(toolbar.border_mode_toggled):
            toolbar.btn_border_mode.click()

    def test_button_tooltips(self, qtbot):
        """Verifica que os botões possuem tooltips informativos indicando o atalho de teclado correspondente."""
        toolbar = FloatingToolbar()
        qtbot.add_widget(toolbar)

        assert toolbar.btn_format.toolTip() == "Alternar Formato (Alt+F)"
        assert toolbar.btn_border_mode.toolTip() == "Modo Discord / Áudio (Alt+D)"

    def test_button_sizes(self, qtbot):
        """Confirma que todos os botões têm tamanho fixo de 32x32 pixels, garantindo consistência visual."""
        toolbar = FloatingToolbar()
        qtbot.add_widget(toolbar)

        assert toolbar.btn_close.size().width() == 32
        assert toolbar.btn_close.size().height() == 32
        assert toolbar.btn_cam.size().width() == 32
        assert toolbar.btn_cam.size().height() == 32

    def test_all_signals_defined(self, qtbot):
        """Verifica que todos os 7 sinais de comunicação com o widget pai estão definidos na classe."""
        toolbar = FloatingToolbar()
        qtbot.add_widget(toolbar)

        assert hasattr(toolbar, "close_requested")
        assert hasattr(toolbar, "resize_requested")
        assert hasattr(toolbar, "camera_toggled")
        assert hasattr(toolbar, "mic_toggled")
        assert hasattr(toolbar, "avatar_toggled")
        assert hasattr(toolbar, "format_toggled")
        assert hasattr(toolbar, "border_mode_toggled")

    def test_toolbar_without_parent_does_not_crash(self, qtbot):
        """FloatingToolbar criada sem parent não deve crashar."""
        toolbar = FloatingToolbar()
        qtbot.add_widget(toolbar)
        assert toolbar is not None

    def test_toolbar_show_hide_cycle(self, qtbot):
        """Ciclo show/hide múltiplas vezes não deve causar erro."""
        toolbar = FloatingToolbar()
        qtbot.add_widget(toolbar)
        for _ in range(5):
            toolbar.show()
            assert toolbar.isVisible()
            toolbar.hide()
            assert toolbar.isHidden()

    def test_rapid_button_clicks(self, qtbot):
        """Múltiplos clicks rápidos no mesmo botão não devem acumular sinais quebrados."""
        toolbar = FloatingToolbar()
        qtbot.add_widget(toolbar)
        toolbar.show()
        received_count = 0

        def count():
            nonlocal received_count
            received_count += 1

        toolbar.close_requested.connect(count)
        for _ in range(10):
            toolbar.btn_close.click()
        assert received_count == 10

    def test_preview_toolbar_shows_all_nine_buttons_centered_symmetrically(self, qtbot):
        """No preview, todos os 9 botões (incluindo btn_close) ficam visíveis e centralizados simetricamente."""
        from classes.ui.modern_widgets import LivePreviewWidget

        preview = LivePreviewWidget(290, 240)
        qtbot.add_widget(preview)
        preview.show()

        assert preview.toolbar.btn_close.isHidden() is False

        for size in ((200, 200), (260, 240)):
            preview._content_w, preview._content_h = size
            preview._reposition_toolbar()
            preview.toolbar.show()
            qtbot.wait(10)

            row1 = [
                preview.toolbar.btn_minus,
                preview.toolbar.btn_plus,
                preview.toolbar.btn_format,
                preview.toolbar.btn_border_vis,
                preview.toolbar.btn_close,
            ]
            row2 = [
                preview.toolbar.btn_mic,
                preview.toolbar.btn_avatar,
                preview.toolbar.btn_border_mode,
                preview.toolbar.btn_cam,
            ]
            r1_center = (row1[0].geometry().left() + row1[-1].geometry().right()) / 2
            r2_center = (row2[0].geometry().left() + row2[-1].geometry().right()) / 2
            assert abs(r1_center - r2_center) <= 1.0

    def test_compact_120px_widget_uses_three_rows_fitting_inside_circle(self, qtbot):
        """Em 120x120, os 9 botões do widget se organizam em 3 linhas (3/3/3) cabendo com folga dentro de 120px."""
        toolbar = FloatingToolbar()
        qtbot.add_widget(toolbar)

        cw, ch = toolbar.adapt_to_size(120, 120)
        assert toolbar._row3_widget.isHidden() is False
        assert toolbar.row1.count() == 3
        assert toolbar.row2.count() == 3
        assert toolbar.row3.count() == 3
        assert cw < 100 and ch < 100

        # Ao voltar para >= 200px no círculo, retorna automaticamente para 2 linhas (5/4)
        cw2, ch2 = toolbar.adapt_to_size(220, 220, mode="Círculo")
        assert toolbar._row3_widget.isHidden() is True
        assert toolbar.row1.count() == 5
        assert toolbar.row2.count() == 4
        assert cw2 > cw and ch2 < cw2

    def test_rectangular_modes_only_compact_below_170_width(self, qtbot):
        """Em formatos retangulares (4:3, 16:9, 1:1, 9:16), modo compacto 3 linhas só ativa quando largura < 170."""
        toolbar = FloatingToolbar()
        qtbot.add_widget(toolbar)

        # Largura < 170 -> compacto 3 linhas
        toolbar.adapt_to_size(160, 120, mode="4:3 (Retângulo)")
        assert toolbar._row3_widget.isHidden() is False
        assert toolbar.row3.count() == 3

        # Largura >= 170 (mesmo com altura < 170) -> 2 linhas
        toolbar.adapt_to_size(170, 127, mode="4:3 (Retângulo)")
        assert toolbar._row3_widget.isHidden() is True
        assert toolbar.row1.count() == 5
        assert toolbar.row2.count() == 4

        toolbar.adapt_to_size(214, 120, mode="16:9 (Widescreen)")
        assert toolbar._row3_widget.isHidden() is True
        assert toolbar.row1.count() == 5
        assert toolbar.row2.count() == 4

        # 9:16 com largura 120 (< 170) -> compacto 3 linhas
        toolbar.adapt_to_size(120, 214, mode="9:16 (Vertical)")
        assert toolbar._row3_widget.isHidden() is False
        assert toolbar.row3.count() == 3

    def test_all_buttons_keep_circular_radius_when_adapted_to_200px_and_120px(
        self, qtbot
    ):
        """Todos os 9 botões (inclusive os com estado) atualizam border-radius para metade do tamanho em 200x200 e 120x120."""
        toolbar = FloatingToolbar()
        qtbot.add_widget(toolbar)
        toolbar.update_states(
            is_mic_muted=True,
            use_avatar=True,
            is_audio_mode=True,
            show_border=False,
        )

        for (w, h), expected_radius in (
            ((200, 200), "border-radius: 13px;"),
            ((120, 120), "border-radius: 10px;"),
            ((300, 300), "border-radius: 16px;"),
        ):
            toolbar.adapt_to_size(w, h)
            for btn, _ in toolbar._all_buttons:
                assert expected_radius in btn.styleSheet()
