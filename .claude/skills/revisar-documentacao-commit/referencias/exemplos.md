# Exemplos de entrevista e documentação

São exemplos ilustrativos, não regras para copiar para o projeto revisado.
Use apenas contratos e motivos que você tenha confirmado naquele código.

## Perguntar com contexto

Pergunta vaga:

> Por que você fez essa função assim?

Pergunta útil:

> Em `obter_foto`, uma falha de conexão permite procurar na pasta de rede,
> mas uma falha ao gravar o arquivo é propagada. Você quer que o chamador
> distinga indisponibilidade da origem de falta de espaço no servidor?

Outra pergunta útil:

> `entradas` contém uma tupla de código e lista de referências. A lista representa
> referências antigas do mesmo modelo ou produtos diferentes? Não consegui
> confirmar isso nos chamadores que li.

Quando o autor não souber a resposta:

> Hoje a função lê o catálogo em disco a cada chamada. Isso é o que o código faz.
> Ainda não encontrei o motivo dessa leitura: ela deve resolver uma referência
> antiga ou o chamador já deveria fornecer o código atual?

Não redija “consulta o catálogo para garantir a consistência do negócio” antes
de esclarecer qual consistência é necessária e quem deve garanti-la.

## Docstring Python

O exemplo abaixo inclui a implementação para que o contrato possa ser conferido.

```python
from pathlib import Path


def ler_linhas(caminho: Path) -> list[str]:
    """Lê um arquivo UTF-8 e devolve suas linhas sem os separadores de linha.

    Args:
        caminho: Arquivo de texto a ser lido no disco.

    Returns:
        Linhas na ordem do arquivo. Preserva espaços e linhas em branco.
        Um arquivo vazio produz uma lista vazia.

    Raises:
        OSError: Se o arquivo não existir ou não puder ser aberto ou lido.
        UnicodeDecodeError: Se o conteúdo não puder ser decodificado em UTF-8.
    """
    return caminho.read_text(encoding="utf-8").splitlines()
```

Observe que os tipos já aparecem na assinatura. O texto explica o significado
dos valores, o tratamento de um arquivo vazio e as falhas relevantes.

Uma função curta não precisa do mesmo volume de texto:

```python
def remover_pontos(codigo: str) -> str:
    """Retorna o código sem pontos, preservando os demais caracteres."""
    return codigo.replace(".", "")
```

## Comentários com motivo

Ruim, porque repete a implementação:

```python
# Renomeia o arquivo temporário.
os.replace(temporario, destino)
```

Útil, se o propósito tiver sido confirmado e a implementação o cumprir:

```python
# O nome final só fica disponível depois da gravação completa, para que outra
# requisição não leia uma imagem pela metade.
os.replace(temporario, destino)
```

Ruim, porque registra o processo da conversa:

```python
# Agora usamos essa abordagem para resolver o problema discutido com a IA.
```

Quando a decisão depende do negócio, peça um exemplo antes de documentar:

> O código exclui o dia atual da média. É porque o dia ainda está incompleto?
> Essa regra vale para todos os locais?

Somente depois da confirmação, um comentário possível seria:

```python
# Hoje fica fora da média porque as vendas do dia ainda estão incompletas.
```

## Resultado da primeira rodada

Em vez de preencher comentários imediatamente, uma primeira resposta possível:

> Li o commit e os chamadores de `obter_foto`. A ordem das origens está clara.
> Falta entender o significado de `anteriores` e por que o catálogo é lido aqui.
> Primeiro: esses códigos são alternativas que a busca deve tentar, ou a camada
> de dados já deveria entregar uma única referência atual?

O objetivo é fechar lacunas reais de compreensão, não aumentar o número de
comentários ou justificar todas as escolhas existentes.
