import numpy as np
import pytest
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QColor, QImage, QPixmap

from classes.core.video_processor import VideoProcessor


@pytest.fixture
def sample_frame():
    """Cria um frame de teste uniforme (480x640) com valor de cor 128 em todos os pixels."""
    return np.full((480, 640, 3), 128, dtype=np.uint8)


class TestProcessFrame:
    def test_returns_none_for_none_frame(self):
        """Garante que process_frame retorna None ao receber um frame inválido (None), evitando crashes."""
        result = VideoProcessor.process_frame(None, 100, 50, 50, 320, 240)
        assert result is None

    def test_returns_qimage_for_valid_frame(self, sample_frame):
        """Verifica que um frame válido (numpy array) é convertido com sucesso para QImage."""
        result = VideoProcessor.process_frame(sample_frame, 100, 50, 50, 320, 240)
        assert isinstance(result, QImage)

    def test_returns_qimage_with_correct_format(self, sample_frame):
        """Confirma que o QImage resultante usa o formato RGB888, garantindo compatibilidade com PyQt6."""
        result = VideoProcessor.process_frame(sample_frame, 100, 50, 50, 320, 240)
        assert result.format() == QImage.Format.Format_RGB888

    def test_returns_correct_dimensions(self, sample_frame):
        """Valida que o frame é redimensionado antecipadamente em OpenCV para as dimensões alvo (target_w x target_h)."""
        result = VideoProcessor.process_frame(sample_frame, 100, 50, 50, 320, 240)
        assert result.width() == 320
        assert result.height() == 240

    def test_zoom_applies_correctly(self, sample_frame):
        """Testa que o zoom de 2x (valor 200) é aplicado corretamente e gera um QImage válido."""
        frame = np.zeros((480, 640, 3), dtype=np.uint8)
        frame[100:200, 100:200] = 255

        result = VideoProcessor.process_frame(frame, 200, 50, 50, 320, 240)
        assert isinstance(result, QImage)

    def test_pan_center(self, sample_frame):
        """Verifica que o pan centralizado (50/50) com zoom funciona sem erros."""
        result = VideoProcessor.process_frame(sample_frame, 150, 50, 50, 320, 240)
        assert isinstance(result, QImage)

    def test_pan_extreme_left(self, sample_frame):
        """Testa o pan horizontal no extremo esquerdo (pan_x=0) com zoom, garantindo que não causa crash."""
        result = VideoProcessor.process_frame(sample_frame, 200, 0, 50, 320, 240)
        assert isinstance(result, QImage)

    def test_pan_extreme_right(self, sample_frame):
        """Testa o pan horizontal no extremo direito (pan_x=100) com zoom, garantindo que não causa crash."""
        result = VideoProcessor.process_frame(sample_frame, 200, 100, 50, 320, 240)
        assert isinstance(result, QImage)

    def test_pan_extreme_top(self, sample_frame):
        """Testa o pan vertical no extremo superior (pan_y=0) com zoom, garantindo que não causa crash."""
        result = VideoProcessor.process_frame(sample_frame, 200, 50, 0, 320, 240)
        assert isinstance(result, QImage)

    def test_pan_extreme_bottom(self, sample_frame):
        """Testa o pan vertical no extremo inferior (pan_y=100) com zoom, garantindo que não causa crash."""
        result = VideoProcessor.process_frame(sample_frame, 200, 50, 100, 320, 240)
        assert isinstance(result, QImage)

    def test_no_zoom_no_crop_needed(self, sample_frame):
        """Confirma que sem zoom e com target igual ao original, o frame mantém suas dimensões exatas."""
        result = VideoProcessor.process_frame(sample_frame, 100, 50, 50, 640, 480)
        assert isinstance(result, QImage)
        assert result.width() == 640
        assert result.height() == 480

    def test_flip_horizontal_is_applied(self):
        """Verifica que o espelhamento horizontal (cv2.flip) é aplicado: pixels brancos à esquerda aparecem à direita."""
        frame = np.zeros((100, 100, 3), dtype=np.uint8)
        frame[:, :10] = 255

        result = VideoProcessor.process_frame(frame, 100, 50, 50, 100, 100)

        left_pixel = result.pixelColor(0, 0)
        right_pixel = result.pixelColor(99, 0)

        assert right_pixel.red() == 255
        assert left_pixel.red() == 0

    def test_bgr_to_rgb_conversion(self):
        """Confirma que a conversão de BGR (OpenCV) para RGB (Qt) é feita corretamente: canal azul vira vermelho."""
        frame = np.zeros((100, 100, 3), dtype=np.uint8)
        frame[:, :] = [255, 0, 0]

        result = VideoProcessor.process_frame(frame, 100, 50, 50, 100, 100)

        pixel = result.pixelColor(0, 0)
        assert pixel.red() == 0
        assert pixel.green() == 0
        assert pixel.blue() == 255

    def test_various_aspect_ratios(self, sample_frame):
        """Testa que o processamento aceita diferentes aspect ratios (16:9, 4:3, 1:1) e sempre retorna um QImage válido."""
        ratios = [(16, 9), (4, 3), (1, 1)]
        for w, h in ratios:
            result = VideoProcessor.process_frame(
                sample_frame, 100, 50, 50, w * 10, h * 10
            )
            assert isinstance(result, QImage)

    def test_max_zoom(self, sample_frame):
        """Valida que o zoom máximo (500 = 5x) é aplicado sem erros."""
        result = VideoProcessor.process_frame(sample_frame, 500, 50, 50, 320, 240)
        assert isinstance(result, QImage)

    def test_min_zoom(self, sample_frame):
        """Valida que o zoom mínimo (100 = 1x, sem zoom) é aplicado sem erros."""
        result = VideoProcessor.process_frame(sample_frame, 100, 50, 50, 320, 240)
        assert isinstance(result, QImage)

    def test_zero_target_width_does_not_crash(self, sample_frame):
        """Garante que target_w=0 é tratado sem divisão por zero."""
        result = VideoProcessor.process_frame(sample_frame, 100, 50, 50, 0, 240)
        assert result is None

    def test_zero_target_height_does_not_crash(self, sample_frame):
        """Garante que target_h=0 é tratado sem divisão por zero."""
        result = VideoProcessor.process_frame(sample_frame, 100, 50, 50, 320, 0)
        assert result is None

    def test_both_targets_zero_does_not_crash(self, sample_frame):
        """Garante que target_w=0 e target_h=0 é tratado sem crash."""
        result = VideoProcessor.process_frame(sample_frame, 100, 50, 50, 0, 0)
        assert result is None


class TestCreateMaskedPixmap:
    def test_circle_mode(self, sample_frame):
        """Testa a geração de máscara circular com borda, verificando que o QPixmap final tem o tamanho correto."""
        qimage = VideoProcessor.process_frame(sample_frame, 100, 50, 50, 200, 200)
        pixmap = VideoProcessor.create_masked_pixmap(
            qimage, 200, 200, "Circulo", "#4d6fc4", border_width=6.0, show_border=True
        )
        assert isinstance(pixmap, QPixmap)
        assert pixmap.width() == 200
        assert pixmap.height() == 200

    def test_square_mode(self, sample_frame):
        """Testa a geração de máscara com retângulo arredondado ('1:1 Quadrado')."""
        qimage = VideoProcessor.process_frame(sample_frame, 100, 50, 50, 200, 200)
        pixmap = VideoProcessor.create_masked_pixmap(
            qimage,
            200,
            200,
            "1:1 (Quadrado)",
            "#4d6fc4",
            border_width=6.0,
            show_border=True,
        )
        assert isinstance(pixmap, QPixmap)

    def test_4x3_mode(self, sample_frame):
        """Testa a geração de máscara para o formato 4:3 com borda."""
        qimage = VideoProcessor.process_frame(sample_frame, 100, 50, 50, 200, 150)
        pixmap = VideoProcessor.create_masked_pixmap(
            qimage, 200, 150, "4:3", "#4d6fc4", border_width=6.0, show_border=True
        )
        assert isinstance(pixmap, QPixmap)

    def test_no_border(self, sample_frame):
        """Verifica que a máscara é gerada corretamente mesmo quando a borda está desabilitada (show_border=False)."""
        qimage = VideoProcessor.process_frame(sample_frame, 100, 50, 50, 200, 200)
        pixmap = VideoProcessor.create_masked_pixmap(
            qimage, 200, 200, "Circulo", "#4d6fc4", border_width=6.0, show_border=False
        )
        assert isinstance(pixmap, QPixmap)

    def test_with_pixmap_input(self):
        """Testa que create_masked_pixmap aceita QPixmap de entrada (avatar estático) com crop centralizado."""
        input_pixmap = QPixmap(200, 200)
        input_pixmap.fill(QColor(255, 0, 0))

        result = VideoProcessor.create_masked_pixmap(
            input_pixmap,
            100,
            100,
            "1:1 (Quadrado)",
            "#000000",
            border_width=4.0,
            show_border=True,
        )
        assert isinstance(result, QPixmap)
        assert result.width() == 100
        assert result.height() == 100

    def test_different_border_colors(self, sample_frame):
        """Valida que diversas cores hexadecimais de borda são aceitas sem erros."""
        qimage = VideoProcessor.process_frame(sample_frame, 100, 50, 50, 200, 200)
        colors = ["#ff0000", "#00ff00", "#0000ff", "#ffffff"]
        for color in colors:
            pixmap = VideoProcessor.create_masked_pixmap(
                qimage, 200, 200, "Circulo", color, border_width=8.0, show_border=True
            )
            assert isinstance(pixmap, QPixmap)

    def test_default_border_width(self, sample_frame):
        """Verifica que a função funciona usando apenas os valores padrão de border_width e show_border."""
        qimage = VideoProcessor.process_frame(sample_frame, 100, 50, 50, 200, 200)
        pixmap = VideoProcessor.create_masked_pixmap(
            qimage, 200, 200, "Circulo", "#4d6fc4"
        )
        assert isinstance(pixmap, QPixmap)

    def test_has_transparent_background(self, sample_frame):
        """Confirma que o pixmap gerado possui canal alpha (fundo transparente), essencial para o widget flutuante."""
        qimage = VideoProcessor.process_frame(sample_frame, 100, 50, 50, 200, 200)
        pixmap = VideoProcessor.create_masked_pixmap(
            qimage, 200, 200, "Circulo", "#4d6fc4", border_width=6.0, show_border=True
        )
        assert pixmap.hasAlpha()

    def test_circle_mode_with_accent(self, sample_frame):
        """Testa a geração de máscara circular usando o nome correto com acento ('Círculo'), cobrindo o caminho real do código."""
        qimage = VideoProcessor.process_frame(sample_frame, 100, 50, 50, 200, 200)
        pixmap = VideoProcessor.create_masked_pixmap(
            qimage, 200, 200, "Círculo", "#4d6fc4", border_width=6.0, show_border=True
        )
        assert isinstance(pixmap, QPixmap)
        assert pixmap.width() == 200
        assert pixmap.height() == 200

    def test_none_input_does_not_crash(self):
        """create_masked_pixmap com None como imagem não deve crashar."""
        pixmap = VideoProcessor.create_masked_pixmap(
            None, 200, 200, "Círculo", "#4d6fc4"
        )
        assert isinstance(pixmap, QPixmap)

    def test_invalid_mode_falls_back_to_rounded_rect(self, sample_frame):
        """Modo inválido não deve crashar; deve cair no fallback de retângulo."""
        qimage = VideoProcessor.process_frame(sample_frame, 100, 50, 50, 200, 200)
        pixmap = VideoProcessor.create_masked_pixmap(
            qimage, 200, 200, "Hexágono", "#4d6fc4"
        )
        assert isinstance(pixmap, QPixmap)
        assert pixmap.width() == 200


class TestProcessAvatar:
    def test_returns_none_for_none_pixmap(self):
        """process_avatar com None retorna None."""
        result = VideoProcessor.process_avatar(None, 100, 50, 50, 200, 200)
        assert result is None

    def test_returns_none_for_null_pixmap(self):
        """process_avatar com QPixmap nulo retorna None."""
        result = VideoProcessor.process_avatar(QPixmap(), 100, 50, 50, 200, 200)
        assert result is None

    def test_returns_qimage_for_valid_pixmap(self):
        """Verifica que um QPixmap válido retorna um QImage."""
        pixmap = QPixmap(400, 300)
        pixmap.fill(QColor(100, 150, 200))
        result = VideoProcessor.process_avatar(pixmap, 100, 50, 50, 200, 200)
        assert isinstance(result, QImage)

    def test_returns_correct_dimensions_no_zoom(self):
        """Sem zoom, a imagem deve ter as dimensões do target."""
        pixmap = QPixmap(400, 300)
        pixmap.fill(QColor(100, 150, 200))
        result = VideoProcessor.process_avatar(pixmap, 100, 50, 50, 200, 150)
        assert result.width() == 200
        assert result.height() == 150

    def test_zoom_2x_returns_qimage(self):
        """Zoom 2x retorna um QImage válido."""
        pixmap = QPixmap(400, 300)
        pixmap.fill(QColor(100, 150, 200))
        result = VideoProcessor.process_avatar(pixmap, 200, 50, 50, 200, 200)
        assert isinstance(result, QImage)
        assert result.width() == 200
        assert result.height() == 200

    def test_zoom_max(self):
        """Zoom máximo (500) não causa crash."""
        pixmap = QPixmap(400, 300)
        pixmap.fill(QColor(100, 150, 200))
        result = VideoProcessor.process_avatar(pixmap, 500, 50, 50, 200, 200)
        assert isinstance(result, QImage)

    def test_pan_center(self):
        """Pan centralizado (50/50) com zoom funciona."""
        pixmap = QPixmap(400, 300)
        pixmap.fill(QColor(100, 150, 200))
        result = VideoProcessor.process_avatar(pixmap, 200, 50, 50, 200, 200)
        assert isinstance(result, QImage)

    def test_pan_extreme_left(self):
        """Pan horizontal no extremo esquerdo (0) com zoom."""
        pixmap = QPixmap(400, 300)
        pixmap.fill(QColor(100, 150, 200))
        result = VideoProcessor.process_avatar(pixmap, 200, 0, 50, 200, 200)
        assert isinstance(result, QImage)

    def test_pan_extreme_right(self):
        """Pan horizontal no extremo direito (100) com zoom."""
        pixmap = QPixmap(400, 300)
        pixmap.fill(QColor(100, 150, 200))
        result = VideoProcessor.process_avatar(pixmap, 200, 100, 50, 200, 200)
        assert isinstance(result, QImage)

    def test_pan_extreme_top(self):
        """Pan vertical no extremo superior (0) com zoom."""
        pixmap = QPixmap(400, 300)
        pixmap.fill(QColor(100, 150, 200))
        result = VideoProcessor.process_avatar(pixmap, 200, 50, 0, 200, 200)
        assert isinstance(result, QImage)

    def test_pan_extreme_bottom(self):
        """Pan vertical no extremo inferior (100) com zoom."""
        pixmap = QPixmap(400, 300)
        pixmap.fill(QColor(100, 150, 200))
        result = VideoProcessor.process_avatar(pixmap, 200, 50, 100, 200, 200)
        assert isinstance(result, QImage)

    def test_zero_target_width_returns_none(self):
        """target_w=0 retorna None."""
        pixmap = QPixmap(400, 300)
        pixmap.fill(QColor(100, 150, 200))
        result = VideoProcessor.process_avatar(pixmap, 200, 50, 50, 0, 200)
        assert result is None

    def test_zero_target_height_returns_none(self):
        """target_h=0 retorna None."""
        pixmap = QPixmap(400, 300)
        pixmap.fill(QColor(100, 150, 200))
        result = VideoProcessor.process_avatar(pixmap, 200, 50, 50, 200, 0)
        assert result is None

    def test_landscape_avatar_with_zoom(self):
        """Avatar em landscape (16:9) com zoom aplica crop corretamente."""
        pixmap = QPixmap(640, 360)
        pixmap.fill(QColor(50, 100, 150))
        result = VideoProcessor.process_avatar(pixmap, 200, 50, 50, 200, 200)
        assert isinstance(result, QImage)
        assert result.width() == 200
        assert result.height() == 200

    def test_portrait_avatar_with_zoom(self):
        """Avatar em portrait (9:16) com zoom aplica crop corretamente."""
        pixmap = QPixmap(360, 640)
        pixmap.fill(QColor(50, 100, 150))
        result = VideoProcessor.process_avatar(pixmap, 200, 50, 50, 200, 200)
        assert isinstance(result, QImage)
        assert result.width() == 200
        assert result.height() == 200

    def test_mirror_avatar_flips_horizontally(self):
        """Quando mirror=True, pixels brancos à esquerda do avatar passam para a direita."""
        img = QImage(100, 100, QImage.Format.Format_RGB32)
        img.fill(QColor(0, 0, 0))
        for y in range(100):
            for x in range(20):
                img.setPixelColor(x, y, QColor(255, 255, 255))
        pixmap = QPixmap.fromImage(img)

        normal = VideoProcessor.process_avatar(
            pixmap, 100, 50, 50, 100, 100, mirror=False
        )
        mirrored = VideoProcessor.process_avatar(
            pixmap, 100, 50, 50, 100, 100, mirror=True
        )
        assert normal is not None and mirrored is not None
        assert normal.pixelColor(5, 50).red() == 255
        assert normal.pixelColor(95, 50).red() == 0
        assert mirrored.pixelColor(95, 50).red() == 255
        assert mirrored.pixelColor(5, 50).red() == 0


class TestAppearanceEffects:
    def test_solid_gradient_shadow_glow_and_mute_badge(self, sample_frame):
        """Testa borda sólida, gradiente, sombra, glow de áudio, cantos e badge de mudo."""
        qimage = VideoProcessor.process_frame(sample_frame, 100, 50, 50, 200, 200)

        for style in ("Sólida", "Gradiente"):
            pix = VideoProcessor.create_masked_pixmap(
                qimage,
                200,
                200,
                "1:1 (Quadrado)",
                "#5B7CFA",
                border_width=6.0,
                show_border=True,
                corner_radius=0 if style == "Sólida" else 30,
                border_style=style,
                border_color_2="#EC4899",
                border_gradient_angle=90,
                drop_shadow=True,
                glow_color="#2ecc71" if style == "Sólida" else "",
                show_mute_badge=True,
            )
            assert isinstance(pix, QPixmap)
            assert pix.width() == 200 and pix.height() == 200

        # Também testa badge de mudo em modo Círculo
        circle_pix = VideoProcessor.create_masked_pixmap(
            qimage,
            200,
            200,
            "Círculo",
            "#2ecc71",
            border_width=6.0,
            show_border=True,
            drop_shadow=True,
            glow_color="#2ecc71",
            show_mute_badge=True,
        )
        assert isinstance(circle_pix, QPixmap)
        assert circle_pix.width() == 200

    def test_transparent_avatar_background_modes(self):
        """Fundo sólido, gradiente e imagem preenchem áreas transparentes do avatar."""
        # Avatar totalmente transparente
        transparent_img = QImage(100, 100, QImage.Format.Format_ARGB32)
        transparent_img.fill(Qt.GlobalColor.transparent)

        bg_pix = QPixmap(80, 80)
        bg_pix.fill(QColor(255, 0, 128))

        solid_out = VideoProcessor.create_masked_pixmap(
            transparent_img,
            100,
            100,
            "1:1 (Quadrado)",
            "#5B7CFA",
            show_border=False,
            bg_mode="Cor Sólida",
            bg_color="#102030",
        )
        center_solid = solid_out.toImage().pixelColor(50, 50)
        assert (center_solid.red(), center_solid.green(), center_solid.blue()) == (
            0x10,
            0x20,
            0x30,
        )

        grad_out = VideoProcessor.create_masked_pixmap(
            transparent_img,
            100,
            100,
            "1:1 (Quadrado)",
            "#5B7CFA",
            show_border=False,
            bg_mode="Gradiente",
            bg_color="#ff0000",
            bg_color_2="#0000ff",
        )
        assert grad_out.toImage().pixelColor(50, 50).alpha() == 255

        img_out = VideoProcessor.create_masked_pixmap(
            transparent_img,
            100,
            100,
            "1:1 (Quadrado)",
            "#5B7CFA",
            show_border=False,
            bg_mode="Imagem",
            bg_pixmap=bg_pix,
        )
        center_img = img_out.toImage().pixelColor(50, 50)
        assert center_img.red() == 255 and center_img.blue() == 128

    def test_audio_glow_and_shadow_never_shrink_or_bleed_inside(self):
        """reserve_effect_pad mantém tamanho idêntico em silêncio/fala e shadow/glow ficam fora da borda."""
        # Imagem opaca para testar consistência de tamanho entre silêncio e fala
        opaque = QImage(200, 200, QImage.Format.Format_RGB888)
        opaque.fill(QColor(10, 20, 30))

        silent = VideoProcessor.create_masked_pixmap(
            opaque,
            200,
            200,
            "Círculo",
            "#2d2d2d",
            border_width=6.0,
            show_border=True,
            glow_color="",
            reserve_effect_pad=True,
        ).toImage()
        speaking = VideoProcessor.create_masked_pixmap(
            opaque,
            200,
            200,
            "Círculo",
            "#2ecc71",
            border_width=6.0,
            show_border=True,
            glow_color="#2ecc71",
            reserve_effect_pad=True,
        ).toImage()

        # Encontra primeira coluna x com a cor interna do vídeo (10, 20, 30) na linha central
        def _first_inner_x(img: QImage) -> int:
            for x in range(img.width()):
                c = img.pixelColor(x, 100)
                if (c.red(), c.green(), c.blue()) == (10, 20, 30):
                    return x
            return -1

        assert _first_inner_x(silent) == _first_inner_x(speaking) > 0

        # Avatar transparente: sombra e glow nunca devem vazar para dentro da área transparente
        transparent = QImage(160, 160, QImage.Format.Format_ARGB32)
        transparent.fill(Qt.GlobalColor.transparent)
        out_trans = VideoProcessor.create_masked_pixmap(
            transparent,
            160,
            160,
            "Círculo",
            "#2ecc71",
            border_width=6.0,
            show_border=True,
            drop_shadow=True,
            glow_color="#2ecc71",
            reserve_effect_pad=True,
            bg_mode="Transparente",
        ).toImage()
        assert out_trans.pixelColor(80, 80).alpha() == 0
        # Mesmo logo por dentro da borda (sem anel interno de sombra/glow)
        assert out_trans.pixelColor(30, 80).alpha() == 0


class TestVideoAdjustments:
    def test_neutral_adjustments_are_noop(self):
        """Com valores padrão, retorna exatamente o mesmo array sem custo extra."""
        frame = np.full((60, 80, 3), (40, 100, 180), dtype=np.uint8)
        out = VideoProcessor.apply_video_adjustments(frame)
        assert out is frame

    def test_brightness_contrast_saturation_and_filters(self):
        """Valida brilho, contraste, saturação e todos os filtros (P&B, Quente, Frio, Vinheta)."""
        frame = np.full((60, 80, 3), (50, 110, 190), dtype=np.uint8)

        brighter = VideoProcessor.apply_video_adjustments(frame, brightness=30)
        assert int(brighter.mean()) > int(frame.mean())

        darker = VideoProcessor.apply_video_adjustments(frame, brightness=-30)
        assert int(darker.mean()) < int(frame.mean())

        bw = VideoProcessor.apply_video_adjustments(
            frame, video_filter="Preto e Branco"
        )
        assert bw[0, 0, 0] == bw[0, 0, 1] == bw[0, 0, 2]

        desat = VideoProcessor.apply_video_adjustments(frame, saturation=0)
        assert abs(int(desat[0, 0, 0]) - int(desat[0, 0, 2])) <= 2

        warm = VideoProcessor.apply_video_adjustments(frame, video_filter="Quente")
        assert int(warm[0, 0, 2]) >= int(frame[0, 0, 2])
        assert int(warm[0, 0, 0]) <= int(frame[0, 0, 0])

        cool = VideoProcessor.apply_video_adjustments(frame, video_filter="Frio")
        assert int(cool[0, 0, 0]) >= int(frame[0, 0, 0])
        assert int(cool[0, 0, 2]) <= int(frame[0, 0, 2])

        vig = VideoProcessor.apply_video_adjustments(frame, video_filter="Vinheta")
        # Centro deve ser mais claro que o canto
        assert float(vig[30, 40].mean()) > float(vig[0, 0].mean())

        # Integrado no process_frame
        qimg = VideoProcessor.process_frame(
            frame,
            100,
            50,
            50,
            80,
            60,
            brightness=10,
            contrast=115,
            saturation=120,
            video_filter="Vinheta",
        )
        assert isinstance(qimg, QImage)
        assert qimg.width() == 80 and qimg.height() == 60
