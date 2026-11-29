"""Versioned lexical search views; never modify source passages or their identities."""

import re
import unicodedata
from collections import Counter
from math import log

from fourgoats_assistant.modules.retrieval.provenance import ANALYZER_VERSION as ANALYZER_VERSION
from fourgoats_assistant.modules.retrieval.provenance import RANKER_VERSION as RANKER_VERSION

K1 = 1.2
B = 0.75
_WORDS = re.compile(r"[^\W_]+(?:[_-][^\W_]+)*", re.UNICODE)
_FOLD = str.maketrans({"أ": "ا", "إ": "ا", "آ": "ا", "ٱ": "ا", "ى": "ي"})


def analyze(text: str) -> tuple[str, ...]:
    """NFC/casefold, Arabic marks/tatweel removal, selected folding, decimal digits.

    Preserve other letters (including ta marbuta and Latin accents), and internal
    hyphens/underscores in alphanumeric codes. No stemming, stopwords or expansion.
    """
    normalized = unicodedata.normalize("NFC", text).casefold().translate(_FOLD)
    view = "".join(
        str(unicodedata.decimal(character)) if character.isdecimal() else character
        for character in normalized
        if character != "\u0640"
        and not (
            unicodedata.category(character) == "Mn"
            and (
                "\u0610" <= character <= "\u061a"
                or "\u064b" <= character <= "\u065f"
                or character == "\u0670"
                or "\u06d6" <= character <= "\u06ed"
            )
        )
    )
    return tuple(_WORDS.findall(view))


def bm25_scores(
    query: tuple[str, ...], documents: tuple[tuple[str, ...], ...]
) -> tuple[float, ...]:
    """Pure math over tokens, not an authority boundary or a caller-supplied corpus API.

    Sum distinct query terms: log(1+(N-df+.5)/(df+.5)) *
    tf*(k1+1)/(tf+k1*(1-b+b*length/average_length)). Empty docs count in N/average.
    """
    if not documents:
        return ()
    average = sum(map(len, documents)) / len(documents)
    if average == 0:
        return (0.0,) * len(documents)
    terms = tuple(sorted(set(query)))
    frequencies = tuple(Counter(document) for document in documents)
    idf = {
        term: log(1 + (len(documents) - df + 0.5) / (df + 0.5))
        for term in terms
        for df in [sum(term in frequency for frequency in frequencies)]
    }
    return tuple(
        sum(
            idf[term]
            * frequency[term]
            * (K1 + 1)
            / (frequency[term] + K1 * (1 - B + B * len(document) / average))
            for term in terms
            if frequency[term]
        )
        for document, frequency in zip(documents, frequencies, strict=True)
    )
