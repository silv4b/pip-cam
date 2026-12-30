<!-- markdownlint-disable MD033 MD045 -->

# PiP Cam

![License](https://img.shields.io/github/license/silv4b/pip-cam)
![Release](https://img.shields.io/github/v/release/silv4b/pip-cam)
![Tests](https://img.shields.io/badge/tests-260%20passing-brightgreen)
![Coverage](https://img.shields.io/badge/coverage-91%25-brightgreen)
![Windows](https://img.shields.io/badge/Windows-0078D6?style=flat&logo=windows&logoColor=white)
![Python](https://img.shields.io/badge/Python-3.10+-3776AB?style=flat&logo=python&logoColor=white)
![PyQt6](https://img.shields.io/badge/PyQt6-41BEF5?style=flat&logo=qt&logoColor=white)

<p align="center"><img src="assets/pipcam_icon.png" width="70"></p>

PiP Cam é um widget de câmera flutuante inteligente desenvolvido com **Python 3.10+** e **PyQt6**. Provides a highly customizable, always-on-top webcam overlay designed for content creators, streamers, and presenters who need a persistent picture-in-picture feed during screen sharing or live broadcasts.

## Visão Geral

PiP Cam resolve um problema comum para streamers e apresentadores: necessidade de uma visão persistente de webcam enquanto usam software de captura de tela que não suporta nativamente picture-in-picture. O aplicativo cria uma janela flutuante sem borda e sempre visível que permanece sobre outras aplicações, com processamento de vídeo em tempo real, mascaramento de formas geométricas e feedback visual reativo ao áudio.

O aplicativo opera em dois modos:

1. **Modo Configuração (Launcher)**: Uma interface de configuração para selecionar câmeras, ajustar parâmetros e iniciar widgets
2. **Modo Widget**: A sobreposição de câmera flutuante com controles interativos

## Screenshots

<p align="center">
  <img src="assets/screenshots/camera-sidebar-expandida.png" alt="Câmera e Enquadramento (Studio Dark)" width="820">
</p>

| Aparência e Avatar | Sidebar Recolhida |
|:------------------:|:-----------------:|
| ![Aparência e Avatar](assets/screenshots/aparencia-avatar.png) | ![Sidebar Recolhida](assets/screenshots/camera-sidebar-recolhida.png) |

| Microfone e Sinalizador | Comportamento do Widget |
|:-----------------------:|:-----------------------:|
| ![Microfone e Sinalizador](assets/screenshots/audio-microfone.png) | ![Comportamento do Widget](assets/screenshots/sistema-comportamento.png) |

## Funcionalidades

### Formas Geométricas

- **Círculo**: Máscara circular com borda com anti-aliasing
- **Quadrado (1:1)**: Retângulo com cantos arredondados em proporção 1:1
- **Retângulo (4:3)**: Proporção clássica 4:3 com cantos arredondados
- **Widescreen (16:9)**: Proporção panorâmica 16:9 com cantos arredondados
- **Vertical (9:16)**: Proporção vertical 9:16 ideal para shorts/reels

### Interface Studio Dark, Aparência e Pré-visualização Viva

- Design escuro moderno com barra lateral recolhível, ícones vetoriais SVG, switches animados, sliders com hover fluido, rolagem inercial suave e diálogos de aviso/confirmação estilizados (`ModernMessageDialog`)
- **Presets de estilo em 1 clique** (*Reunião*, *Streamer*, *Discord* e *Minimalista*)
- **Borda customizável:** estilos *Sólida* e *Gradiente* (2 cores + ângulo 0°–360°), além de cores configuráveis (*Cor em Silêncio* / *Cor ao Falar*) e *Brilho externo ao falar (Glow)* no modo *Sinalizador de Áudio*
- **Overlay e efeitos:** *Cantos Arredondados* (`0–60px`), *Sombra projetada*, *Opacidade do Widget* (`30–100%`), *Opacidade no Click-Through* (`20–100%`) e *Badge visual de microfone mudo*
- Pré-visualização interativa em escala real (limitada ao espaço disponível do palco) com barra de controles flutuante responsiva (ativada ao passar o mouse sobre o widget live) e seletor rápido de avatar
- Redefinição animada do enquadramento (Zoom, Alinhamento Y e X retornando suavemente ao padrão) e reset de fábrica com reinício automático do aplicativo
- Cross-fade 100% opaco ao alternar entre Câmera e Avatar e fade-in/fade-out ao iniciar e encerrar o widget
- Opção configurável para ocultar ou manter o Launcher aberto ao iniciar o widget em modo câmera única

### Ajustes de Imagem e Fundo Virtual da Webcam

- **Ajustes rápidos em tempo real (OpenCV):** sliders de *Brilho*, *Contraste*, *Saturação* e filtros (*Natural*, *Preto e Branco*, *Quente*, *Frio* e *Vinheta*) com botão de redefinição
- **Fundo Virtual da Webcam:** substitui ou desfoca o fundo real da câmera nos modos *Desfoque (Blur)*, *Cor Sólida*, *Gradiente* e *Imagem personalizada*
  - **IA leve offline (sem tela verde):** segmentação em tempo real via `onnxruntime` usando o modelo embarcado `assets/models/selfie_segmentation.onnx` (*OpenCV Zoo PP-HumanSeg*, com suavização temporal e fallback automático para `cv2.dnn`)
  - **Chroma Key (HSV):** remoção por cor configurável (verde/azul ou cor customizada) com controle de tolerância

### Performance e Usabilidade

- Captura de vídeo assíncrona em thread dedicada (`CameraWorker`) com descarte de frames sob pressão, reconexão automática e retomada instantânea Avatar → Câmera
- Análise de áudio compartilhada (`SharedAudioManager`) com VU meter animado em 60 FPS e marcador de Noise Gate
- Encaixe magnético nas bordas do monitor e opção **Manter dentro da tela** (respeitando a barra de tarefas ao mover, redimensionar ou trocar de formato, com deslize suave e suporte a múltiplos monitores/coordenadas negativas)
- Modo **Click-Through** (`Alt + L`) para deixar cliques passarem através do widget
- Atalhos globais customizáveis via diálogo próprio usando `RegisterHotKey` nativo do Windows (com fallback automático em outras plataformas)
- Logs rotativos salvos em `%APPDATA%/PiP_Cam/logs/pipcam.log`

### Suporte Multi-Câmera

- Inicie múltiplas instâncias independentes de widget de diferentes câmeras simultaneamente
- Cada widget mantém seu próprio estado (posição, tamanho, zoom, formato)
- Navegue pelas câmeras disponíveis com atalhos globais

### Biblioteca e Modo Avatar

- Alterna entre feed de câmera ao vivo e fotos de perfil estáticas da sua biblioteca (PNG, JPG, JPEG e WebP), com importação múltipla e suporte a arrastar-e-soltar
- Configuração individual por avatar: nome, formato, tamanho base, zoom, pan X/Y, espelhamento horizontal e borda própria (ou herdando a aba *Aparência*)
- **Fundo para avatares transparentes (PNG/WebP):** modos *Transparente*, *Cor Sólida*, *Gradiente* e *Imagem*, configurável globalmente em *Aparência* ou individualmente por avatar
- Sincronização ao vivo opcional com o widget flutuante aberto e troca rápida pelo dropdown da pré-visualização

### Sistema de Memória Inteligente

- Armazenamento de configuração por câmera:
  - Nível de zoom (100%-500%)
  - Posição Pan X/Y (0-100%)
  - Tamanho do widget (pixels)
  - Posição da janela (coordenadas X, Y)
- Persistência de configurações globais:
  - Última câmera selecionada
  - Último formato usado
  - Cor da borda
  - Modo da borda
  - Caminho do avatar
  - Dispositivo de microfone
  - Sensibilidade do microfone
  - Estado inicial de mute
  - Visibilidade da borda
  - Modo Slim (Toolbar oculta)
  - Modo Multi-Câmeras
  - Minimizar para a bandeja (System Tray)

### Filtragem de Dispositivos

- Exclua câmeras ou microfones indesejados das listas de dispositivos
- Dispositivos filtrados são ocultados mas não desabilitados no nível do SO

### Modo Slim (Minimalista)

- Oculta controles da barra flutuante
- Opera o widget exclusivamente via atalhos globais

### System Tray (Bandeja do Sistema)

- Minimiza o Launcher para a bandeja ao iniciar a câmera ou fechar a janela com widgets ativos
- Menu de contexto com ações "Abrir Setup" e "Sair"
- Clique simples no ícone restaura a janela de configuração
- Opção "Minimizar para a bandeja" ativada por padrão

### Indicador de Áudio Reativo

- Círculo indicador ao lado do dropdown de microfone que acende em verde quando há captação de áudio, facilitando o ajuste da sensibilidade

## Arquitetura

O projeto segue uma arquitetura inspirada em MVC com separação clara entre lógica de negócio, componentes de UI e utilitários.

```text
pip-cam/
├── main.py                      # Ponto de entrada do aplicativo
├── pyproject.toml               # Metadados do projeto e dependências
├── inno-setup-action.iss        # Script para gerar instalador Windows
├── classes/
│   ├── core/                    # Camada de lógica de negócio
│   │   ├── avatar_manager.py    # Biblioteca de avatares, perfis individuais e importação de fundos
│   │   ├── background_processor.py # Fundo virtual da webcam (IA ONNX offline + Chroma Key)
│   │   ├── camera_worker.py     # Captura assíncrona de vídeo em QThread
│   │   ├── config_manager.py    # Singleton de configuração com I/O atômico e debounced
│   │   ├── device_manager.py    # Enumeração de câmera/microfone em passada única
│   │   ├── video_processor.py   # Processamento de frames, filtros, máscaras, efeitos e cross-fade
│   │   ├── audio_analyzer.py    # Análise de RMS em tempo real e pool compartilhado
│   │   └── hotkey_manager.py    # Atalhos globais (Win32 RegisterHotKey + fallback)
│   ├── views/                   # Widgets principais de UI
│   │   ├── launcher.py          # Janela de configuração (Studio Dark + preview vivo)
│   │   └── pip_widget.py        # Widget de câmera flutuante
│   ├── ui/                      # Componentes reutilizáveis de UI
│   │   ├── theme.py             # Tokens semânticos, QSS global e Dark Titlebar Win10/11
│   │   ├── icons.py             # Biblioteca de ícones vetoriais SVG HiDPI
│   │   ├── avatar_widgets.py    # Galeria responsiva de avatares com miniaturas e drag-and-drop
│   │   ├── modern_widgets.py    # Sliders, switches, VU meter, combos, diálogos e preview vivo
│   │   ├── floating_toolbar.py  # Botões responsivos de controle do overlay
│   │   ├── hotkey_dialog.py     # Gravador e editor de atalhos globais
│   │   ├── filter_dialogs.py    # Diálogos de filtragem de dispositivos
│   │   └── system_tray.py       # Ícone e menu da bandeja do sistema
│   └── shortcut_signals.py      # Definições de sinais PyQt
├── utils/
│   ├── functions.py             # Config atômica, caminhos de recursos, multi-monitor
│   └── logger.py                # Logging rotativo em arquivo com shutdown seguro
├── tests/                       # Suíte de testes automatizados
├── assets/                      # Ícones, screenshots e modelo ONNX de segmentação
│   └── models/
│       └── selfie_segmentation.onnx
└── docs/                        # Documentação adicional
```

Para detalhes de cada categoria de teste, consulte [docs/sobre-os-testes.md](docs/sobre-os-testes.md).

## Requisitos

- **Sistema Operacional**: Windows 10/11 (alvo principal), Linux/macOS
- **Python**: 3.10+ (conforme `requires-python` no `pyproject.toml`)
- **Dependências**: Ver `pyproject.toml`

### Dependências Python

```text
keyboard>=0.13.5                     # Fallback de hooks globais de teclado (Linux/macOS)
numpy>=2.2.6                         # Operações numéricas para áudio e vídeo
onnxruntime>=1.23.2                  # Inferência CPU offline para fundo virtual por IA
opencv-python>=4.13.0.92             # Captura de vídeo, filtros e Chroma Key
pygrabber>=0.2; sys_platform=='win32'# Enumeração de dispositivos DirectShow (Windows)
pyqt6>=6.11.0                        # Bindings Qt6 para GUI e renderização SVG
sounddevice>=0.5.5                   # Stream de entrada de áudio
```

### Dependências de Desenvolvimento

```text
pytest>=9.0.3            # Framework de testes
pytest-qt>=4.5.0         # Integração de testes com PyQt6
pytest-cov>=7.1.0        # Relatório de cobertura de testes
pytest-mock>=3.15.1      # Mocks para testes
coverage>=7.13.5         # Ferramenta de cobertura independente
poethepoet>=0.44.0       # Task runner (poethepoet)
pyinstaller>=6.19.0      # Geração de executáveis Windows
ruff>=0.16.6             # Linter e formatador de código
```

## Atalhos Globais

Os atalhos padrão abaixo podem ser **personalizados ou desativados** diretamente na interface (*Atalhos Globais* na barra lateral) e funcionam em todo o sistema, mesmo quando o aplicativo não está em foco.

| Atalho    | Ação                                                                 |
|:--------- | -------------------------------------------------------------------- |
| `Alt + S` | Alternar visibilidade do widget (fade in/out)                        |
| `Alt + C` | Navegar pelas câmeras disponíveis                                    |
| `Alt + M` | Alternar mute do microfone                                           |
| `Alt + A` | Alternar modo avatar (câmera ↔ foto de perfil com cross-fade)        |
| `Alt + F` | Navegar pelas formas geométricas (Círculo → 1:1 → 4:3 → 16:9 → 9:16) |
| `Alt + D` | Alternar modo da borda (Cor Sólida ↔ Reativo ao Áudio)               |
| `Alt + B` | Exibir/Ocultar borda                                                 |
| `Alt + L` | Alternar modo Click-Through (cliques atravessam o widget)            |
| `Alt + +` | Aumentar tamanho do widget (+20px)                                   |
| `Alt + -` | Diminuir tamanho do widget (-20px)                                   |
| `Esc`     | Fechar widget e retornar ao launcher                                 |

## Instalação

### Usando [uv](https://github.com/astral-sh/uv)

> Caso não tenha o uv em sua máquina, link para instalação [aqui](https://docs.astral.sh/uv/getting-started/installation/).

```bash
# Clone o repositório
git clone https://github.com/silv4b/pip-cam.git
cd pip-cam

# Instale as dependências
uv sync

# Execute o aplicativo
uv run main.py
```

### Instalação via PowerShell One-liner (versão portátil)

Copie e cole o comando abaixo no PowerShell:

```powershell
irm https://raw.githubusercontent.com/silv4b/pip-cam/main/install.ps1 | iex
```

### Hotkeys Globais no Linux

Os atalhos globais de teclado requerem permissão de acesso ao dispositivo de input. No Linux, há duas maneiras:

**Método 1 - Adicionar ao grupo input (Recomendado):**

```bash
# Adicione seu usuário ao grupo input
sudo usermod -aG input $USER

# Faça logout e login para aplicar
# (ou reinicie o computador)
```

**Método 2 - Regra udev (Alternativa):**

Crie o arquivo `/etc/udev/rules.d/99-pipcam-input.rules`:

```bash
sudo nano /etc/udev/rules.d/99-pipcam-input.rules
```

Adicione:

```rules
KERNEL=="event*", GROUP="input", MODE="0660"
```

Recarregue as regras:

```bash
sudo udevadm control --reload-rules
sudo udevadm trigger
```

> **Nota**: Sem essa permissão, os atalhos globais não funcionarão. Você poderá controlar o widget apenas via clique na barra de ferramentas.

## Compilação a partir do Código Fonte

### Build de Desenvolvimento

```bash
uv run poe build
```

> Para gerar a versão portátil (`dist/PipCamPortable.exe`), use `uv run poe build-portable`.

Isso executa o PyInstaller com as seguintes opções:

- Saída em arquivo único (`--onefile`)
- Modo windowed (sem console, `--windowed`)
- Ícone customizado (`assets/pipcam_icon.ico`)
- Agrupa diretórios `classes/`, `utils/` e `assets/`

Saída: `dist/pipcamwin.exe`

### Instalador Windows (Inno Setup)

O projeto inclui `inno-setup-action.iss` para criar um instalador Windows. Abra o arquivo no Inno Setup Compiler para gerar `PipCamSetup.exe`.

## Configuração

### Local de Armazenamento

As configurações do projeto são salvas em:  `%APPDATA%/PiP_Cam/` no Windows.

### Estrutura do Arquivo de Configuração (`pip_config.json`)

```json
{
    "border_color": "#4d6fc4", // default color
    "border_mode": "Cor Sólida", // default mode
    "last_mode": "Círculo", // default shape
    "last_camera_name": "USB Camera", // default camera
    "use_avatar": false, // default avatar
    "avatar_path": "",
    "multi_cam_mode": false,
    "hide_toolbar": false,
    "minimize_to_tray": true,
    "show_border": true,
    "starts_muted": false,
    "ignored_cameras": [],
    "ignored_mics": [],
    "mic_device": -1,
    "audio_sensitivity": 2.0,
    "audio_threshold": 0.01,
    "USB Camera_Círculo": {
        "size": 300,
        "zoom": 100,
        "pan_x": 50,
        "pan_y": 50,
        "x": 960,
        "y": 540
    }
}
```

### Migração Automática

O aplicativo migra automaticamente arquivos de configuração legados de:

- `pip_config.json` local → `%APPDATA%/PiP_Cam/`
- Diretório `avatar/` local → `%APPDATA%/PiP_Cam/avatars/`

## Uso

1. **Inicie o aplicativo**: Execute `main.py` ou `pipcamwin.exe`
2. **Configure no Launcher**:
   - Selecione uma câmera no dropdown
   - Escolha o formato geométrico (Círculo, 1:1, 4:3, 16:9 ou 9:16)
   - Ajuste a largura inicial (120-2000px)
   - Defina o nível de zoom (1.0x-5.0x)
   - Configure o alinhamento Pan (eixos X e Y)
   - Escolha o comportamento da borda (Cor Sólida ou Reativo ao Áudio)
   - Ajuste a sensibilidade do áudio para o modo reativo
   - Defina se o áudio deve iniciar mutado ou se a borda ficará oculta
   - Opcionalmente selecione uma imagem de avatar
   - Habilite o modo Multi-Câmera para múltiplas instâncias
   - Habilite o modo Slim para ocultar a toolbar
3. **Clique em "Iniciar Câmera"** para criar o widget flutuante
4. **Posicione e redimensione** o widget arrastando
5. **Use os atalhos globais** para controlar todos os widgets abertos simultaneamente

## Licença

Este projeto está sob a Licença MIT. Veja o arquivo [LICENSE](LICENSE) para detalhes.

## Aviso

O último release do GitHub [v2.0.0](https://github.com/silv4b/pip-cam/releases/tag/v2.0.0) pode estar atrás do código fonte. O projeto está em desenvolvimento ativo, e funcionalidades ou correções de bugs presentes no branch principal podem não estar refletidas no release publicado. Para a versão mais atualizada, compile a partir do código fonte seguindo as instruções acima.
