import fasttext
from langdetect import detect
import random


class LanguageFilter:
    """
    언어 필터링 모듈
    """

    def __init__(self, model_path):
        """
        FastText language detection 모델 로드
        """

        try:
            self.model = fasttext.load_model(model_path)

        except Exception as e:
            raise RuntimeError(
                f"Failed to load FastText language model: {e}"
            )

    def detect_language(self, text):
        """
        FastText 기반 언어 감지
        """

        try:
            # 1. 길이 제한 (하드 컷)
            if len(text) > 300:
                start = random.randint(0, len(text) - 200)
                sample = text[start:start+200]
            else:
                sample = text

            # 2. 최소한의 cleaning만
            sample = sample.replace("\n", " ").replace("\t", " ").strip()

            # 3. fasttext 입력 축소
            prediction = self.model.predict(sample)

            lang = prediction[0][0].replace("__label__", "")
            confidence = float(prediction[1][0])

        except Exception:
            # 🔥 fallback도 샘플만 사용
            try:
                lang = detect(sample)
            except Exception:
                lang = "unknown"
            confidence = 0.5

        return lang, confidence

    def fallback(self, text):
        """
        FastText 실패 시 langdetect fallback
        """

        try:
            return detect(text)

        except Exception:
            return "unknown"