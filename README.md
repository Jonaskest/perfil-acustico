# Perfil Acústico — Leitura Assistida de Imagens Acústicas de Poços do Pré-Sal

![Go](https://img.shields.io/badge/Core-Go%201.24%2B%20(Zero%20Dependencies)-00ADD8?logo=go&logoColor=white)
![Python](https://img.shields.io/badge/Data%20Tools-Python%203-3776AB?logo=python&logoColor=white)
![Platform](https://img.shields.io/badge/Platform-Windows%20%7C%20Linux-18202B)
![Data License](https://img.shields.io/badge/Dados%20WAID-CC%20BY%204.0-E0A458)
![Status](https://img.shields.io/badge/Source%20Code-Private%20(Available%20on%20Request)-555)

Aplicativo desktop nativo (**Windows e Linux**) para controle de qualidade, reconstrução transparente de lacunas, mapa de incerteza e triagem explicável de **imagens acústicas de poços de petróleo do pré-sal**.

Desenvolvido originalmente pela equipe **Dust Code** no **Hack IA++ 2026** (SEBRAE Startups & Rede Petrogás Sergipe — Desafio 03: *Geologia do Futuro*), o motor foi escrito integralmente em **Go puro** (sem dependências externas, sem navegador e sem servidor web), rodando **100% localmente** para preservar o sigilo operacional dos dados de poço.

> **Nota para recrutadores e avaliadores técnicos:** este repositório público reúne a documentação técnica completa, capturas reais, resultados de validação e o utilitário Python de extração da base WAID. O código-fonte principal em Go é mantido em repositório privado; **acesso para avaliação técnica ou demonstração ao vivo pode ser solicitado via `contato.dustcode@gmail.com`**.

---

## O Problema

Perfis de imagem acústica funcionam como "fotos 360°" da parede interna de um poço de petróleo (profundidade × azimute de 0° a 360°), com centenas de metros por poço. Na rotina de geólogos e petrofísicos:

- Falhas de sinal e perda de contato da ferramenta geram **lacunas** e **artefatos** na imagem;
- A triagem manual metro a metro é lenta e custosa;
- Preencher lacunas automaticamente **sem mostrar a incerteza** gera risco operacional: o especialista pode interpretar como fratura real algo que foi apenas estimado.

> **Regra de ouro do produto:** o dado **medido nunca é alterado**. Tudo o que é estimado aparece separado, marcado com contorno ciano e acompanhado do mapa de incerteza. A interpretação final permanece sempre com o especialista.

---

## Capturas Reais do Aplicativo (Base WAID · Pré-Sal)

### 1. Laudo Automático com Semáforo (`TATU-22` · Rede Neural CNN)
O usuário arrasta o arquivo do poço e recebe um laudo respondendo três perguntas: **Dá para confiar?**, **Onde olhar?** e **O que refazer?**

![Laudo real TATU-22 com Rede Neural CNN](docs/assets/laudo-tatu22-cnn.png)

### 2. Reconstrução Transparente + Mapa de Incerteza (`BOTOROSA-47`)
Três trilhas lado a lado: **Medido** (intacto) · **Reconstruído** (contorno ciano) · **Mapa de incerteza** pixel a pixel + fila de revisão.

![Reconstrução real do poço BOTOROSA-47](docs/assets/reconstrucao-botorosa47.png)

### 3. Contraste de Vereditos no Pré-Sal (`COALA-88` vs. `ANTILOPE-25`)
Mesmo com alta cobertura global (`99,44%`), o motor identifica perda concentrada (`4,0 m` críticos no `ANTILOPE-25`) e alerta para revisão/nova perfilagem:

| Poço `COALA-88` — Perfilagem Aprovada | Poço `ANTILOPE-25` — Refazer Trechos |
| :---: | :---: |
| ![Laudo COALA-88 aprovado](docs/assets/laudo-coala88-aprovado.png) | ![Laudo ANTILOPE-25 reprovado](docs/assets/laudo-antilope25-refazer.png) |

---

## Arquitetura e Destaques Técnicos

- **Go puro com zero dependências externas:** utiliza apenas a biblioteca padrão do Go (sem frameworks externos).
- **Interface nativa:** renderização direta em **Win32/GDI+** no Windows e **X11/Cairo/FreeType** no Linux, com fonte **Nunito** embutida (SIL OFL 1.1).
- **Desacoplamento total:** o núcleo (`core/`) não importa nada de interface gráfica, permitindo testes automatizados e uso via CLI (`perfil-ia`).
- **5 métodos de reconstrução:** Textura multiponto (4 realizações), Direcional, Difusão de Laplace circular (0° e 360° contínuos), Baixo posto (SVD) e **CNN residual de 6 camadas dilatadas** escrita em Go puro (gradiente verificado por diferenças finitas).
- **Modos de operação:** Modo Simples (laudo automático em PDF/JSON/CSV), Modo Especialista (8 abas + parede do poço em 3D), processamento em lote, pasta vigiada e recepção ao vivo via TCP local.

Documentação técnica detalhada:
- [docs/ARQUITETURA.md](docs/ARQUITETURA.md) — estrutura de módulos, métodos de reconstrução, CNN, incerteza e decisões técnicas.
- [docs/MAPA_BACKEND_PARA_INTERFACE.md](docs/MAPA_BACKEND_PARA_INTERFACE.md) e [docs/laudo-exemplo.json](docs/laudo-exemplo.json) — contrato de dados e regras de veredito.

---

## Validação Real (Leave-One-Well-Out nos 5 Poços do WAID)

Todos os números abaixo foram medidos com `perfil-ia validar` sobre os **5 poços reais do pré-sal** da base **WAID / Petrobras** (`ANTILOPE-25`, `ANTILOPE-37`, `BOTOROSA-47`, `COALA-88` e `TATU-22` — total de `2.289 m` e `1,14 GB` em CSV), sempre treinando em 4 poços e testando no 5º poço inédito (*leave-one-well-out*, versão 3.0.1):

| Método | Erro médio (MAE) | Ganho sobre a interpolação linear |
| :--- | :---: | :---: |
| Interpolação linear (referência) | 2,49% | — |
| Direcional | 2,30% | **+7,9%** |
| **CNN residual (Go puro)** | **2,30%** | **+7,7%** |
| Textura multiponto | 2,58% | −3,6% |

### Limitações Conhecidas (Transparência Científica)
- A CNN supera a interpolação linear em **5 de 5 poços inéditos** (~8% de ganho), empatando com o método direcional no MAE geral.
- No formato específico das lacunas reais do WAID, a interpolação linear (`1,92%`) ainda supera a CNN (`2,08%`) — principal alvo de evolução futura.
- Os dados cobrem **5 poços de um único reservatório**; os resultados não devem ser generalizados para outros reservatórios sem nova validação.
- Os limiares da varredura automática de trechos atípicos precisam de recalibração específica para carbonatos do pré-sal.

---

## Utilitário Python Incluído (`scripts/extract_waid_images.py`)

Como amostra de código aberto deste portfólio, o script [scripts/extract_waid_images.py](scripts/extract_waid_images.py) lê os CSVs divididos da base WAID (formato numérico brasileiro `;` e vírgula decimal, `-9999` como lacuna), salva arrays `.npz` para carregamento rápido em ML e exporta imagens `.png` (visão geral e zoom 1:1) dos 5 poços usando apenas `numpy`, `pandas` e a biblioteca padrão do Python (`zlib`/`struct`):

```bash
git clone --depth 1 https://github.com/petrobras/waid.git waid
python scripts/extract_waid_images.py
```

---

## Licenças e Créditos

- **Código-fonte do aplicativo Perfil Acústico (repositório privado):** Todos os direitos reservados (*All Rights Reserved* — Copyright © 2026 Jonas / Dust Code).
- **Documentação e script `scripts/extract_waid_images.py` neste repositório:** disponibilizados para fins de portfólio e estudo (ver [LICENSE](LICENSE)).
- **Base de dados WAID (Petrobras):** *Wellbore Acoustic Image Database*, disponível em [github.com/petrobras/waid](https://github.com/petrobras/waid) sob licença **Creative Commons Attribution 4.0 International (CC BY 4.0)**. As capturas de tela em `docs/assets/` e as métricas reportadas derivam dessa base e mantêm a atribuição obrigatória.
- **Fonte Nunito:** embutida no executável sob licença **SIL Open Font License 1.1**.
- **Referências técnicas citadas:** Hurley & Zhang (2011, *SPE Reservoir Evaluation & Engineering*), Petrobras/GeoSlicer ([github.com/petrobras/GeoSlicer](https://github.com/petrobras/GeoSlicer)), Liu et al. (ECCV 2018), Gal & Ghahramani (ICML 2016) e Wang, Ma & Wu (2026).

---

## Contato

Desenvolvido por **Jonas** & Equipe **Dust Code**  
📧 `contato.dustcode@gmail.com`  
*(Acesso ao código-fonte privado ou demonstração ao vivo disponível sob solicitação para recrutadores e parceiros técnicos.)*
