# Do solavanco à linha

Cena de 3 atos para o pitch: mostra como um solavanco do ônibus vira uma linha em `ocorrencias`.
É um **replay**: o `replay.js` sai do pipeline de verdade do pré-dado (`backend/app/pre_dado`).
A cena só desenha o que o código decidiu.

## Abrir

- **Dentro do site:** é a terceira aba do site V1 ("Como nasce o dado"). Na pasta `V1_Site/site`, rode `python servir.py`.
- **Sozinha, para o pitch:** dê dois cliques em `index.html`. Para o mapa base aparecer, precisa de internet.

A aba é instalada por `instalar_aba.py`, que acrescenta quatro trechos em `template.html` e `olho_na_pista.html`.
Se o site for regerado (`build.py`) ou trocado por um zip novo, rode de novo: `python nascimento/instalar_aba.py`.

O site inteiro (com esta aba) é publicado no Vercel a partir de `V1_Site/site`: `vercel deploy --prod`.

## Controles

| Tecla | O que faz |
|---|---|
| `→` ou `Enter` | Pula para o fim do ato; se o ato já acabou, vai para o próximo |
| `←` | Recomeça o ato (no início do ato, volta para o anterior) |
| `espaço` | Pausa e continua |
| `1`, `2`, `3` | Vai direto para o ato |
| `0` | Toca o vídeo de abertura (qualquer tecla fecha e começa o ato 1) |

Abrir com `index.html#auto` passa os três atos sozinho (bom para gravar o vídeo do plano B).
No ato 3, passar o mouse sobre um ponto do mapa mostra o motivo daquela linha.

## Gerar de novo

Mudou o gabarito (`backend/data/sim/mundo_padrao.json`) ou uma regra do agente? Rode de novo:

```
cd backend
uv run python ../V1_Site/site/nascimento/gerar_replay.py
```

Opções: `--seed 3` (outro dia simulado) e `--viagens 12`.

## Quadros da câmera e vídeo de abertura (gerados por IA)

- `quadros/*.jpg`: 27 quadros da câmera frontal, **gerados por IA** no Higgsfield (GPT Image 2.5). Não são fotos.
  Os nomes são os de `backend/data/imagens/manifesto.json`. A cena mostra o quadro que o simulador "tirou" em cada ponto.
  O simulador sorteia entre os quadros do mesmo rótulo; a segunda leva (`_02`, `buraco_03/04`, `normal_04/05`) deu variedade.
- `videos/*.mp4`: clipes de 5 s da câmera frontal, **gerados por IA** (Seedance 2.5) a partir de um quadro, um por tipo de
  problema do mundo simulado. Na tela **Na rua**, ao abrir ou rever o trecho de uma anomalia, a câmera toca o clipe do
  quadro do agente (ou, sem ele, um do mesmo rótulo) e volta ao quadro analisado no fim. Índice em `videos/videos.js`.
  Para gerar: `node gerar_videos.mjs alagamento_01`.
- `quadros/caixas.js`: onde está o problema em cada quadro, **anotado à mão**. O detector de visão de hoje devolve só
  rótulo e confiança; a cena abre a caixa nessa posição quando o detector diz que viu aquele rótulo no quadro.
- `abertura.mp4`: clipe de 6 s do ônibus desviando do buraco, **gerado por IA** (Seedance 2.5) a partir do `buraco_01`.
  É só ilustração: nenhum dado da cena sai dele.
- Para gerar de novo um quadro: `node gerar_quadros.mjs buraco_01` (precisa do CLI `higgsfield` logado).

Para o detector de visão por modelo do backend usar os mesmos quadros, copie `quadros/*.jpg` para
`backend/data/imagens/` e troque o crédito no manifesto para "gerada por IA (Higgsfield, GPT Image 2.5)".

## Mapa

O fundo do mapa é da MapTiler, com a chave do time, como no resto do site. Sem chave não há fundo:
a rota e os pontos são desenhados sozinhos, sobre fundo escuro.

- **Dentro do site:** a cena pede a chave em `/api/config` (o `servir.py` e a função `api/config.js` do Vercel
  respondem com a variável `MAPTILER_API_KEY`).
- **Sozinha, com dois cliques:** crie o arquivo `config.local.js` nesta pasta (ele fica fora do git):

```js
window.MAPTILER_KEY = "sua-chave";
```

## O que é simulado e o que é real

| Parte | Situação |
|---|---|
| Rota da linha 867 | Real (GTFS da SMTR) |
| Onde estão os problemas, série do acelerômetro, velocidade | Simulado, com gabarito |
| Detector de sinal, regras do agente, score, linha gravada | Código real do backend, rodando sobre a simulação |
| Detector de visão | `simulado-v1`: não olha pixels; lê o rótulo do banco de imagens e erra de propósito (12% de perda, 2% de alarme falso) |
| Quadro "Câmera frontal" | Imagem gerada por IA, escolhida pelo simulador para aquele ponto. O rótulo e a confiança vêm do detector. Sem a pasta `quadros/`, aparece um desenho no lugar |
| Vídeo de abertura | Gerado por IA, só ilustração |
