
import re
import trafilatura


# ─────────────────────────────────────────
# 선임 패턴
# ─────────────────────────────────────────
LOREM_PATTERN = re.compile(r"lorem ipsum", re.IGNORECASE)
HTML_PATTERN  = re.compile(r"<[^>]+>")
URL_PATTERN   = re.compile(r"https?://\S+|www\.\S+")
LATEX_CLEANUP = re.compile(r"\\[a-zA-Z]+(?:\{.*?\})?|\[.*?\]")


class QualityFilter:
    def __init__(self, min_chars=200, max_chars=200_000):

        self.min_chars = min_chars
        self.max_chars = max_chars

    # ─────────────────────────────────────────
    # 핵심 필터 (Stage F 그대로)
    # ─────────────────────────────────────────
    def keep(self, text):

        if not text:
            return False

        # 1. Length
        if len(text) < self.min_chars:
            return False
        if len(text) > self.max_chars:
            return False

        # 2. Lorem ipsum
        if LOREM_PATTERN.search(text):
            return False

        # 3. Digit ratio
        if self.digit_ratio(text) > 0.30:
            return False

        # 4. Punctuation ratio
        if self.punct_ratio(text) > 0.25:
            return False

        # 5. Repeated lines
        if self.repeated_line_ratio(text) > 0.20:
            return False

        # 6. URL density
        if self.url_density(text) > 5:
            return False

        # 7. Bullet ratio
        if self.bullet_ratio(text) > 0.90:
            return False

        # 8. HTML ratio
        if self.html_ratio(text) > 0.10:
            return False

        return True

    # ─────────────────────────────────────────
    # Boilerplate 제거 (선임은 없어도 되지만 유지 추천)
    # ─────────────────────────────────────────
    def remove_boilerplate(self, text):

        if not text:
            return None

        if "<html" not in text and "<body" not in text and "<div" not in text:
            return text

        try:
            extracted = trafilatura.extract(
                text,
                include_comments=False,
                include_tables=False
            )
            return extracted if extracted else text

        except Exception:
            return text

    # ─────────────────────────────────────────
    # Ratio 함수들 (Stage F 동일)
    # ─────────────────────────────────────────
    def char_ratio(self, text, fn):
        return sum(1 for c in text if fn(c)) / len(text) if text else 0.0

    def digit_ratio(self, text):
        return self.char_ratio(text, str.isdigit)

    def punct_ratio(self, text):
        return self.char_ratio(text, lambda c: not c.isalnum() and not c.isspace())

    def html_ratio(self, text):
        tags = HTML_PATTERN.findall(text)
        return sum(len(t) for t in tags) / len(text) if text else 0.0

    def repeated_line_ratio(self, text):
        lines = [l.strip() for l in text.split("\n") if l.strip()]
        if len(lines) < 5:
            return 0.0
        return 1.0 - (len(set(lines)) / len(lines))

    def url_density(self, text):
        words = text.split()
        if len(words) < 10:
            return 0.0
        urls = URL_PATTERN.findall(text)
        return (len(urls) / len(words)) * 100

    def bullet_ratio(self, text):
        lines = [l.strip() for l in text.split("\n") if l.strip()]
        if not lines:
            return 0.0
        bullet_lines = sum(1 for l in lines if l.startswith(("-", "*", "•", "·")))
        return bullet_lines / len(lines)




    # def _is_template(self, text):
    #     """
    #     template / duplicate page 검사 (SimHash)
    #     """

    #     h = Simhash(text)

    #     near = self.index.get_near_dups(h)

    #     if near:
    #         return True

    #     self.index.add(str(self.doc_id), h)
    #     self.doc_id += 1

    #     return False

    # def filter(self, text):
    #     """
    #     전체 필터링 파이프라인
    #     """

    #     if text is None:
    #         return None

    #     # boilerplate 제거
    #     text = self.remove_boilerplate(text)

    #     # regex cleanup
    #     text = re.sub(r"<[^>]+>", "", text)
    #     text = re.sub(r"http\S+", "", text)
    #     text = re.sub(r"\S+@\S+", "", text)

    #     if not self.keep(text):
    #         return None

    #     return text

    def repetition_ratio(self, text, n=3, max_tokens=1000):
        tokens = text.split()

        if len(tokens) < n:
            return 0
        
        if len(tokens) > max_tokens:
            tokens = tokens[:max_tokens]

        ngrams = zip(*[tokens[i:] for i in range(n)])

        counts = Counter(ngrams)

        total = sum(counts.values())
        repeated = sum(c for c in counts.values() if c > 1)

        return repeated / total if total else 0

    def is_repetitive(self, text):
        return self.repetition_ratio(text) > 0.2

    def has_boilerplate(self, text):
        text = text.lower()
        return any(p in text for p in BOILERPLATE_PHRASES)

    def low_entropy(self, text, sample_size=5000):
        """
        Shannon entropy 계산 및 threshold
        """

        if not text:
            return True

        if len(text) > sample_size:
            step = len(text) // sample_size
            text = text[::step]

        counts = Counter(text)
        total = len(text)

        ent = 0

        for c in counts.values():
            p = c / total
            ent -= p * math.log2(p)

        return ent < 3.5

    def markup_ratio(self, text):

        tags = self.html_pattern.findall(text)

        if not text:
            return 0

        tag_chars = sum(len(t) for t in tags)

        return tag_chars / len(text)