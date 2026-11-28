"""Tokenizador e Okapi BM25 em Python puro (sem dependência extra).

BM25 é o ranking clássico por palavras: pontua cada documento pela frequência dos
termos da consulta, pesada pela raridade do termo no conjunto e pelo tamanho do
documento. É o canal léxico do MemoryStore (app/rag/store.py).

O tokenizador põe em minúsculas e tira acentos só para comparar; o texto guardado
do trecho continua literal. Não há redução ao radical (stemming): plural não casa
com singular, e o canal de vetores cobre esse caso.
"""

import math
import re
import unicodedata
from collections import Counter

WORD = re.compile(r"\w+", re.UNICODE)

# Lista curta de palavras vazias (stopwords) em português, mais algumas em inglês.
# Ficam fora da contagem do BM25 e da consulta full-text do Postgres.
STOPWORDS = frozenset("""
a o as os um uma uns umas de do da dos das d em no na nos nas num numa por pelo pela pelos pelas
para pra pro ao aos à às e ou mas se que quem qual quais como quando onde porque por que
é ser são foi era está estão estar tem têm ter há sobre entre com sem sob até após desde
eu tu ele ela nós vós eles elas me te se lhe nos vos lhes meu minha seu sua nosso nossa
isso isto aquilo esse essa este esta aquele aquela já não sim mais menos muito pouco também
the of and or to in on for is are was be by with an at as it this that
""".split())


def fold(text: str) -> str:
    """Devolve o texto em minúsculas e sem acentos, só para comparação.

    Args:
        text: Texto qualquer.

    Returns:
        O texto normalizado (decomposição NFKD sem as marcas de acento). Ex.: "Ação" vira "acao".
    """
    decomposed = unicodedata.normalize("NFKD", text.lower())
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch))


_FOLDED_STOPWORDS = frozenset(fold(w) for w in STOPWORDS)


def is_stopword(token: str) -> bool:
    """Diz se a palavra está na lista de stopwords, ignorando maiúsculas e acentos."""
    return fold(token) in _FOLDED_STOPWORDS


def tokenize(text: str, *, keep_stopwords: bool = False) -> list[str]:
    """Quebra o texto em palavras normalizadas por ``fold``, na ordem em que aparecem.

    Args:
        text: Texto a tokenizar.
        keep_stopwords: Se verdadeiro, mantém as stopwords na lista.

    Returns:
        Lista de palavras (sequências de letras, dígitos e "_"), com repetições.
        Vazia se o texto não tiver palavras.
    """
    tokens = WORD.findall(fold(text))
    if keep_stopwords:
        return tokens
    return [t for t in tokens if t not in _FOLDED_STOPWORDS]


class BM25:
    """Okapi BM25 sobre uma lista fixa de documentos; reconstrua quando o conjunto mudar.

    Attributes:
        k1: Saturação da frequência do termo (quanto mais alto, mais conta repetir o termo).
        b: Peso da normalização pelo tamanho do documento (0 desliga, 1 normaliza por inteiro).
        tfs: Contagem de termos de cada documento, na ordem de ``docs``.
        lengths: Número de termos (sem stopwords) de cada documento.
        avg_len: Tamanho médio dos documentos; 0.0 se a lista estiver vazia.
        idf: Raridade de cada termo no conjunto (sempre positiva).
    """

    def __init__(self, docs: list[str], k1: float = 1.5, b: float = 0.75):
        """Tokeniza os documentos e pré-calcula tamanhos e raridade dos termos.

        Args:
            docs: Textos dos documentos; a posição na lista é o índice devolvido por ``top``.
            k1: Saturação da frequência do termo. Padrão 1.5.
            b: Normalização pelo tamanho do documento. Padrão 0.75.
        """
        self.k1, self.b = k1, b
        self.tfs: list[Counter] = [Counter(tokenize(d)) for d in docs]
        self.lengths = [sum(tf.values()) for tf in self.tfs]
        self.avg_len = (sum(self.lengths) / len(self.lengths)) if self.lengths else 0.0
        df: Counter = Counter()
        for tf in self.tfs:
            df.update(tf.keys())
        n = len(self.tfs)
        # idf com o "1 +" dentro do log: nunca fica negativo, mesmo para termo presente em
        # mais da metade dos documentos.
        self.idf = {term: math.log(1 + (n - f + 0.5) / (f + 0.5)) for term, f in df.items()}

    def scores(self, query: str) -> list[float]:
        """Pontua cada documento para a consulta.

        Cada termo da consulta conta uma vez só, mesmo que se repita.

        Args:
            query: Texto da consulta.

        Returns:
            Uma pontuação por documento, na ordem de ``docs``; 0.0 onde nenhum termo aparece.
        """
        terms = list(dict.fromkeys(tokenize(query)))
        out = []
        for tf, length in zip(self.tfs, self.lengths):
            score = 0.0
            norm = self.k1 * (1 - self.b + self.b * (length / self.avg_len if self.avg_len else 0))
            for term in terms:
                f = tf.get(term)
                if f:
                    score += self.idf[term] * f * (self.k1 + 1) / (f + norm)
            out.append(score)
        return out

    def top(self, query: str, n: int) -> list[tuple[int, float]]:
        """Devolve os n documentos mais bem pontuados para a consulta.

        Args:
            query: Texto da consulta.
            n: Máximo de resultados.

        Returns:
            Tuplas (índice do documento em ``docs``, pontuação), da maior pontuação para a
            menor, só com pontuação acima de zero. Lista vazia se nada casar.
        """
        ranked = sorted(((i, s) for i, s in enumerate(self.scores(query)) if s > 0), key=lambda t: -t[1])
        return ranked[:n]
