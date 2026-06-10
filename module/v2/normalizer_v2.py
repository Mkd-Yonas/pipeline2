"""
v2 Normalizer

raw doc → normalized doc + bucket_id

bucket_id 결정 전략 (LSH band):
  1. text에서 3-gram shingles 추출
  2. MinHash (num_perm 개 permutations) 계산 → sig[0..num_perm]
  3. 첫 band (sig[:BAND_SIZE]) 를 묶어 해시 → bucket_id
     → 단일 min() 대비 여러 값을 종합해 버킷 결정 (정밀도 향상)
"""

import hashlib
import re
import unicodedata
from typing import Optional

import numpy as np


# ── Shingle + MinHash (datasketch 없이 직접 구현) ─────────────────────────────
def _get_shingles(text: str, n: int = 3):
    """Character-level n-gram shingles"""
    tokens = text.split()
    return set(" ".join(tokens[i:i+n]) for i in range(max(1, len(tokens)-n+1)))


BAND_SIZE = 8  # 첫 band에 사용할 permutation 개수


def _minhash_bucket(text: str, num_buckets: int, num_perm: int = 128) -> int:
    """
    MinHash sig의 첫 band (sig[:BAND_SIZE])를 묶어 버킷 결정.
    단일 min() 대비 8개 값을 종합 → 비슷한 문서끼리 같은 버킷 정밀도 향상.
    datasketch 없이 numpy로 구현.
    """
    shingles = _get_shingles(text[:2000])  # 앞 2000자만 사용 (속도)
    if not shingles:
        # text가 너무 짧으면 전체 text hash로 fallback
        h = int(hashlib.sha256(text.encode("utf-8", errors="ignore")).hexdigest(), 16)
        return h % num_buckets

    # 각 shingle → hash 값 집합
    hashes = np.array([
        int(hashlib.sha256(s.encode("utf-8", errors="ignore")).hexdigest()[:8], 16)
        for s in shingles
    ], dtype=np.uint64)

    # num_perm 개의 random permutation: h(x) = (a*x + b) mod PRIME
    PRIME = (1 << 61) - 1
    rng = np.random.RandomState(42)
    a = rng.randint(1, PRIME, size=num_perm, dtype=np.uint64)
    b = rng.randint(0, PRIME, size=num_perm, dtype=np.uint64)

    # min hash per permutation
    sig = np.array([
        int(np.min((int(ai) * hashes + int(bi)) % PRIME))
        for ai, bi in zip(a, b)
    ], dtype=np.uint64)

    # 첫 band (BAND_SIZE개)를 묶어 해시 → 버킷 결정
    band = sig[:BAND_SIZE].tobytes()
    return int(hashlib.sha256(band).hexdigest()[:8], 16) % num_buckets


# ── Text 필드 추출 ─────────────────────────────────────────────────────────────
_TEXT_FIELD_CANDIDATES = [
    "text", "content", "body", "article", "passage",
    "abstract", "TEXT", "plain_text", "korean",
]

def extract_text(doc: dict, text_field: Optional[str] = None) -> Optional[str]:
    if text_field:
        val = doc.get(text_field)
        if isinstance(val, str) and val.strip():
            return val.strip()

    for field in _TEXT_FIELD_CANDIDATES:
        val = doc.get(field)
        if isinstance(val, str) and val.strip():
            return val.strip()

    return None


# ── URL 추출 ──────────────────────────────────────────────────────────────────
def extract_url(doc: dict) -> Optional[str]:
    for field in ("url", "URL", "source_url", "link", "uri"):
        val = doc.get(field)
        if isinstance(val, str) and val.strip():
            return val.strip()
    return None


# ── doc_id 생성 ───────────────────────────────────────────────────────────────
def make_doc_id(text: str, dataset: str) -> str:
    raw = f"{dataset}::{text[:500]}"
    return hashlib.sha256(raw.encode("utf-8", errors="ignore")).hexdigest()[:16]


# ── 정규화 ────────────────────────────────────────────────────────────────────
def normalize_text(text: str) -> str:
    text = unicodedata.normalize("NFC", text)
    text = re.sub(r"\r\n", "\n", text)
    text = re.sub(r"\r", "\n", text)
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{4,}", "\n\n\n", text)
    return text.strip()


# ── 메인 ──────────────────────────────────────────────────────────────────────
def normalize_and_bucket(
    raw_doc: dict,
    dataset_name: str,
    domain: str,
    num_buckets: int,
    num_perm: int,
    text_field: Optional[str] = None,
):
    """
    raw doc → (normalized_doc, bucket_id) or None (skip)

    Returns:
        (dict, int) if ok
        None if skip
    """
    text = extract_text(raw_doc, text_field)
    if not text:
        return None

    text = normalize_text(text)
    if not text:
        return None

    doc_id = make_doc_id(text, dataset_name)
    bucket_id = _minhash_bucket(text, num_buckets, num_perm)
    url = extract_url(raw_doc)

    normalized = {
        "id":      doc_id,
        "text":    text,
        "dataset": dataset_name,
        "domain":  domain,
    }
    if url:
        normalized["url"] = url

    return normalized, bucket_id
