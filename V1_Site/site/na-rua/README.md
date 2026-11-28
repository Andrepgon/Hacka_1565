# na-rua: tela Na rua (pré-dado)

Tela do pré-dado no site: escolha o ônibus e a viagem e veja o que ele sentiu (mapa, câmera, acelerômetro) e o que o
agente de percepção fez com cada anomalia, até a linha gravada em `ocorrencias`. Uma pessoa pode conferir cada anomalia.
Tudo é SIMULADO, menos o trajeto da linha 867 (GTFS da SMTR).

| Arquivo | O que faz |
|---|---|
| `index.html` | A tela inteira (HTML, CSS e JS sem build). Toca a viagem do replay, mostra as anomalias da viagem, pula para o momento de cada uma e manda a conferência humana ao backend |

## O que ela lê

| De onde | O quê |
|---|---|
| `../nascimento/replay.js` | Rota, amostras, eventos, capturas e ocorrências de um dia simulado, gravados por `gerar_replay.py` a partir do pipeline real do pré-dado |
| `../nascimento/quadros/` e `quadros/caixas.js` | Quadros da câmera frontal (**gerados por IA**, não fotos) e as caixas anotadas à mão |
| `../nascimento/videos/videos.js` | Clipes de 5 s **gerados por IA**, tocados como ilustração ao rever uma anomalia |
| `GET /api/config` | Chave da MapTiler (função `../api/config.js`). Sem chave, só a rota sobre fundo escuro |
| `GET /api/ao-vivo/ocorrencias` | Ocorrências do banco do pré-dado no Railway (rewrite do `vercel.json`) |
| `POST /api/ao-vivo/ocorrencias/{id}/revisao` | Conferência humana (`tem_problema` ou `sem_problema`), gravada no pré-dado do Railway |

Sem o banco, as respostas ficam só no `localStorage` do navegador (chave `naRua:<viagem>:<anomalia>`).

## Quem usa

O iframe da aba Na rua de `template.html` (`na-rua/index.html`). No Vercel também abre direto em `/na-rua/index.html`.
Localmente, o `servir.py` não repassa o `POST` de revisão (responde 404) e o `dev_local.py` não repassa `/api/ao-vivo/*`,
então a conferência só funciona em produção. Para gerar outro dia: [../nascimento/README.md](../nascimento/README.md).
Como o dado nasce: `Olho na Pista/Pré-dado/00 - Nascimento do dado.md`.
