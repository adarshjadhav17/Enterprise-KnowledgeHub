"""Conservative, local checks of explicit claims against their cited excerpts."""
import re


class EvidenceConflict(ValueError):
    """Only local rule names and positions are safe to expose in diagnostics."""

    def __init__(self, rule: str, claim: int, positions: tuple[int, ...]):
        self.rule = rule
        self.claim = claim
        self.positions = positions
        citations = ", ".join(f"[{n}]" for n in positions) or "none"
        super().__init__(f"{rule} at claim {claim} (citations {citations}).")


_CITATIONS = re.compile(r"\[[1-9][0-9]*\](?:\s*\[[1-9][0-9]*\])*")
_MONTH = r"(?:january|february|march|april|may|june|july|august|september|october|november|december)"
_VALUE = re.compile(
    rf"\b{_MONTH}\s+\d{{1,2}}(?:,?\s+\d{{4}})?\b|"
    r"\b\d{1,4}[-/]\d{1,2}[-/]\d{1,4}\b|"
    r"(?<!\w)[+-]?[$€£]?\d+(?:,\d{3})*(?:\.\d+)?"
    r"(?:\s*%|\s+(?:business\s+|calendar\s+)?(?:days?|weeks?|months?|years?|hours?|minutes?|percent)\b)?",
    re.IGNORECASE,
)
_NEGATION = re.compile(r"\b(?:not|never|no|cannot|without|prohibited|forbidden|disallowed)\b|n['’]t\b", re.I)


_SMALL = (
    "zero one two three four five six seven eight nine ten eleven twelve thirteen "
    "fourteen fifteen sixteen seventeen eighteen nineteen"
).split()
_TENS = "twenty thirty forty fifty sixty seventy eighty ninety".split()
_NUMBERS = {word: n for n, word in enumerate(_SMALL)}
_NUMBERS.update({word: n * 10 for n, word in enumerate(_TENS, 2)})
_WORD_QUANTITY = re.compile(
    rf"\b((?:{'|'.join(_TENS)})(?:[ -](?:{'|'.join(_SMALL[1:10])}))?|{'|'.join(_SMALL)})"
    r"(?=\s+(?:(?:calendar|business)\s+)?(?:days?|weeks?|months?|years?|hours?|minutes?|percent)\b)",
    re.I,
)


def _values(text: str) -> set[str]:
    # List indices are formatting. Keep units and dates attached to quantities.
    text = re.sub(r"(?m)^\s*\d+[.)]\s+", "", text)
    text = _WORD_QUANTITY.sub(
        lambda m: str(sum(_NUMBERS[word] for word in re.split("[ -]", m[1].lower()))), text
    )
    return {re.sub(r"[\s,]", "", match.group().lower().replace("percent", "%"))
            for match in _VALUE.finditer(text)}


_SENTENCE_BREAK = re.compile(r"(?<=[.!?])\s+|\n+")
_STOP = set("the and are for from with this that will must should can not never without".split())
# Compare the subject, duration and reference event together. A late rejection
# supports a submission deadline, but never guarantees approval before it.
_DEADLINE = r"(\d+ days?)"
_SUBJECT = r"((?:[a-z]+ ){0,5}(?:requests?|claims?|applications?))"
_ANCHOR = r"((?:[a-z]+ ){1,5}date)"
_LATE = re.compile(
    rf"{_SUBJECT} submitted more than {_DEADLINE} after {_ANCHOR} "
    r"will not be (?:honored|accepted|processed)\.?", re.I,
)
_WITHIN = re.compile(
    rf"submit {_SUBJECT} within {_DEADLINE} (?:of|after) {_ANCHOR}\.?", re.I,
)


def _deadline_terms(pattern: re.Pattern, text: str) -> tuple[str, ...] | None:
    match = pattern.fullmatch(" ".join(text.lower().split()))
    return match.groups() if match else None


def _terms(text: str) -> set[str]:
    # Keep short department names such as HR while ignoring two-letter filler words.
    tokens = re.findall(r"\b(?:[a-zA-Z]{3,}|[A-Z]{2})\b", text)
    return {word.lower() for word in tokens} - _STOP


def _sentences(text: str) -> list[str]:
    return [s.strip() for s in _SENTENCE_BREAK.split(text) if any(c.isalnum() for c in s)]


def is_extractive_section(text: str, bodies: dict[int, str]) -> bool:
    """Partial recovery retains only complete sentences from the cited source."""
    start = 0
    for group in _CITATIONS.finditer(text):
        citations = re.findall(r"\d+", group.group())
        if len(citations) != 1:
            return False
        sentences = _sentences(bodies[int(citations[0])])
        originals = {" ".join(s.split()).rstrip(".") for s in sentences}
        for claim in _sentences(text[start:group.start()]):
            if " ".join(claim.split()).rstrip(".") not in originals:
                return False
        start = group.end()
    return start > 0 and not any(c.isalnum() for c in text[start:])


def _check_sentence(claim: str, evidence: list[str]) -> str | None:
    """Choose by subject before checking the values, never by desired polarity."""
    terms = _terms(claim)
    scores = [len(terms & _terms(sentence)) for sentence in evidence]
    best = max(scores, default=0)
    matches = [sentence for sentence, score in zip(evidence, scores) if score == best]
    if not matches or (not best and (terms or len(matches) > 1)):
        return "Ambiguous supporting sentence"
    values = _values(claim)
    within = _deadline_terms(_WITHIN, claim)
    for sentence in matches:
        if not values.issubset(_values(sentence)):
            return "Unsupported quantity or date"
        # Recognize an instruction to submit on time, never a promise of acceptance.
        late = _deadline_terms(_LATE, sentence)
        if late:
            if within == late:
                continue
            if claim.lower().rstrip(".") != sentence.lower().rstrip("."):
                return "Unsupported deadline wording"
        if bool(_NEGATION.search(claim)) != bool(_NEGATION.search(sentence)):
            return "Negation mismatch"
    return None


def check_claims(answer: str, quotes: dict[int, str]) -> None:
    """Validate each statement against sentences from its own citation group."""
    start = 0
    index = 0
    for group in _CITATIONS.finditer(answer):
        positions = tuple(int(n) for n in re.findall(r"\d+", group.group()))
        evidence = [s for n in positions for s in _sentences(quotes[n])]
        claims = _sentences(answer[start:group.start()])
        if not claims:
            raise EvidenceConflict("Missing claim", index + 1, positions)
        for claim in claims:
            index += 1
            rule = _check_sentence(claim, evidence)
            if rule:
                raise EvidenceConflict(rule, index, positions)
        start = group.end()
    if any(c.isalnum() for c in answer[start:]):
        raise EvidenceConflict("Uncited trailing statement", index + 1, ())
