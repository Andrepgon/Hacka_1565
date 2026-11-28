"""Tokenizer and Okapi BM25 in pure Python (no extra dependency).

The tokenizer lowercases and strips accents only for matching; the stored
chunk text stays literal. There is no stemming: plural does not match
singular, the vector channel covers that.
"""

import math
import re
import unicodedata
from collections import Counter

WORD = re.compile(r"\w+", re.UNICODE)

# Short Portuguese stopword list (plus a few English ones). Extend if needed.
STOPWORDS = frozenset("""
a o as os um uma uns umas de do da dos das d em no na nos nas num numa por pelo pela pelos pelas
para pra pro ao aos à às e ou mas se que quem qual quais como quando onde porque por que
é ser são foi era está estão estar tem têm ter há sobre entre com sem sob até após desde
eu tu ele ela nós vós eles elas me te se lhe nos vos lhes meu minha seu sua nosso nossa
isso isto aquilo esse essa este esta aquele aquela já não sim mais menos muito pouco também
the of and or to in on for is are was be by with an at as it this that
""".split())


def fold(text: str) -> str:
    """Lowercase + remove accents (for matching only)."""
    decomposed = unicodedata.normalize("NFKD", text.lower())
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch))


_FOLDED_STOPWORDS = frozenset(fold(w) for w in STOPWORDS)


def is_stopword(token: str) -> bool:
    return fold(token) in _FOLDED_STOPWORDS


def tokenize(text: str, *, keep_stopwords: bool = False) -> list[str]:
    tokens = WORD.findall(fold(text))
    if keep_stopwords:
        return tokens
    return [t for t in tokens if t not in _FOLDED_STOPWORDS]


class BM25:
    """Okapi BM25 over a fixed list of documents (rebuild when the corpus changes)."""

    def __init__(self, docs: list[str], k1: float = 1.5, b: float = 0.75):
        self.k1, self.b = k1, b
        self.tfs: list[Counter] = [Counter(tokenize(d)) for d in docs]
        self.lengths = [sum(tf.values()) for tf in self.tfs]
        self.avg_len = (sum(self.lengths) / len(self.lengths)) if self.lengths else 0.0
        df: Counter = Counter()
        for tf in self.tfs:
            df.update(tf.keys())
        n = len(self.tfs)
        # BM25+ style idf, always positive
        self.idf = {term: math.log(1 + (n - f + 0.5) / (f + 0.5)) for term, f in df.items()}

    def scores(self, query: str) -> list[float]:
        terms = list(dict.fromkeys(tokenize(query)))  # unique, keep order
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
        """(doc index, score) for the n best docs with score > 0."""
        ranked = sorted(((i, s) for i, s in enumerate(self.scores(query)) if s > 0), key=lambda t: -t[1])
        return ranked[:n]
