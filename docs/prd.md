<!-- markdownlint-disable MD060 MD036 -->

# PRD — PiP Cam

**Product Requirements Document**

| | |
|---|---|
| **Produto** | PiP Cam |
| **Versão atual** | v1.2.3.1-alpha |
| **Data** | 10/09/2026 |
| **Status** | Desenvolvimento ativo |
| **Plataformas** | Windows 10/11 (alvo principal), Linux, macOS |

---

## 1. Visão Geral do Produto

O PiP Cam é um **widget de câmera flutuante (Picture-in-Picture)** para desktop, leve e altamente customizável, desenvolvido em Python 3.10+ e PyQt6. Ele cria uma **janela transparente, sem borda e sempre no topo** que exibe o feed de uma webcam com máscaras geométricas (círculo, quadrado 1:1, retângulo 4:3), borda reativa a áudio e controles globais de teclado.

O produto é voltado para criadores de conteúdo, streamers e apresentadores que precisam manter uma imagem de câmera persistente durante transmissões, gravações ou compartilhamento de tela.

---

## 2. Contexto e Problema

Streamers e apresentadores frequentemente precisam sobrepor a webcam sobre o conteúdo compartilhado (slides, gameplay, código). Ferramentas de captura e conferência nem sempre oferecem suporte nativo a picture-in-picture flexível, e as soluções existentes são pesadas, pouco customizáveis ou difíceis de operar durante uma apresentação ao vivo.

O PiP Cam resolve isso com um overlay leve, sempre visível, controlável por atalhos globais — sem interromper o fluxo da apresentação.

---

## 3. Público-Alvo e Personas

| Persona | Necessidade |
|---|---|
| **Streamer** | Sobrepor a webcam com borda reativa a áudio (estilo "Modo Discord") durante lives. |
| **Apresentador / Professor** | Manter o rosto visível sobre slides durante gravações e aulas. |
| **Criador de conteúdo** | Alternar rapidamente entre câmera, formato e avatar sem sair da tela. |
| **Usuário multi-câmera** | Exibir várias câmeras simultaneamente com estados independentes. |

---

## 4. Objetivos e Métricas de Sucesso

### Objetivos

1. Fornecer um overlay de webcam sempre no topo, leve e fluido.
2. Permitir controle total via atalhos globais, sem perder o foco da aplicação ativa.
3. Lembrar as preferências do usuário por câmera, eliminando reconfiguração manual.
4. Manter alta qualidade e confiabilidade (testes automatizados e cobertura).

### Métricas de Sucesso

- Latência de renderização percebida baixa (update de frame ~30 ms).
- Cobertura de código mensurada ≥ 90% (atualmente 92%, 163 testes).
- Nenhum crash em operações comuns (trocar câmera, redimensionar, alternar avatar).
- Usuário consegue configurar e iniciar o widget em menos de 1 minuto.

---

## 5. Escopo

### No escopo

- Launcher de configuração (janela de setup).
- Widget flutuante transparente sempre no topo.
- Máscaras geométricas e borda reativa a áudio.
- Multi-câmera, modo avatar, filtragem de dispositivos.
- Atalhos globais, floating toolbar, system tray.
- Persistência e migração de configurações.

### Fora de escopo (não-objetivos)

- Gravação de vídeo/áudio.
- Streaming integrado (broadcast).
- Efeitos de pós-processamento avançados (chroma key, filtros faciais).
- Edição ou composição de múltiplas fontes em uma cena.
- Versões mobile/web.

---

## 6. Requisitos Funcionais

### RF-1 — Launcher (janela de configuração)

- O usuário pode selecionar a câmera em um dropdown populado com os dispositivos disponíveis.
- O usuário escolhe o formato geométrico (Círculo, Quadrado 1:1, Retângulo 4:3).
- O usuário ajusta largura inicial (100–2000 px), zoom (1.0x–5.0x) e pan (X/Y de 0–100%).
- O usuário escolhe o comportamento da borda: **Cor Sólida** ou **Sinalizador de Áudio** (reativo).
- O usuário seleciona o microfone e a sensibilidade do áudio.
- O usuário define estados iniciais: iniciar mutado e ocultar borda.
- O botão "Iniciar Câmera" cria o widget flutuante e minimiza o Launcher para a bandeja.

### RF-2 — Widget flutuante

- Janela frameless, transparente e sempre no topo.
- Exibe o feed da câmera em tempo real com máscara aplicada.
- Pode ser arrastado e redimensionado pelo usuário.
- Fecha ao pressionar `Esc`, retornando ao Launcher.

### RF-3 — Formas geométricas

- **Círculo**: máscara circular com borda e anti-aliasing.
- **Quadrado (1:1)**: retângulo com cantos arredondados em proporção 1:1.
- **Retângulo (4:3)**: proporção 4:3 com cantos arredondados.

### RF-4 — Modo borda reativa a áudio ("Modo Discord")

- A borda reage ao nível de áudio captado (RMS), mudando de aparência conforme o som.
- A sensibilidade é configurável e afeta o limiar de reação.

### RF-5 — Multi-câmera

- Permite iniciar múltiplas instâncias independentes de widget, cada uma com câmera e estado próprios (posição, tamanho, zoom, formato).
- Atalhos globais navegam entre as câmeras disponíveis.

### RF-6 — Modo Avatar

- Alterna entre feed de câmera ao vivo e imagem estática de perfil.
- Aceita PNG, JPG e JPEG; a imagem é cortada ao centro para preencher o widget.
- Suporta zoom e pan na imagem de avatar.

### RF-7 — Atalhos globais

- Funcionam em todo o sistema, mesmo sem foco no aplicativo, usando o modificador `Alt`.

| Atalho | Ação |
|---|---|
| `Alt + S` | Alternar visibilidade do widget |
| `Alt + C` | Navegar pelas câmeras |
| `Alt + M` | Alternar mute do microfone |
| `Alt + A` | Alternar modo avatar |
| `Alt + F` | Navegar entre formas geométricas |
| `Alt + D` | Alternar modo da borda |
| `Alt + B` | Exibir/ocultar borda |
| `Alt + +` | Aumentar tamanho (+20 px) |
| `Alt + -` | Diminuir tamanho (−20 px) |
| `Esc` | Fechar widget e retornar ao Launcher |

### RF-8 — Floating toolbar

- Barra de controles flutuante sobre o widget com botões para: fechar, redimensionar (+/−), alternar câmera, microfone, avatar, formato e modo de borda.

### RF-9 — Modo Slim

- Oculta a floating toolbar; o widget é operado exclusivamente por atalhos globais.

### RF-10 — System tray (bandeja do sistema)

- Minimiza o Launcher para a bandeja ao iniciar a câmera ou fechar com widgets ativos.
- Menu de contexto com "Abrir Setup" e "Sair".
- Clique simples no ícone restaura a janela.
- Opção "Minimizar para a bandeja" ativada por padrão.

### RF-11 — Indicador de áudio reativo

- Círculo indicador ao lado do dropdown de microfone acende em verde quando há captação de áudio, auxiliando o ajuste de sensibilidade.

### RF-12 — Filtragem de dispositivos

- Permite excluir câmeras e microfones indesejados das listas (ocultados, não desabilitados no SO).

### RF-13 — Memória inteligente (persistência)

- Configuração por câmera: zoom, pan X/Y, tamanho do widget e posição da janela.
- Configurações globais: última câmera, último formato, cor/modo da borda, caminho do avatar, dispositivo e sensibilidade do microfone, estado de mute, visibilidade da borda, modo Slim, multi-câmera e minimizar para a bandeja.
- Armazenamento em `%APPDATA%/PiP_Cam/pip_config.json` (Windows).

### RF-14 — Migração automática

- Migra automaticamente configs legados de `pip_config.json` local e o diretório `avatar/` local para `%APPDATA%/PiP_Cam/`.

---

## 7. Requisitos Não Funcionais

| ID | Categoria | Requisito |
|---|---|---|
| RNF-1 | Performance | Atualização de frame ~30 ms; arrastar a janela não deve causar lag perceptível. |
| RNF-2 | Compatibilidade | Windows 10/11 (alvo principal); Linux e macOS suportados. Python ≥ 3.10. |
| RNF-3 | Confiabilidade | Suíte de testes automatizados (163 testes) com cobertura mensurada ≥ 90%. |
| RNF-4 | Usabilidade | Configuração e inicialização do widget em menos de 1 minuto, sem documentação. |
| RNF-5 | Recursos | Uso de memória por widget enxuto (alvo ~5–10 MB, sem webview). |
| RNF-6 | Distribuição | Executável único (`pipcamwin.exe` via PyInstaller) e instalador Inno Setup. |
| RNF-7 | Manutenibilidade | Separação clara entre lógica de negócio, UI e utilitários (arquitetura inspirada em MVC). |
| RNF-8 | Qualidade de código | Lint via ruff; commits seguem convenção semantic release. |

---

## 8. Critérios de Aceite

1. O Launcher lista câmeras/microfones reais do sistema e inicia o widget com a câmera selecionada.
2. O widget aparece sempre no topo, sem borda de janela, e o feed é renderizado com a máscara escolhida.
3. Todos os atalhos globais executam a ação descrita mesmo com outra aplicação em foco.
4. Trocar de câmera, formato, avatar e modo de borda reflete imediatamente no widget sem reiniciar.
5. Fechar o Launcher com widgets ativos (e a opção marcada) minimiza para a bandeja; o ícone restaura a janela.
6. As preferências persistem entre sessões e por câmera.
7. Configs legados são migrados automaticamente no primeiro boot.
8. A suíte de testes passa integralmente e a cobertura permanece ≥ 90%.

---

## 9. Riscos e Dependências

- **Captura de câmera cross-platform**: APIs de enumeração variam (DirectShow no Windows, OpenCV em Linux); risco de incompatibilidade de dispositivos.
- **Hotkeys globais**: exigem permissões especiais no Linux (grupo `input` ou regra udev).
- **Latência de renderização**: `cap.read()` bloqueante na thread principal pode causar lag ao interagir com a janela.
- **Dependências de hardware**: comportamento varia conforme driver/câmera disponível.

---

## 10. Futuro (fora do escopo atual)

- Gravação e composição de cenas.
- Presets de máscaras customizadas.
- Perfis de configuração por cenário (live, aula, reunião).
- Atualização automática do executável.
