"""Shared index and query segmentation. FTS syntax is never taken from the caller."""

import re
import unicodedata

_CJK = r"\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff"
_PART = re.compile(rf"[{_CJK}]+|[^\W_{_CJK}]+")
_CHINESE = re.compile(f"[{_CJK}]")
_STOP = frozenset(
    "a an and are as at be by can do does for from get how i in is it me my of on or our "
    "that the this to was what when where which who will with you your".split()
)


def terms(text: str) -> list[str]:
    words: list[str] = []
    for token in _PART.findall(unicodedata.normalize("NFKC", text).casefold()):
        if _CHINESE.match(token) and len(token) > 1:
            words.extend(token[i : i + 2] for i in range(len(token) - 1))
        elif token not in _STOP:
            words.append(token)
    return words


def expression(message: str) -> str:
    items = list(dict.fromkeys(terms(message[:512])))[:32]
    return " OR ".join('"' + term.replace('"', '""') + '"' for term in items)
