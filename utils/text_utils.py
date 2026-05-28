import re


def normalize_text(text):
    """
    텍스트 정규화
    """

    if text is None:
        return None

    # 문자열 변환
    if not isinstance(text, str):
        text = str(text)

    # 공백 정리
    text = text.strip()

    # 빈 문자열 제거
    if not text:
        return None

    # 줄바꿈 정리
    text = re.sub(r"\s+", " ", text)
    text = re.sub(r"[①-⑳]", "", text) # 법령 데이터 전용

    # 너무 짧은 텍스트 제거
    if len(text) < 10:
        return None

    return text