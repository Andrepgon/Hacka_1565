# nascimento: replay do pré-dado, quadros e vídeos

Material do pré-dado que a tela **Na rua** usa: o `replay.js` (um dia simulado que sai do pipeline de verdade do
`backend/app/pre_dado`), os quadros da câmera e os clipes. Também guarda a cena de 3 atos "Do solavanco à linha"
(`index.html`), que mostra como um solavanco do ônibus vira uma linha em `ocorrencias`. A aba "Como nasce o dado" saiu
do site (commit `7ae5590`, duplicava a Na rua): nenhuma página abre mais a cena.

| Arquivo | O que faz |
|---|---|
| `gerar_replay.py` | Roda um dia do pré-dado (simulador, detector de sinal, detector de visão, agente de percepção) com as funções do backend e grava `replay.js`. Para se o score recalculado divergir do gravado |
| `replay.js` | **Gerado**, não edite. Lido por `../na-rua/index.html` e por `index.html` |
| `index.html` | Cena de 3 atos com vídeo de abertura. Abre com dois cliques; `index.html#auto` passa os atos sozinho (vídeo do plano B) |
| `quadros/*.jpg` | 27 quadros da câmera frontal **gerados por IA** (Higgsfield, GPT Image 2.5), não fotos. Nomes de `backend/data/imagens/manifesto.json` |
| `quadros/caixas.js` | Onde está o problema em cada quadro, **anotado à mão** (o detector de visão `simulado-v1` devolve só rótulo e confiança) |
| `videos/*.mp4`, `videos/videos.js` | Clipes de 5 s **gerados por IA** (Seedance 2.5) e o índice deles, mantido à mão. Só ilustração |
| `abertura.mp4` | Clipe de 6 s **gerado por IA** do ônibus desviando do buraco. O clipe de `buraco_01` aponta para ele |
| `gerar_quadros.mjs` | Gera um quadro com o CLI `higgsfield` logado. Grava `.png`; o site usa `.jpg` e a conversão não está no script |
| `gerar_videos.mjs` | Gera um clipe a partir de `quadros/<nome>.jpg`. Depois, acrescente-o em `videos/videos.js` |
| `instalar_aba.py` | **Morto, não rode:** reinstala a aba "Como nasce o dado", tirada de propósito |
| `.gitignore` | Deixa fora do git `config.local.js` e a saída bruta do gerador de vídeo (`abertura.job.json`, `abertura.err.txt`) |

## Gerar de novo

```bash
cd backend
uv run python ../V1_Site/site/nascimento/gerar_replay.py            # --seed 3 (outro dia), --viagens 12 (padrão)
node ../V1_Site/site/nascimento/gerar_videos.mjs alagamento_01      # precisa do CLI higgsfield
```

Rode o `gerar_replay.py` de novo quando mudar o gabarito (`backend/data/sim/mundo_padrao.json`) ou uma regra do agente.

## Abrir a cena sozinha

Controles: `→`/`Enter` pula para o fim do ato ou o próximo, `←` recomeça, `espaço` pausa, `1` `2` `3` vão ao ato,
`0` toca a abertura. O fundo do mapa é da MapTiler: a cena pede a chave em `/api/config` ou lê `config.local.js`
(fora do git) com `window.MAPTILER_KEY = "sua-chave";`. Sem chave, a rota é desenhada sobre fundo escuro.
Localmente, a configuração `nascimento-do-dado` do `.claude/launch.json` serve esta pasta na porta 8765.

## O que é SIMULADO

Real: a rota da linha 867 (GTFS da SMTR) e o código do backend (detector de sinal, regras do agente, score).
SIMULADO: onde estão os problemas, o acelerômetro, a velocidade e o detector de visão `simulado-v1`, que não olha
pixels e erra de propósito (12% de perda, 2% de alarme falso). Quadros e vídeos são gerados por IA.
Mais em `Olho na Pista/Dados/O que é real e o que é simulado.md`.
