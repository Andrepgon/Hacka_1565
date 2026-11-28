---
tags: [olho-na-pista, pre-dado, processo]
---

# Fluxo de trabalho com worktrees

Voltar para [[00 - Nascimento do dado]].

Cada pessoa (ou sessão do Claude Code) trabalha numa **pasta própria**, ligada ao mesmo repositório, numa branch própria. Ninguém pisa no arquivo do outro, e todo mundo sobe commits pequenos o tempo todo.

## Tickets do pré-dado

| Branch | O que faz | Pasta que pode tocar |
|---|---|---|
| `pre/simulador` | Mundo com gabarito, trajeto real, série do acelerômetro, escolha dos quadros | `pre_dado/sim/` |
| `pre/sinal` | Detector de sinal: normal do trecho e os 5 tipos de evento | `pre_dado/sinal/` |
| `pre/visao` | CLIP + RF-DETR sobre os quadros | `pre_dado/visao/` |
| `pre/agente` | Agente de percepção: agrupa, pede quadros, score, motivo, grava no Postgres | `pre_dado/agente/`, `pre_dado/db/` |
| `pre/tela` | Telas "Uma viagem" e "Fim do dia" | `pre_dado/web/` |

O contrato ([[Tabela ocorrencias (contrato pré → pós)]] e [[Tabelas de evidência (capturas e eventos_sinal)]]) tem **um dono só**. Os outros pedem a mudança.

## Abrir as pastas (PowerShell, uma vez)

```powershell
cd C:\Users\andre\Hacka_1565
git pull
git worktree add ..\pre-simulador -b pre/simulador
git worktree add ..\pre-sinal -b pre/sinal
git worktree add ..\pre-visao -b pre/visao
git worktree add ..\pre-agente -b pre/agente
git worktree add ..\pre-tela -b pre/tela
```

Cada pasta (`C:\Users\andre\pre-simulador` etc.) é aberta numa sessão do Claude Code, dizendo no início qual pasta do código ela pode tocar.

## Ciclo rápido de commit (a cada passo que funciona)

```powershell
git add -A
git commit -m "pre/sinal: detecta impacto vertical acima do normal do trecho"
git pull --rebase origin main
git push -u origin HEAD
```

## Juntar na main (integrador, a cada 30–60 min)

```powershell
cd C:\Users\andre\Hacka_1565
git pull
git merge --no-ff origin/pre/sinal
git push
```

Depois do merge, cada pasta atualiza com `git pull --rebase origin main`.

## Regras

- Commit pequeno e frequente. O júri lê o histórico.
- Nada de segredo no repositório (`.env` fica fora).
- Tudo que for simulado leva `simulado = true` e o selo na tela.
- Quando terminar uma pasta: `git worktree remove ..\pre-sinal`.
