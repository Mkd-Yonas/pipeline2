
import re


# ─────────────────────────────────────────
# PII 패턴 (Stage H)
# ─────────────────────────────────────────
PII_PATTERNS = {
    "korean_resident_num": re.compile(r"\d{6}-[1-4]\d{6}"),
    "korean_phone":        re.compile(r"01[016789]-\d{3,4}-\d{4}"),
    "email":               re.compile(r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}"),
    "credit_card":         re.compile(r"\d{4}[-\s]\d{4}[-\s]\d{4}[-\s]\d{4}"),
}


# ─────────────────────────────────────────
# Toxic 패턴 (Stage H)
# ─────────────────────────────────────────
TOXIC_PATTERNS = [

    # =========================
    # 1. 영어 욕설 (강력)
    # =========================
    re.compile(r"\b(fuck|fucking|fucked|fucker|motherfucker)\b", re.IGNORECASE),
    re.compile(r"\b(shit|bullshit|shithead)\b", re.IGNORECASE),
    re.compile(r"\b(bitch|bitches|son of a bitch)\b", re.IGNORECASE),
    re.compile(r"\b(asshole|assholes|dumbass|jackass)\b", re.IGNORECASE),
    re.compile(r"\b(bastard|bastards)\b", re.IGNORECASE),
    re.compile(r"\b(dick|dickhead|prick)\b", re.IGNORECASE),
    re.compile(r"\b(cunt|slut|whore)\b", re.IGNORECASE),
    re.compile(r"\b(kill yourself|kys|die bitch)\b", re.IGNORECASE),

    # =========================
    # 2. 한국어 욕설
    # =========================
    re.compile(r"(씨발|시발|병신|좆|존나|개새끼|미친놈|지랄|꺼져|죽어|니애미|창녀|애미|애비|ㅗ|씹|섹스|보지|자지|젖|마사지|스웨디시)", re.IGNORECASE),

    # =========================
    # 3. 스팸 / 광고 (영어)
    # =========================
    re.compile(r"(click here|buy now|limited offer|act now)", re.IGNORECASE),
    re.compile(r"(free money|get rich quick|make money fast)", re.IGNORECASE),
    re.compile(r"(earn \$?\d+|work from home|passive income)", re.IGNORECASE),
    re.compile(r"(subscribe now|sign up now|join now)", re.IGNORECASE),
    re.compile(r"(winner|you have won|claim your prize)", re.IGNORECASE),

    # =========================
    # 4. 스팸 / 광고 (한국어)
    # =========================
    re.compile(r"(무료체험|지금가입|즉시지급|당첨|클릭하세요)", re.IGNORECASE),
    re.compile(r"(대출|무직자대출|저금리|한도조회)", re.IGNORECASE),
    re.compile(r"(카지노|바카라|슬롯|도박)", re.IGNORECASE),

    # =========================
    # 5. 반복 문자 (완화)
    # =========================
    re.compile(r"(.)\1{5,}"),  # 6번 이상 반복

    re.compile(r"전화\s*번호\s*[|:]?", re.IGNORECASE), # DART 반복 패턴 
    re.compile(r"본점\s*소재지", re.IGNORECASE),
    re.compile(r"사업자\s*등록번호", re.IGNORECASE),
    re.compile(r"홈페이지\s*[|:]?", re.IGNORECASE),
    re.compile(r"법인\s*등록번호", re.IGNORECASE)
]


def remove_pii(text):
    # 주민번호 → 문서 제거
    if PII_PATTERNS["korean_resident_num"].search(text):
        return None

    # 카드번호 → 문서 제거
    if PII_PATTERNS["credit_card"].search(text):
        return None

    # 전화번호 → 마스킹
    text = PII_PATTERNS["korean_phone"].sub("[PHONE]", text)

    # 이메일 → 마스킹
    text = PII_PATTERNS["email"].sub("[EMAIL]", text)

    return text


def is_toxic(text):
    for pattern in TOXIC_PATTERNS:
        if pattern.search(text):
            return True
    return False


class ToxicFilter:
    def __init__(self, sample_rate=0.0, max_length=1024):
        # 인터페이스 유지용 (실제로 안 씀)
        self.sample_rate = sample_rate
        self.max_length = max_length

    def badword_filter(self, text):
        # 사용 안 하지만 인터페이스 유지
        return True

    def toxicity_filter(self, text, threshold=0.9):
        """
        기존 인터페이스 유지:
        return (is_toxic, score)
        """

        if not text:
            return False, 0.0

        text = text[:self.max_length]

        # 1. toxic 검사
        if is_toxic(text):
            return True, 1.0

        # 2. PII 검사
        cleaned = remove_pii(text)
        if cleaned is None:
            return True, 1.0

        return False, 0.0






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
