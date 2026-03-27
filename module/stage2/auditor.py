import string
import math
from collections import Counter


class Auditor:
    """
    문서 품질 검증 모듈
    """

    def __init__(self):

        self.required_fields = [
            "id",              #  변경 (doc_id → id)
            "domain",
            "text",
            "char_count",
            "tokens_count"
        ]

    def validate_document(self, doc):

        if not isinstance(doc, dict):
            return False

        # =========================
        # 필드 존재 확인
        # =========================
        for field in self.required_fields:
            if field not in doc:
                return False

        text = doc["text"]

        # =========================
        # text type
        # =========================
        if not isinstance(text, str):
            return False

        if not text.strip():
            return False

        # =========================
        # encoding check
        # =========================
        try:
            text.encode("utf-8")
        except UnicodeError:
            return False

        # =========================
        # char count 검증
        # =========================
        if doc["char_count"] != len(text):
            return False

        # =========================
        # token count 검증
        # =========================
        if doc["tokens_count"] <= 0:
            return False

        # =========================
        # 🔥 추가: semantic quality 최소 검증
        # =========================

        # 1. 반복 문자 비율 (aaaaaa 같은 것)
        if self._repetition_ratio(text) > 0.3:
            return False

        # 2. entropy (정보량)
        if self._low_entropy(text):
            return False

        # 3. 단어 다양성 (vocab diversity)
        if self._low_diversity(text):
            return False

        return True

    # =========================
    # 추가 함수들
    # =========================

    def _repetition_ratio(self, text):
        if len(text) < 20:
            return 0.0

        counts = Counter(text)
        most_common = counts.most_common(1)[0][1]

        return most_common / len(text)

    def _low_entropy(self, text, sample_size=2000):
        if len(text) > sample_size:
            step = len(text) // sample_size
            text = text[::step]

        counts = Counter(text)
        total = len(text)

        ent = 0.0
        for c in counts.values():
            p = c / total
            ent -= p * math.log2(p)

        return ent < 3.0  # threshold

    def _low_diversity(self, text):
        words = text.split()

        if len(words) < 20:
            return False

        unique_ratio = len(set(words)) / len(words)

        return unique_ratio < 0.2