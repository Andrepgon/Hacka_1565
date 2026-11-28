---
name: revisar-documentacao-commit
description: Revisa um commit ou diff e entrevista o autor sobre contratos e decisões pouco claros antes de melhorar docstrings e comentários. Use para preparar código para review com documentação em português, no estilo Google para Python. Não substitui uma revisão geral de bugs nem autoriza commits.
---

# Revisar documentação de um commit

Ajude o autor a entender e explicar o próprio código. Leia como alguém que conhece
a linguagem, mas nunca viu o projeto. O resultado deve ser documentação útil para
esse leitor, baseada no código e nas respostas do autor.

## Delimite a revisão

- Leia as instruções do projeto, como `AGENTS.md` e regras aplicáveis do Cursor.
- Confira a branch e `git status --short` antes de trabalhar.
- Use o commit, intervalo ou conjunto de alterações indicado pelo usuário. Se ele
  não indicar, apresente os commits recentes e pergunte qual revisar. Não escolha
  silenciosamente o último commit nem amplie um commit para o PR inteiro.
- Para um commit comum, compare-o com seu pai. Para um merge, identifique o pai
  relevante com o usuário antes de interpretar o diff.
- Use comandos de leitura, como `git log`, `git show`, `git diff` e `rg`. Leia as
  funções completas e os chamadores necessários para entender entradas e saídas.
  Consulte configurações e fontes de dados quando explicarem uma decisão.
- Diferencie o conteúdo do commit, a versão atual e alterações locais. Se uma
  função mudou depois do commit, informe a diferença antes de editá-la. Não faça
  checkout, reset ou restore para obter uma versão antiga; leia-a com `git show`.
- Limite o trabalho às funções e decisões alteradas no escopo. Não documente todo
  o repositório nem modifique testes que não façam parte do pedido.

## Entreviste o autor antes de escrever

Primeiro apresente uma leitura curta: o que mudou, onde falta contexto e o que
você já conseguiu confirmar. Em seguida, faça perguntas concretas, em rodadas de
até três, priorizando as decisões que afetam quem chama as funções.

Cada pergunta deve apontar uma função ou trecho e explicar a dúvida. Evite
perguntas genéricas como “qual é a regra de negócio?” e não cobre que o usuário
saiba explicar uma implementação que ele próprio pediu ajuda para entender.

Investigue apenas o que o código e as fontes disponíveis não esclarecem:

- **Responsabilidade:** por que essa operação pertence a este módulo? Quem a chama?
- **Dados:** o que cada argumento representa, de onde vem e em que unidade ou
  formato? O que nomes como `chave`, `anteriores` ou uma sigla significam aqui?
- **Resultado:** o que o chamador deve fazer com `None`, uma lista vazia ou uma
  tupla? Ausência de dado é diferente de uma falha operacional?
- **Decisão:** por que existe essa prioridade, limite, alternativa ou exceção?
  Qual exemplo real ajuda a entendê-la? A regra ainda está em vigor?
- **Efeitos:** a função acessa rede, grava disco ou muda estado compartilhado?
  O que acontece em chamadas repetidas, concorrência ou falha, se isso for relevante?

Separe fatos observáveis, motivos confirmados pelo autor e dúvidas em aberto.
Uma condição no código comprova o comportamento, mas não o motivo de negócio.
Não transforme uma hipótese, um teste ou uma sugestão sua em regra oficial.

Espere as respostas antes de redigir os trechos que dependem delas. Um pedido
para “me interrogar” requer uma rodada de conversa; não entregue de imediato um
diff completo com justificativas presumidas. Você pode continuar investigando
outros trechos enquanto aguarda, sem tratar o silêncio como resposta.

Se o autor disser “não sei”, explique o comportamento encontrado e proponha uma
pergunta menor ou a fonte necessária para esclarecer o motivo. Se não houver
explicação confirmada, documente apenas o contrato observável e relate a dúvida
fora do código. Não force a permanência de uma complexidade só para justificá-la.

Se a resposta pedir um comportamento diferente, descreva a divergência. Mantenha
esta revisão como documentação, a menos que o usuário também peça a mudança de
comportamento. Não esconda uma refatoração dentro de comentários.

## Escreva depois de entender

A invocação desta skill autoriza melhorar a documentação no escopo escolhido,
depois de esclarecer as dúvidas necessárias. Não acrescente uma aprovação
genérica se o usuário já pediu para aplicar as mudanças. Se ele pediu apenas
análise ou sugestões, entregue os textos propostos sem editar arquivos.

Para exemplos de escrita, consulte [referencias/exemplos.md](referencias/exemplos.md).

### Funções Python

Use docstrings no estilo Google, com explicações em português:

- Comece com uma frase que descreva a operação e seu resultado para o chamador.
- Acrescente contexto só quando ele esclarecer uma decisão ou efeito relevante.
- Em `Args`, explique o significado dos argumentos, formatos e unidades. Não
  repita tipos já declarados na assinatura.
- Em `Returns` ou `Yields`, esclareça os resultados, inclusive ausência de dado
  e a ordem dos elementos de tuplas. Omita se a função só retorna `None` ou se
  uma docstring curta já comunica todo o retorno sem ambiguidade.
- Em `Raises`, descreva exceções que realmente podem chegar ao chamador e em
  quais condições. Não liste como propagada uma exceção tratada internamente.
- Use `Attributes` apenas quando houver atributos que precisem de explicação.
- Não crie seções vazias nem uma docstring longa para uma função autoexplicativa.

Nas outras linguagens, preserve a mesma intenção e use o formato nativo ou já
adotado pelo projeto, como JSDoc/TSDoc em JavaScript/TypeScript. Não coloque
seções Python artificialmente em JSX, SQL ou arquivos de configuração.

### Comentários gerais

Explique o motivo de uma escolha ou uma restrição que não fica evidente lendo
o código. Se a explicação pertence ao contrato da função, coloque-a na docstring.
Se pertence a uma condição específica, mantenha-a perto dessa condição.

Use frases curtas e termos concretos. Defina uma sigla quando necessária. Evite
nomes internos sem explicação, como “espelho”, “semente” e “fundido”. Não troque
automaticamente termos técnicos válidos; explique o conceito quando ele importar.

Remova comentários que apenas traduzem a linha seguinte ou descrevem a conversa
com a IA. Não escreva um diário de implementação. Não apresente como padrão
formal de documentação algo chamado apenas de “estilo Stack Overflow”.

Se um nome atrapalhar a compreensão, aponte uma alternativa e explique o ganho.
Não renomeie funções, variáveis de ambiente, caminhos, contratos ou símbolos
exportados como parte de uma edição exclusivamente documental.

## Confira e entregue

- Releia o texto como um reviewer sem contexto: fica claro para que serve, como
  usar, o que esperar e por que existe a decisão relevante?
- Confira as docstrings contra assinaturas, retornos, exceções e chamadores reais.
- Compare o diff com o estado inicial para preservar todas as mudanças do usuário.
  As edições desta revisão devem alterar apenas documentação e comentários.
- Rode `git diff --check` e uma verificação proporcional ao que mudou. Não crie
  testes para provar uma mudança apenas de comentários. Se um sistema usa
  docstrings em execução ou para gerar documentos, verifique esse uso também.
- Entregue um resumo curto com os arquivos alterados, decisões confirmadas,
  dúvidas remanescentes e verificações realizadas. Não declare verificações que
  você não executou.

Não faça `git add`, commit, amend, fixup, rebase, reset ou push. O usuário revisa
e executa os comandos Git. Se ele pedir comandos, apresente-os como instruções,
sem executá-los. Esta skill não autoriza publicar comentários em um PR.

Referência de formato:
[Google Python Style Guide — Comments and Docstrings](https://google.github.io/styleguide/pyguide.html#38-comments-and-docstrings).
