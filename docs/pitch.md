# Pitch: Olho na Pista (6 minutos, finalistas)

Números com fonte em `Olho na Pista/Pesquisa/Seconserva - Relatório de Gestão 2024.md` (Relatório Anual de Gestão
2024 da Secretaria Municipal de Conservação). O que estiver entre colchetes o time precisa preencher.

## 0:00 – 0:50 · A dor e quem a sente
"Em 2024 a Seconserva fechou **140 mil buracos** e recebeu **147 mil chamados no 1746**. A meta oficial era atender
**90%** dos chamados de buraco no prazo. Fizeram **86,1%**. E **83%** dos servidores da secretaria já podem se
aposentar, sem concurso previsto.

Quem sente isso é o **despachador local** de cada uma das **23 Gerências de Conservação**: ele recebe a fila do 1746
e monta a programação do dia. [PREENCHER: frase de um mentor ou servidor da Prefeitura, com nome e cargo, se
conseguirmos.]

E ninguém confere, de forma sistemática, se o reparo durou. O próprio **TCM** cobra a Seconserva pela qualidade do
asfalto."

## 0:50 – 1:20 · A ideia
"Os ônibus já passam por essas ruas todo dia. **A frota vira o sensor.** Não para achar todo buraco da cidade, mas
para **proteger a malha que o transporte público usa**. Cada problema vem com quantas viagens de ônibus passam ali:
dado real do GTFS da SMTR."

## 1:20 – 4:20 · Demo ao vivo (roteiro em `docs/roteiro-demo.md`)
1. Rodar um dia de ônibus: o agente abre os chamados com evidência forte e manda os intermediários para o operador.
2. Abrir um card da fila: evidência, viagens/dia e o motivo. Confirmar.
3. Equipe dá baixa: um reparo bem feito, um malfeito.
4. Rodar mais um dia: **um chamado fecha sozinho e o outro reabre com evidência**.
5. Linha do tempo e trilha de decisões.

Frase-chave: **"Um buraco mal consertado continua batendo no ônibus. E agora isso vira evidência."**

## 4:20 – 5:00 · Como o agente decide
"O agente consulta quatro ferramentas (evidência, chamado duplicado a 30 m, órgão e prazo, viagens de ônibus) e
termina numa decisão. O código confere: score alto com três ônibus pode abrir sozinho, evidência intermediária vai
**sempre** para uma pessoa, duplicata sempre anexa. Tudo fica registrado: quem decidiu, com que ferramentas e o que
a trava mudou. Sem chave do modelo, as regras fazem o mesmo e dizem isso na tela."

## 5:00 – 5:40 · Honestidade: hoje e amanhã
- **Hoje é simulado:** os ônibus, a câmera, o acelerômetro e o 1746. **É real:** o trajeto e as viagens/dia (GTFS
  SMTR) e as ruas oficiais.
- **Caminho de adoção:** os ônibus novos do **Sistema Rio** já vêm com câmera frontal e telemetria por contrato, e
  a SMTR está licitando os próximos lotes agora. O acelerômetro seria um módulo no chassi (estudo de instalação no cofre;
  ainda não testado em ônibus). O piloto seria **uma Gerência de Conservação da Zona Oeste**, onde já rodam os ônibus novos.
- **Próximo passo de integração:** gerar o chamado no formato do 1746/SGRC, no padrão da IplanRio (hoje o 1746 é
  simulado), para não ser mais uma tela para o despachador abrir.

## 5:40 – 6:00 · Fecho
"A Prefeitura já paga por cada buraco tapado. O Olho na Pista diz **qual tapar primeiro** e **se o conserto
durou**, com a frota que já está na rua."

Time **Gente Boa**: André Gonçalves, Daniel Barbosa, Gabriel Ladeira e João Lavall.
