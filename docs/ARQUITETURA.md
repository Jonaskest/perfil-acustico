# Perfil Acústico — arquitetura técnica

Leitura assistida de imagens acústicas de poço, com reconstrução de lacunas, incerteza e triagem de trechos para revisão. Aplicativo nativo escrito em Go, sem navegador, sem servidor web e sem frameworks de interface.

> **Dados:** WAID — Well Acoustic Image Dataset, Petrobras, CC BY 4.0 (`github.com/petrobras/waid`).
> Os números de validação abaixo são os medidos com os CSVs oficiais do WAID (ver `docs/RESULTADOS_WAID.md`). Não são estimativas.

Versão atual do instalador: **3.0.3**.

---

## 1. Estrutura de pastas

```
presal/
├── core/                  Núcleo sem interface gráfica (testado de forma independente)
│   ├── dlis.go, csvimage.go, importers.go   Leitura de DLIS (RP66 v1), LAS, CSV e PNG
│   ├── well.go, dataset.go, cache.go        Modelo de poço, janelas e cache
│   ├── gaps.go                              Detecção de lacunas por tipo
│   ├── recon.go                             Métodos de reconstrução e teste cego
│   ├── texture.go                           Textura multiponto (4 realizações)
│   ├── nn.go                                CNN de correção residual, escrita em Go puro
│   ├── validate.go                          Validação leave-one-well-out
│   ├── scan.go                              Varredura do poço e fila de revisão
│   ├── laudo.go, report*.go, pdf.go         Laudo (JSON + PDF) e relatório
│   ├── live.go, watch.go                    Aquisição ao vivo (TCP localhost) e pasta observada
│   ├── render3d.go, colormap.go, charts.go  Visualização e paletas
│   └── *_test.go                            Testes do núcleo
├── cmd/
│   ├── perfilacustico/    Aplicativo (estado, desenho e eventos)
│   │   ├── main.go, main_other.go, main_x11.go   Pontos de entrada (Windows / Linux)
│   │   ├── shell.go, screens.go, modals.go      Casca, telas e diálogos
│   │   ├── view_*.go                            Uma visão por aba
│   │   ├── events.go, anim.go, theme.go         Eventos, animação e tokens visuais
│   │   └── live.go, simple.go                   Modo ao vivo e modo simples
│   ├── perfil-ia/         Linha de comando: info, validar, prova, laudo
│   ├── sonda/             Simulador de perfilagem (envia um poço para localhost:5025)
│   ├── inspect/           Lista a estrutura de um DLIS
│   └── instalador/        Instalador e desinstalador (mesmo código; o desinstalador usa `-tags uninstaller`)
├── internal/win/          Camada de plataforma
│   ├── api.go, api_x11.go, api_other.go         Janela, eventos e canvas por plataforma
│   ├── canvas.go, canvas_x11.go                 Desenho (GDI+ no Windows, cairo no Linux)
│   ├── fonts/             Nunito (embutida no executável; licença OFL 1.1 incluída)
│   └── clip_*.go, square.go, types.go           Área de transferência e primitivas
├── modelo/                Pesos da CNN treinada com os 5 poços do WAID e resultado da validação (JSON)
├── docs/                  Resultados WAID, mapa do backend e exemplo de laudo
├── exemplos/              Scripts Python de exemplo (integração com outros modelos)
├── testdata/              Dados de teste (ver nota de licença na seção 5.2)
├── assets/                Ícone e logo
└── tools/                 build.sh (gera o pacote Windows) e mkres.py (recurso de ícone e versão)
```

A separação importante é esta: **`core/` não importa nada de interface.** Quem decide como mostrar é `cmd/perfilacustico` e `internal/win`. Isso permite testar os métodos sem abrir janela.

---

## 2. Compilar e rodar

### Requisitos

- Go 1.24 ou superior. O `go.mod` não tem dependências externas (ver seção 5).
- Windows: nada além do Go. Python 3 só é necessário para `tools/mkres.py`, que embute ícone e versão no `.exe`.
- Linux: Go 1.24, GCC e as bibliotecas de desenvolvimento de X11, cairo e FreeType. O binário gerado exige glibc 2.34 ou superior (Ubuntu 22.04+, Debian 12+, Fedora 35+).

### Windows

No PowerShell:

```powershell
$env:GOOS = "windows"
go build -ldflags="-H=windowsgui" -o PerfilAcustico.exe ./cmd/perfilacustico
```

Sem o recurso `.syso`, o executável funciona, mas sem ícone. Para gerar o pacote completo (com instalador, rede treinada e licenças), use `tools/build.sh` em um ambiente com shell POSIX (Git Bash ou WSL). O script tem um caminho fixo para a licença do Go (`/usr/local/go/LICENSE`), que precisa ser ajustado em outra máquina.

### Linux

```sh
sudo apt install build-essential libx11-dev libcairo2-dev libfreetype-dev   # Debian/Ubuntu
CGO_ENABLED=1 go build -tags x11 -o perfilacustico ./cmd/perfilacustico
./perfilacustico
```

A tag `x11` é obrigatória: o arquivo `main_x11.go` só compila com `linux && x11`.

### Testes e linha de comando

```sh
go test ./...                              # núcleo, instalador e telas
go run ./cmd/inspect arquivo.dlis          # estrutura de um DLIS
go run ./cmd/perfil-ia info arquivo.csv    # diagnóstico de um poço
```

Para conferir a interface sem monitor no Linux: `PERFIL_DEMO=/pasta xvfb-run ./perfilacustico`.

---

## 3. Métodos implementados

### 3.1 Reconstrução de lacunas (`core/recon.go`)

Cinco métodos calculados sobre a mesma janela. Pixels medidos nunca são alterados (há um teste para isso).

| Método | Índice | Descrição |
|---|---|---|
| Textura multiponto | `MTexture` | Estrutura guiada pela direcional + textura, 4 realizações (`Realizations = 4`). Inspirado em Hurley & Zhang (2011). A realização 1 é a apresentada. |
| Direcional | `MDirectional` | Interpolação ao longo da direção de menor contraste. Segue as camadas. |
| Difusão de Laplace | `MDiffusion` | Solução iterativa (SOR) com borda azimutal circular. Usada como preenchimento inicial. |
| Baixo posto | `MLowRank` | Completamento de matriz por SVD truncada randomizada. |
| CNN residual | `MNeural` | Ver 3.2. |

O método de referência do desafio é a **interpolação linear** (`LinearBaseline`). Todos os métodos são comparados contra ela.

### 3.2 CNN de correção (`core/nn.go`, `modelo/modelo-cnn.json`)

- Rede totalmente convolucional, escrita em Go puro, sem biblioteca de deep learning.
- Entrada: a janela pré-preenchida pela direcional e a máscara da lacuna.
- Saída: uma **correção somada** à direcional. A rede não gera a imagem do zero.
- 6 camadas convolucionais 3×3 dilatadas (dilatações 1, 2, 4, 8, 4, 1), largura oculta 12, borda circular no azimute.
- Treino com Adam e perda L1 calculada **só nos pixels escondidos**. Pixels sem dado confiável não entram no gradiente.
- Gradiente verificado por diferenças finitas (`TestCNNGradient`).
- O modelo treinado com os 5 poços do WAID vai em `modelo/`, e o instalador o copia para a pasta de dados na primeira execução.

**Resultado real:** a CNN empata com o método direcional. Ela aprendeu pouca correção além dele. Ver seção 4.

### 3.3 Teste cego e validação (`core/recon.go`, `core/validate.go`)

- **Teste cego (`BlindTest`):** esconde pixels medidos, reconstrói e compara com o valor real. Padrões: setor vertical, faixa horizontal, manchas e o formato das lacunas reais do poço (`HideRealGaps`).
- **Métricas:** MAE, RMSE, PSNR, SSIM na região escondida e nitidez relativa à real.
- **Validação entre poços (`RunValidation`):** em cada rodada, a rede é treinada em 4 poços e testada no 5º, que não viu no treino.

### 3.4 Incerteza (`core/recon.go`, `core/colormap.go`)

- Para cada pixel: desvio-padrão entre as 4 realizações da textura, somado à metade da divergência entre os três métodos estruturais (máximo menos mínimo).
- O resultado é um mapa de incerteza com escala fixa, pintado de cor neutra a vinho.
- A incerteza **informa onde a reconstrução é menos firme**. Ela não substitui o teste cego para dizer quanto erra.

### 3.5 Varredura e fila de revisão (`core/scan.go`, `core/gaps.go`)

- **Detecção de lacunas (`DetectGaps`):** classifica cada pixel por tipo (linha repetida, eco ausente, falha de aquisição). Um pixel só é marcado como lacuna se atingir o piso de amplitude (`FloorPct`, padrão 5%) e a área mínima (`MinArea`, padrão 12).
- **Varredura (`Scan`):** procura setores escuros e trechos planares atípicos ao longo do poço. Cada achado recebe tipo, severidade, escore e um texto de orientação que **não afirma interpretação geológica**.
- **Limite conhecido:** os limiares foram calibrados em rocha ígnea fraturada (Chile). Os carbonatos do pré-sal precisam de recalibração com perfis da bacia.

---

## 4. Resultados reais (WAID, 5 poços)

Medidos com `perfil-ia validar` sobre os 5 poços do WAID, cada um testado com a rede treinada nos outros 4 (versão 3.0.1).

| Método | Erro médio (MAE) | Ganho sobre a linear |
|---|---|---|
| Interpolação linear (referência) | 2,49% | — |
| Direcional | 2,30% | +7,9% |
| CNN residual | 2,30% | +7,7% |
| Textura multiponto | 2,58% | −3,6% |

- A CNN supera a linear em **5 de 5** poços nunca vistos no treino.
- O ganho é **modesto (cerca de 8%)** e vem quase todo do método direcional.
- No formato das lacunas reais do WAID, a **linear ainda é melhor** (1,92% contra 2,08% da CNN). É o próximo alvo.
- A textura multiponto é mais nítida visualmente, mas erra mais por pixel. Serve para visualização, não para medir erro.
- São 5 poços de um único reservatório. Não há validação para outros reservatórios.

---

## 5. Dependências e licenças

### 5.1 Dependências Go

O `go.mod` declara só o módulo e a versão da linguagem. **Não há `require` nem `go.sum`.** O código usa apenas a biblioteca padrão.

### 5.2 Itens que precisam de atribuição ou inclusão

| Item | Onde está | Licença | Ação |
|---|---|---|---|
| **WAID** (dados) | `modelo/*.json` foi treinado com ele; testes e docs o citam | CC BY 4.0 | **Citar** no README e no laudo (`Dados: WAID / Petrobras, CC BY 4.0`). Os pesos da CNN são derivados do dataset, então a citação vale para eles também. |
| **Nunito** (fonte embutida) | `internal/win/fonts/` | SIL Open Font License 1.1 | Manter `LICENCA-NUNITO.txt` junto da fonte e no pacote. |
| **Go toolchain** | só no build | BSD-3-Clause | Incluído no pacote como `LICENCA-GO.txt`. Não é redistribuído no código-fonte. |
| **`testdata/gfz.dlis` e `gfz-*.json`** | `testdata/` | Não verificada | Recomenda-se **não versionar** no repositório público até confirmar a licença dos dados de exemplo. |
| **Bibliotecas do sistema (Linux)** | Ligação dinâmica, não vendorizadas | X11 (MIT), cairo (LGPL/MPL), FreeType (FTL/GPLv2) | Não redistribuídas. |
| **Win32 / GDI+** | API do Windows | Fornecida pelo sistema | Não redistribuída. |

### 5.3 Referências (só citação, sem código copiado)

- Hurley, N. & Zhang, T. (2011). *Method to generate full-bore images using borehole images and multipoint statistics.* SPE Reservoir Evaluation & Engineering, 14, 204–214.
- Patente US10113411B2 (SLB), reconstrução separada de estrutura e textura. Citada como referência de método, não como implementação de patente.
- Petrobras/GeoSlicer (`github.com/petrobras/GeoSlicer`), citado como trabalho relacionado.

---

## 6. Limites conhecidos

- Os limiares da varredura são de rocha ígnea. Carbonatos exigem recalibração.
- O mergulho depende do diâmetro do poço e da referência azimutal do arquivo. Não há correção de desvio do poço.
- A validação cobre um único reservatório.
