"""Quote snapping (D-107).

Small local models often return a quote that is *nearly* verbatim: they stitch
two sentences, add a lead-in ("The complaint ..."), or change one capital.
Stage 4 keeps only exact quotes (I2), so those quotes were lost as evidence.

`snap` replaces such a quote with the longest span of it that occurs EXACTLY in
the source text, widened to whole words. The result is always a real substring
of the text the model saw (so I2 still holds by construction), and it is part
of what the model chose to cite. If no long enough exact span exists the quote
is returned unchanged and stage 4 rejects it as before.
"""
from __future__ import annotations

import difflib
import re

VERSION = "snap-v1"
MIN_CHARS = 25      # a snapped span shorter than this is not evidence
MIN_SHARE = 0.5     # ... nor one covering less than half of the model's quote

_WS = re.compile(r"\s+")


def _exact(quote: str, text: str) -> bool:
    return quote in text or _WS.sub(" ", quote).strip() in _WS.sub(" ", text)


def snap(quote: str, text: str) -> str:
    """Return `quote` if it is verbatim, else the snapped exact span, else `quote`."""
    if not quote or not quote.strip() or _exact(quote, text):
        return quote
    sm = difflib.SequenceMatcher(None, quote, text, autojunk=False)
    m = sm.find_longest_match(0, len(quote), 0, len(text))
    a, b = m.b, m.b + m.size
    # widen to whole words: never start or end in the middle of a word
    while a > 0 and text[a - 1].isalnum():
        a -= 1
    while b < len(text) and text[b].isalnum():
        b += 1
    span = text[a:b].strip()
    if len(span) >= MIN_CHARS and len(span) >= MIN_SHARE * len(quote.strip()):
        return span
    return quote
