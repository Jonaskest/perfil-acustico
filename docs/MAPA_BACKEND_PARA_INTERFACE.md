# Perfil Acústico 3.0: mapa do backend para quem vai desenhar a interface

> **Para que serve este documento:** é a fonte de verdade para fazer a parte visual. Diz o que o motor já faz, o que ele devolve (campos, arquivos e textos fixos), quais telas existem hoje e o que ainda falta.
> Desafio 07 · UFS / Hack IA++ 2026 · Demo Day: sexta, 27/11, 16h · versão do motor: 3.0.0

---

## 0. Em um minuto

- **O produto:** o usuário arrasta o arquivo do poço e, em poucos minutos, recebe um **laudo** com um semáforo e três respostas: *dá para confiar?*, *onde olhar?* e *o que refazer?*.
- **O motor:** todo escrito em Go, sem servidor, sem Python e sem internet (a internet só serve para baixar o WAID). Roda no Windows e no Linux.
- **Dois jeitos de usar o motor:**
  1. pelo **aplicativo nativo** que já existe, com o modo simples e o modo especialista;
  2. pela **linha de comando `perfil-ia`**, que grava arquivos (PDF, PNG, CSV e **JSON**).
  Uma interface nova pode ler esses arquivos sem tocar no motor.
- **Regra de ouro do visual:** o dado **medido nunca é alterado**. Tudo o que foi estimado aparece separado, marcado e com a incerteza ao lado.
- **Só dados reais.** Os poços são o exemplo N1 (arquivo DLIS público) e os 5 poços do pré-sal do WAID (Petrobras). Não existe poço fictício na interface.

---

## 1. O que está pronto

Legenda: ✅ pronto e testado aqui · 🟡 pronto, mas ainda não testado com os 5 poços do WAID (aqui não tem internet) · ⬜ não feito

| Área | O que faz | Status |
|---|---|---|
| Leitura | WAID CSV (`;`, vírgula decimal, `-9999` = vazio, partes `_AMP00…` juntadas sozinhas), DLIS, LAS, JSON, PNG/JPG | ✅ formato do WAID testado em escala real (228 mil linhas lidas em 6 s; reabrir pelo cache leva 0,16 s) |
| Download do WAID | Baixa os 5 poços (~1,1 GB) do GitHub da Petrobras, retomando se cair, com 3 downloads ao mesmo tempo | 🟡 |
| Lacunas reais | Mapa de lacunas do poço inteiro, número de regiões e % de cobertura | ✅ |
| Varredura | 9 tipos de trecho atípico, cada um ligado a um dos 4 critérios do desafio | ✅ |
| Reconstrução | Direcional, textura multiponto, rede neural (CNN), difusão, baixo posto, média suave e modelo externo plugável | ✅ |
| Incerteza | Mapa por pixel e alerta de "reconstrução pouco confiável" | ✅ |
| Restaurar o poço inteiro | Salva no computador, sem alterar o arquivo original | ✅ (poço grande inteiro em ~9 s) |
| Validação | Deixa um poço fora do treino por rodada; MAE, RMSE, PSNR e SSIM contra a interpolação linear | ✅ com 1 poço · 🟡 com os 5 do WAID |
| **Laudo automático** | Veredito, onde olhar, o que refazer; PDF, PNG, CSV e **JSON** | ✅ N1 em ~0,6–2 s · poço grande em ~52 s |
| Lote | Vários poços → um laudo para cada + CSV comparando todos | ✅ |
| Pasta vigiada | Cada poço novo salvo na pasta vira laudo sozinho | ✅ |
| Tempo real | Recebe a perfilagem linha a linha (porta local 5025, ou acompanhando um arquivo que cresce) | ✅ com o simulador `sonda` e `perfil-ia simular` |
| 3D | Parede do poço em 3D, inclusive com a câmera dentro do poço | ✅ |
| Relatório técnico | PDF completo, gerado só quando o usuário pede | ✅ |
| API HTTP local (para interface web) | Endpoint que devolve o laudo | ⬜ hoje a integração é por arquivos e JSON (ver seção 3) |
| Curvas básicas do WAID (caliper etc.) | Cruzar com a imagem | ⬜ (ambição) |
| Banco de dados | Guardar o resultado dos laudos | ⬜ (ambição; opcional) |
| Segmentação de feições com rótulos | Fraturas, vugs, breakouts | ⬜ o WAID não tem rótulos |

---

## 2. Arquitetura

```
                ┌──────────────────────────── core (Go) ────────────────────────────┐
 arquivo do  →  │ leitura → lacunas → varredura → reconstrução + incerteza → veredito │ → laudo.pdf
 poço           │                (cache binário do poço, modelo da CNN salvo)       │   laudo.json
 (ou ao vivo)   └───────────────────────────────────────────────────────────────────┘   visao-geral.png
                         ▲                         ▲                                    onde-olhar.csv
                         │                         │
              app nativo perfilacustico     linha de comando perfil-ia
              (modo simples + especialista)  (laudo, vigiar, reconstruir, validar…)
```

**Pastas que o motor usa:**

| O quê | Onde |
|---|---|
| Laudos e relatórios | `Documentos/PerfilAcustico/<poço>_laudo_<data>_<hora>/` |
| Configurações, cache, modelo, histórico | Windows: `%AppData%\PerfilAcustico\` · Linux: `~/.config/PerfilAcustico/` |
| Poços do WAID baixados | `<pasta de config>/WAID/dataset/img/*_AMP*.csv` |
| Restaurações salvas | `<pasta de config>/restauracoes/<assinatura>.gob` |
| Modelo da rede neural | `<pasta de config>/modelo-cnn.json` |
| Histórico de laudos (até 200) | `<pasta de config>/laudos.json` |
| Pasta vigiada | `<pasta>/laudos/` e o estado em `<pasta>/.vigia.json` |

---

## 3. Como uma interface nova conversa com o motor

Há três caminhos, do mais simples ao mais trabalhoso:

**A. Reaproveitar o app nativo** (já pronto). O visual novo vira um ajuste de layout, cores e textos nas telas existentes (arquivos `cmd/perfilacustico/simple.go`, `theme.go` e `view_*.go`).

**B. Interface separada que lê arquivos** (funciona hoje, sem programar backend). A interface chama o comando abaixo e lê o JSON que sai na tela, ou o arquivo `laudo.json` gravado na pasta do laudo:

```
perfil-ia laudo -json poço.csv
```

Para lote, basta passar vários arquivos ou uma pasta: sai um JSON por poço e um CSV de resumo.

**C. API HTTP local** (⬜ não feita). Por exemplo, `POST /laudo` devolvendo o mesmo JSON. Se a interface final for web, isso pode ser feito em cerca de 1 dia, com o servidor ouvindo só o próprio computador (localhost), como já acontece no tempo real.

> Recomendação até sexta: **A** ou **B**. As duas usam exatamente o mesmo contrato da seção 4.

---

## 4. Contrato de dados

### 4.1 `laudo.json` (o principal; versão 1)

Exemplo real gerado agora a partir do poço N1 (ele vai anexo como `laudo-exemplo.json`):

```json
{
  "versao": 1,
  "poco": "N1",
  "arquivo": "testdata/gfz.dlis",
  "gerado_em": "2026-11-25T12:34:15-03:00",
  "segundos": 0.58,
  "topo_m": 7,
  "base_m": 86.95,
  "linhas": 15990,
  "colunas": 180,
  "nivel": 1,
  "cor": "amarelo",
  "veredito": "Aprovada com ressalvas",
  "frase": "98,4% do poço com dado confiável. Usar com atenção: 5 trecho(s) para o geólogo conferir.",
  "motivos": ["3 item(ns) de severidade alta na varredura"],
  "confiavel_pct": 98.36,
  "regioes_lacuna": 188,
  "restaurado_pct": 100,
  "metodo": "Direcional",
  "incerteza_media_pct": 0.48,
  "itens_varredura": 55,
  "itens_severidade_alta": 3,
  "onde_olhar": [
    {
      "topo_m": 7.0, "base_m": 10.0,
      "tipo": 1, "tipo_nome": "Sinal fraco",
      "criterio": "Possível artefato de aquisição",
      "severidade": 3,
      "motivo": "Amplitude média 0.14 contra mediana do poço 0.56, em 3.0 m contínuos.",
      "azimute_graus": -1, "mergulho_graus": -1,
      "orientacao": "Grande parte do intervalo tem amplitude muito baixa. ... Conferir com cáliper e tempo de trânsito."
    }
  ],
  "refazer": [
    { "topo_m": 2657.39, "base_m": 2658.38, "sem_dado_pct": 28 }
  ],
  "arquivos": {
    "pdf": ".../laudo.pdf",
    "visao_geral_png": ".../visao-geral.png",
    "onde_olhar_csv": ".../onde-olhar.csv"
  }
}
```

O item de `refazer` acima é só para mostrar o formato. No N1 essa lista vem vazia.

| Campo | Tipo | Como mostrar |
|---|---|---|
| `nivel` / `cor` | 0 verde · 1 amarelo · 2 vermelho | Semáforo e barra lateral colorida |
| `veredito` | texto curto | Título grande |
| `frase` | texto | Subtítulo, logo abaixo do veredito |
| `motivos` | lista de textos | "Por quê": as regras que dispararam (seção 6) |
| `confiavel_pct` | 0–100 | Número grande ("98,4%") + barra |
| `regioes_lacuna`, `restaurado_pct`, `metodo`, `incerteza_media_pct`, `base_m − topo_m` | números e texto | Ficha técnica do cartão 1 |
| `onde_olhar[]` | até 5 itens, ordenados por profundidade | Cartão 2: ponto com a cor da severidade + "7,0–10,0 m · Sinal fraco" + critério e motivo |
| `orientacao` | texto | Tooltip ou "saiba mais" de cada item |
| `azimute_graus`, `mergulho_graus` | número; −1 = não se aplica | Só mostrar quando for ≥ 0 |
| `refazer[]` | trechos de 1 m | Cartão 3. Lista vazia = "Nada a refazer" com ✓ verde |
| `arquivos` | caminhos | Botões "Abrir laudo (PDF)", "Pasta", imagem da visão geral |

> Os números chegam com ponto decimal no JSON. Na tela, formatar em português: **98,4%**, **7,0–10,0 m**.

### 4.2 `visao-geral.png`

Imagem vertical do poço inteiro com duas faixas, **medido** e **restaurado**, mais marcas laterais na altura dos itens. Use na coluna "Poço inteiro" da tela do laudo. Ao clicar numa profundidade, a interface pode abrir o modo especialista naquele ponto.

### 4.3 `onde-olhar.csv` (planilha para Excel)

Usa `;` como separador e vírgula decimal, com BOM UTF-8 para abrir certo no Excel.

```
tipo;topo_m;base_m;item;criterio;severidade;motivo
refazer?;2657,39;2658,38;;possível artefato de aquisição;alta;28% sem dado confiável
olhar;7,00;10,00;Sinal fraco;Possível artefato de aquisição;Alta;Amplitude média 0.14 ...
```

A planilha traz **todos** os trechos a refazer e **todos** os itens da varredura (o JSON traz só os 5 principais).

### 4.4 `resumo_laudos_<data>.csv` (quando há vários poços)

```
poco;veredito;topo_m;base_m;confiavel_pct;regioes_lacuna;trechos_refazer;metros_refazer;itens_alta;incerteza_media_pct;laudo_pdf
```

Serve para uma tela "comparar poços": tabela ou cartões lado a lado, ordenados pelo pior veredito.

### 4.5 `laudos.json` (histórico, até 200)

```
Source, Name, Level, Title, Sentence, Reliable (0–1), Redo (qtde), Look (qtde), PDF, Dir, When, Auto
```

`Auto: true` indica que o laudo foi gerado pela pasta vigiada. Este é o arquivo por trás da lista "Laudos recentes" da tela inicial.

### 4.6 Saídas do modo especialista e da CLI (para telas avançadas)

| Comando | Arquivos |
|---|---|
| `perfil-ia reconstruir -de 2700 -ate 2702 poço` | `medido`, `reconstruido_textura`, `reconstruido_rede`, `reconstruido_direcional`, `incerteza` e máscara (CSV + PNG) |
| `perfil-ia pranchas poço` | Visão geral (PNG) + pranchas A4 em PDF com 4 faixas (medido · restaurado com contorno ciano · incerteza azul→vermelho · lacunas) + imagem restaurada no formato do WAID + lista de pixels estimados (CSV) |
| `perfil-ia validar -completa pasta` | Tabela por método × padrão de lacuna: MAE, RMSE, PSNR, SSIM, nitidez |
| `perfil-ia varrer poço` | CSV com todos os trechos atípicos |
| `perfil-ia lacunas poço` | CSV com as regiões de lacuna real |
| `perfil-ia exportar` | Janelas + máscaras em `.npy`, para treinar em PyTorch |

---

## 5. Vocabulário fixo (use exatamente estes textos)

### 5.1 Veredito

| `nivel` | Texto | Cor |
|---|---|---|
| 0 | Perfilagem aprovada | verde `#4FB37E` |
| 1 | Aprovada com ressalvas | âmbar `#E0A458` |
| 2 | Refazer trechos | vermelho `#E5534B` |

### 5.2 Severidade dos itens

| `severidade` | Texto | Cor |
|---|---|---|
| 1 | baixa | cinza `#7F8B96` |
| 2 | média | âmbar `#E0A458` |
| 3 | alta | vermelho `#E5534B` |

### 5.3 Tipos de trecho atípico → critério do desafio

| `tipo` | Nome | Critério |
|---|---|---|
| 0 | Lacuna no arquivo | Possível artefato de aquisição |
| 1 | Sinal fraco | Possível artefato de aquisição |
| 2 | Setor escuro contínuo | Possível artefato de aquisição |
| 3 | Setores opostos (≈180°) | Feição geológica |
| 4 | Linhas repetidas | Possível artefato de aquisição |
| 5 | Feição planar | Feição geológica |
| 6 | Textura atípica | Textura ou padrão incomum |
| 7 | Ferramenta descentralizada | Possível artefato de aquisição |
| 8 | Reconstrução pouco confiável | Reconstrução pouco confiável |

Os 4 critérios do desafio são: **Textura ou padrão incomum · Feição geológica · Reconstrução pouco confiável · Possível artefato de aquisição**.

> Para o visual: "Feição geológica" é sempre **candidata**. O texto de `orientacao` foi escrito para orientar o especialista sem afirmar a interpretação. Não troque por "fratura encontrada".

### 5.4 Etapas do laudo (tela "Gerando")

1. Ler o arquivo
2. Achar as lacunas reais
3. Varrer os trechos atípicos
4. Restaurar as lacunas com a IA
5. Decidir o veredito
6. Gravar o laudo em PDF

O motor informa a etapa (0–5) e o andamento dentro dela (0–1). Isso basta para uma barra de progresso com a lista de etapas.

### 5.5 Métodos de reconstrução

| Método | O que faz (em uma linha) |
|---|---|
| Textura multiponto | Continua a estrutura e copia padrões reais do próprio intervalo; preserva a aparência da rocha |
| Direcional | Segue a direção em que a rocha varia menos; preserva planos inclinados |
| Difusão circular | Propaga os valores da borda, respeitando que 0° e 360° são vizinhos |
| Baixo posto (SVD) | Usa a estrutura repetida do intervalo (acamamento, textura) |
| Rede neural (CNN) | Rede treinada em poços reais que corrige a direcional; sem modelo treinado, repete a direcional |
| Média suave | Mediana dos três métodos suaves: menor erro por pixel, mas sem textura |
| Modelo externo | Qualquer IA da equipe, pelo protocolo `comando entrada.csv mascara.csv saida.csv` |
| Interpolação linear | Só na validação, como linha de base ("interpolação simples" do guia) |

### 5.6 Padrões de lacuna da validação

Setor vertical (≈36°) · Faixa horizontal (≈5% das linhas) · Manchas espalhadas · Formato de lacuna real do poço

---

## 6. Regras do veredito (fixas, escritas no próprio laudo)

- **Trecho a refazer:** janela de 1 m com mais de 25% sem dado confiável.
- **Vermelho (Refazer trechos)**, se *qualquer uma* das condições valer:
  - 2 m ou mais somando os trechos a refazer;
  - menos de 90% do poço com dado confiável.
- **Amarelo (Aprovada com ressalvas)**, se *qualquer uma* das condições valer:
  - existe algum trecho a refazer;
  - menos de 97% do poço com dado confiável;
  - algum item de severidade alta;
  - incerteza média da reconstrução acima de 6%.
- **Verde (Perfilagem aprovada):** nenhuma das condições acima.

Na tela, sempre: *"Triagem automática com regras fixas; a decisão final é do especialista."*

---

## 7. Identidade visual atual (tokens)

Tema escuro, acento cobre/âmbar (lembra a paleta de perfilagem). Fonte: **Inter**.

| Token | Hex | Uso |
|---|---|---|
| fundo | `#0E1115` | Janela |
| superfície | `#14181E` | Cartões |
| elevado | `#1B2028` | Botões, campos |
| hover | `#222832` | Destaque ao passar o mouse |
| linha / linha 2 | `#232932` / `#2F3742` | Bordas |
| texto / texto 2 | `#E7EAEE` / `#B3BCC6` | Texto principal / secundário |
| apagado / fraco | `#7B8591` / `#545D68` | Legendas |
| acento | `#E0A458` (hover `#EDB86E`) | Botão principal, números de etapa |
| marca | `#4CC3D9` | Contorno do que foi restaurado |
| bom | `#4FB37E` | Verde, ✓ |

**Paletas da imagem do poço:**
- **Cobre** (padrão de perfilagem): `#120A04 → #5C2E0E → #A86220 → #DEAA54 → #FCEEC4`
- **Tons de cinza**
- **Alto contraste:** azul → turquesa → amarelo → creme

**Escala da incerteza:** `#F6F4F0` (baixa) → `#F0C896` → `#D66E3C` → `#8C1E3C` (alta). Satura em 12% de divergência.

**Regra visual:** pixel restaurado = contorno ciano (`#4CC3D9`) ou faixa separada "restaurado". Nunca misture medido e estimado sem marcar.

---

## 8. Telas que existem hoje (referência para o redesenho)

### Modo simples (o padrão ao abrir)

1. **Início**
   - Título "Laudo de imagem de poço em minutos".
   - Área tracejada "Arraste o poço aqui", com os botões **Escolher arquivo…** e **Escolher pasta (lote)…**.
   - **Laudos recentes**: veredito, data, % confiável e botão "Abrir laudo".
   - **Poços para testar**: botão "Baixar" os 5 do WAID.
   - **Automático · pasta vigiada**: escolher a pasta; quando ativa, mostra que está vigiando.
   - **Como funciona**, em 3 passos: Arraste → O programa analisa → Receba o laudo.
   - Cabeçalho: logo, trilha (Início › Laudo), "Último laudo: N1 ›", **Modo especialista**, ⚙ e ?.
2. **Gerando:** as 6 etapas, com a atual destacada e uma barra de progresso. Em lote, mostra "poço 2 de 5".
3. **Laudo**
   - Faixa do veredito: semáforo + título + frase, e os botões **Abrir laudo (PDF)**, **Pasta** e **Novo laudo**.
   - Três cartões: **1 Dá para confiar?** · **2 Onde olhar** · **3 O que refazer**.
   - Coluna direita: visão geral do poço inteiro (medido · restaurado), clicável.
   - Rodapé: "Por que: …" e **Ver detalhes (especialista)**.

### Modo especialista (8 abas, na ordem do guia do desafio)

1. **Galeria:** poço de exemplo, os 5 do WAID e recentes, com miniatura, profundidade, tamanho e lacunas.
2. **Poço:** esquema da perfuração, mapa de lacunas do poço inteiro e maiores lacunas. Clique marca a profundidade; duplo clique abre na aba Imagem.
3. **Imagem:** medido × restaurado × incerteza lado a lado, escolha do método, restaurar o poço inteiro, exportar.
4. **Trechos atípicos:** lista da varredura, filtro por critério e revisão (aceitar/descartar).
5. **Validação:** treino da CNN, um poço fora do treino por rodada, tabela e gráficos de erro.
6. **Análise:** gráficos estruturais (mergulho, azimute, roseta).
7. **3D:** parede do poço, com girar, zoom e câmera dentro do poço.
8. **Relatório:** gera o PDF técnico completo sob demanda.

Extras: **ao vivo** (recebe a perfilagem em tempo real) e **configurações** (paleta, contraste, pasta do WAID, permitir outras máquinas no ao vivo — desligado por padrão, com aviso).

---

## 9. Estados que a interface precisa prever

| Situação | O que mostrar |
|---|---|
| Nenhum laudo ainda | Tela inicial + "Como funciona" + "Poços para testar" |
| Arquivo inválido ou sem imagem | Mensagem curta com o nome do arquivo; continua na tela inicial |
| Gerando | Etapas + progresso. Poço grande leva ~1 min: mostrar que está andando |
| Lote | "Poço X de N"; no fim, resumo com o pior veredito primeiro + link do CSV |
| Pasta vigiada ativa | Selo "Vigiando <pasta>"; cada laudo novo entra no histórico marcado como automático |
| Sem rede neural treinada | O método "Rede neural" repete a direcional; o laudo informa o método realmente usado em `metodo` |
| Lista vazia em "O que refazer" | ✓ verde "Nada a refazer" + explicação de que as lacunas foram preenchidas e entram na incerteza |
| Sem internet no download do WAID | Erro claro; o download retoma de onde parou depois |
| Linux | Não há arrastar e soltar; usar os botões |

---

## 10. Números reais (para não prometer mais do que temos)

- **Laudo do N1:** "Aprovada com ressalvas", 98,4% confiável, 3 itens de severidade alta, PDF de 8 páginas, de 0,6 a 2 s.
- **Poço no tamanho do WAID** (arquivo de teste de formato que **eu gerei**; não é dado real): ~1.160 m, laudo em 52 s; leitura em 6 s e 0,16 s pelo cache.
- **Erro da reconstrução** (MAE) com um único poço, separando treino e teste por profundidade (comparação fraca):

  | Método | MAE |
  |---|---|
  | Linear | 6,44% |
  | Direcional | 6,15% |
  | CNN | 6,16% |
  | Textura | 6,82% |

  No SSIM, a linear fica levemente melhor. **A CNN empata com a direcional.** O ganho real só vai aparecer na validação com os 5 poços do WAID.
- **Desempenho da interface:** desenhar a tela leva ~6–9 ms e a rolagem ~7 ms; o 3D com zoom fica em 22–42 ms por quadro.

---

## 11. O que falta (por prioridade, até sexta)

1. 🟡 **Rodar com os 5 poços do WAID** num computador com internet: `perfil-ia baixar-waid`, depois `perfil-ia laudo <pasta WAID>` e `perfil-ia validar -completa <pasta WAID>`. Guardar os prints e o CSV para o pitch.
2. ⬜ **Aplicar o novo visual** (o formato que vocês vão mandar) seguindo as seções 4 a 9.
3. ⬜ Crédito no laudo e no slide: "Dados: WAID / Petrobras, CC BY 4.0".
4. Pequenos ajustes já conhecidos: em "Onde olhar", os motivos longos são cortados sem reticências.
5. Depois do Demo Day: API HTTP local, curvas básicas do WAID (caliper), banco opcional e segmentação com rótulos.

---

## 12. Comandos úteis para quem está desenhando

```bash
# gerar um laudo real e o JSON para prototipar a tela
perfil-ia laudo -json poço.dlis > laudo.json

# lote (um laudo por poço + resumo CSV)
perfil-ia laudo -saida laudos/ pasta_com_pocos/

# pasta vigiada pelo terminal
perfil-ia vigiar /dados/perfilagens

# simular uma perfilagem ao vivo sobre um poço real (com falha simulada)
perfil-ia simular -falha mista -velocidade 30 tatu22_AMP00.csv

# abrir o app direto no modo especialista
perfilacustico --especialista
```
