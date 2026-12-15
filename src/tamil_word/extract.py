"""Extract Tamil equivalents from a Tamil Wiktionary page.

Strict on purpose: there are far more pages than days, so anything doubtful is
skipped. Nothing is ever generated; every term appears in the page as written.
"""

import re
from dataclasses import dataclass

MAX_TERM_LENGTH = 30
MAX_TERM_WORDS = 3

_DROP = re.compile(r"<!--.*?-->|<ref[^>]*/>|<ref.*?</ref>|<small>.*?</small>", re.DOTALL)
_LINK = re.compile(r"\[\[(?:[^\]|]*\|)?([^\]]*)\]\]")
_TEMPLATE = re.compile(r"\{\{[^{}]*\}\}")
_LABEL = re.compile(r"^''[^']*''\s*[:.]?\s*|^[஀-௿]+(?:இயல்|ியல்)\s*\.\s*")
_TERM = re.compile(r"[஀-௿]+(?:[ -][஀-௿]+)*")
_HEADING = re.compile(r"^(=+)\s*(.*?)\s*=+\s*$")
_GRANTHA = re.compile("[ஜஷஸஹ]|க்ஷ|ஸ்ரீ")

_ENGLISH = re.compile(r"ஆங்கிலம்|மொழி\|en\b|=ஆங்=|ஆங்தலை")
_MEANING = re.compile(r"PAGENAME|பொருள்|பெயர்ச்சொல்|வினைச்சொல்|உரிச்சொல்|வினையுரிச்சொல்")
_OTHER_LANGUAGE = re.compile(r"மொழி\|(?!en\b)|பிரெஞ்சு|இத்தாலியம்|இடாய்ச்சு|செருமன்|யேர்மன்|எசுப்பானியம்|இலத்தீன்")
_REJECT_PAGE = re.compile(r"பன்மைச்சொற்கள்|சரிபார்க்கப்படவேண்டியவை|பன்மை(?:ச்சொல்)?\s*(?:ஆகும்|\.)")
# Words that mark a description of the English word, not a translation of it.
_DESCRIPTION = re.compile(r"என்பதன்|என்பது|எனும்|ஆகும்$|குறிக்கும்|சுருக்கச்சொல்|இறந்த ?கால|பன்மை")


@dataclass(frozen=True)
class Sense:
    terms: tuple[str, ...]
    linked: bool  # the first term is a wiki link, so an editor curated it


def _is_term(text: str) -> bool:
    return (
        len(text) <= MAX_TERM_LENGTH
        and len(text.split()) <= MAX_TERM_WORDS
        and _TERM.fullmatch(text) is not None
        and not _DESCRIPTION.search(text)
    )


def _sense(line: str) -> Sense | None:
    body = _LABEL.sub("", line.lstrip("#*").strip())
    linked = body.startswith("[[")
    body = _TEMPLATE.sub("", _LINK.sub(r"\1", body)).replace("'''", "").replace("''", "")
    if "http" in body or re.search(r"[A-Za-z]", body):
        return None  # an example sentence or a reference
    terms = [t.strip(" .\t") for t in re.split(r"[;,/]", body)]
    good = tuple(dict.fromkeys(t for t in terms if _is_term(t)))
    if not good or not _is_term(terms[0]):
        return None
    return Sense(good, linked)


def extract(wikitext: str) -> list[Sense]:
    """Return the page's senses in order, or an empty list if it is not usable."""
    if _REJECT_PAGE.search(wikitext):
        return []
    senses: list[Sense] = []
    in_meanings = True
    for raw in _DROP.sub("", wikitext).split("\n"):
        line = raw.strip()
        heading = _HEADING.match(line)
        if heading or line.startswith((";", "'''", "{{")):
            title = heading[2] if heading else line
            if heading and _OTHER_LANGUAGE.search(title):
                break
            in_meanings = bool(_ENGLISH.search(title) or _MEANING.search(title))
        elif in_meanings and re.match(r"[#*](?![#*:;])", line) and (sense := _sense(line)):
            senses.append(sense)
    return senses


def equivalents(senses: list[Sense], limit: int) -> list[str]:
    """Pick terms to publish: one per sense first, then the remaining synonyms."""
    ordered = [s.terms[0] for s in senses] + [t for s in senses for t in s.terms[1:]]
    unique = list(dict.fromkeys(ordered))
    native = [t for t in unique if not _GRANTHA.search(t)]
    return (native or unique)[:limit]
