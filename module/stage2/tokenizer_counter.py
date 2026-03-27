import sentencepiece as spm


class TokenCounter:
    """
    REQUIRED tokenizer 기반 token counter

    - tokenizer 없으면 즉시 실패
    - fallback 없음
    """

    def __init__(self, tokenizer_path="tokenizer/keural_tokenizer.model"):

        if not tokenizer_path:
            raise ValueError("tokenizer_path is required")

        try:
            self.sp = spm.SentencePieceProcessor()
            self.sp.load(tokenizer_path)

        except Exception as e:
            raise RuntimeError(
                f"[FATAL] Tokenizer load failed: {e}"
            )

    # =========================
    # count
    # =========================
    def count(self, text):

        if not text:
            return 0

        try:
            return len(self.sp.encode(text))

        except Exception as e:
            raise RuntimeError(
                f"[FATAL] Tokenization failed: {e}"
            )