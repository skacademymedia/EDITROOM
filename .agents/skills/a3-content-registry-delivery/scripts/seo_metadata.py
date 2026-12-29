"""Extract only the posting fields from the linked source document."""
import re
import unicodedata
from urllib.parse import urlsplit


def document_id(value):
    value = value.strip()
    if value.startswith("https://"):
        url = urlsplit(value)
        if url.hostname != "docs.google.com" or url.username or url.password:
            raise ValueError("SEO_DOC is not a Google Docs link")
        match = re.fullmatch(r"/document/d/([A-Za-z0-9_-]+)(?:/.*)?", url.path)
        if not match:
            raise ValueError("SEO_DOC has an unsupported path")
        return match.group(1)
    if not re.fullmatch(r"[A-Za-z0-9_-]{10,200}", value):
        raise ValueError("SEO_DOC is missing or invalid")
    return value


def extract(text):
    if not isinstance(text, str):
        raise ValueError("SEO document text is invalid")

    def hashtag_char(char):
        return char == "_" or unicodedata.category(char)[0] in "LNM"

    tokens, spans = [], []
    i = 0
    while i < len(text):
        if text[i] == "#" and (i == 0 or not hashtag_char(text[i - 1])):
            end = i + 1
            while end < len(text) and hashtag_char(text[end]):
                end += 1
            if end > i + 1:
                token = text[i:end]
                if token not in tokens:
                    tokens.append(token)
                punctuation_end = end
                while punctuation_end < len(text) and text[punctuation_end] in ".,;!?:":
                    punctuation_end += 1
                spans.append((i, punctuation_end))
                i = end
                continue
        i += 1
    if not tokens:
        raise ValueError("SEO document has no posting hashtags")
    remainder = list(text)
    for start, end in spans:
        remainder[start:end] = " " * (end - start)
    lines = [line.strip(" \t,;|") for line in "".join(remainder).splitlines()]
    candidates = []
    consumed = set()
    field_re = re.compile(
        r"^(?P<label>cta(?:\s+keyword)?|call\s+to\s+action|caption|post\s+caption|hashtags?)"
        r"\s*(?::|：)?\s*(?P<value>.*)$", re.IGNORECASE)
    headings = {"seo", "seo metadata", "seo details", "posting details"}

    def clean_value(value):
        return value.strip().strip(" \t,;|.!?。！？")

    def add_candidate(value, *, caption=False):
        value = clean_value(value)
        if caption:
            match = re.fullmatch(r"comment\s+(.+)", value, flags=re.IGNORECASE)
            if not match:
                raise ValueError("SEO caption must be Comment followed by its exact CTA keyword")
            value = clean_value(match.group(1))
        candidates.append(value)

    for index, line in enumerate(lines):
        if not line or index in consumed:
            continue
        match = field_re.fullmatch(line)
        if match:
            label = re.sub(r"\s+", " ", match.group("label").lower())
            value = match.group("value").strip()
            if label.startswith("hashtag"):
                continue
            is_caption = label in ("caption", "post caption")
            if not value:
                next_index = index + 1
                while next_index < len(lines) and not lines[next_index]:
                    next_index += 1
                if next_index >= len(lines) or field_re.fullmatch(lines[next_index]):
                    raise ValueError("SEO document has missing or ambiguous CTA")
                value = lines[next_index]
                consumed.add(next_index)
            add_candidate(value, caption=is_caption)
            continue
        if line.lower() in headings:
            continue
        add_candidate(line, caption=line.lower().startswith("comment "))

    candidates = [candidate for candidate in candidates if candidate]
    if not candidates or len(set(candidates)) != 1:
        raise ValueError("SEO document has missing or ambiguous CTA")
    cta = candidates[0]
    if len(cta.split()) > 8 or any(c in cta for c in "#\n\r:"):
        raise ValueError("SEO document has an invalid CTA")
    return {"cta": cta, "caption": "Comment " + cta, "hashtags": " ".join(tokens)}
