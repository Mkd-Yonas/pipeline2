from better_profanity import profanity
from detoxify import Detoxify
import random


class ToxicFilter:
    def __init__(self, sample_rate=0.05, max_length=512):
        profanity.load_censor_words()

        self.model = Detoxify("original")

        self.sample_rate = sample_rate   # 5%만 검사
        self.max_length = max_length     # 길이 제한


    def badword_filter(self, text):

        return profanity.contains_profanity(text)


    def toxicity_filter(self, text, threshold=0.9):

        # 0. cheap filter 먼저
        if not self.badword_filter(text):
            return False, 0.0

        # 1. 샘플링
        if random.random() > self.sample_rate:
            return False, 0.0

        # 2. 길이 제한
        text = text[:self.max_length]

        # 3. 모델
        score = self.model.predict(text)
        toxicity_score = score["toxicity"]

        return toxicity_score > threshold, toxicity_score

# from better_profanity import profanity
# import random

# # Korcen import
# from korcen import Korcen


# class ToxicFilter:
#     def __init__(self, sample_rate=0.0, max_length=512):
#         # 영어 욕설
#         profanity.load_censor_words()

#         # 한국어 욕설 (Korcen)
#         self.korcen = Korcen()

#         self.sample_rate = sample_rate   # 호환 유지
#         self.max_length = max_length

#         # 반복 감지 기준
#         self.repeat_threshold = 5


#     # -------------------------
#     # 1. fast badword filter
#     # -------------------------
#     def badword_filter(self, text):

#         text_lower = text.lower()

#         # 영어
#         if profanity.contains_profanity(text_lower):
#             return True

#         # 한국어
#         if self.korcen.check(text):
#             return True

#         return False


#     # -------------------------
#     # 2. lightweight toxicity
#     # -------------------------
#     def toxicity_filter(self, text, threshold=0.9):
#         """
#         기존 인터페이스 유지:
#         return (is_toxic, score)
#         """

#         # 길이 제한
#         text = text[:self.max_length]

#         words = text.lower().split()
#         if not words:
#             return False, 0.0

#         # -------------------------
#         # 1. 반복 spam 탐지
#         # -------------------------
#         counts = {}
#         for w in words:
#             counts[w] = counts.get(w, 0) + 1

#         max_repeat = max(counts.values())

#         if max_repeat >= self.repeat_threshold:
#             return True, 1.0

#         # -------------------------
#         # 2. 욕설 비율 기반
#         # -------------------------
#         bad_count = 0

#         for w in words:
#             if profanity.contains_profanity(w) or self.korcen.check(w):
#                 bad_count += 1

#         ratio = bad_count / len(words)

#         return ratio > 0.3, ratio
