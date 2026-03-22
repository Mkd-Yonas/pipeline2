class QuotaController:
    """
    Domain token quota 관리

    역할:
    - domain별 token 집계
    - 전체 token 집계
    - 진행률 계산
    - 경고 출력
    - quota 달성 여부 판단
    """

    def __init__(self, targets):

        # 목표 (domain별 target tokens)
        self.targets = targets

        # domain별 누적 토큰
        self.domain_tokens = {}

        # 전체 토큰
        self.total_tokens = 0

        # 경고 threshold
        self.warning_levels = [0.5, 0.75, 0.9, 0.95, 1.0]

        # 이미 출력한 경고
        self.triggered = {d: set() for d in targets}

    # =========================
    # 업데이트
    # =========================
    def update(self, domain, tokens):

        if domain not in self.domain_tokens:
            self.domain_tokens[domain] = 0

        self.domain_tokens[domain] += tokens
        self.total_tokens += tokens

        self._check_warning(domain)

    # =========================
    # warning 체크
    # =========================
    def _check_warning(self, domain):

        target = self.targets.get(domain)
        current = self.domain_tokens.get(domain, 0)

        if not target:
            return

        ratio = current / target

        for level in self.warning_levels:

            if ratio >= level and level not in self.triggered[domain]:

                percent = int(level * 100)

                print(
                    f"[WARNING] {domain} {percent}% "
                    f"({current:,} / {target:,})"
                )

                self.triggered[domain].add(level)

    # =========================
    # domain 완료 여부
    # =========================
    def is_full(self, domain):

        target = self.targets.get(domain)
        current = self.domain_tokens.get(domain, 0)

        if not target:
            return False

        return current >= target

    # =========================
    # 전체 완료 여부
    # =========================
    def is_all_full(self):

        for domain in self.targets:
            if not self.is_full(domain):
                return False

        return True

    # =========================
    # summary
    # =========================
    def summary(self):

        print("\n===== QUOTA SUMMARY =====")

        for domain, target in self.targets.items():

            current = self.domain_tokens.get(domain, 0)

            ratio = current / target if target else 0

            print(
                f"{domain}: {current:,} / {target:,} "
                f"({ratio:.2%})"
            )

        print(f"\nTOTAL TOKENS: {self.total_tokens:,}")
        print("=========================\n")

    # =========================
    # 상태 export (checkpoint용)
    # =========================
    def to_dict(self):
        return {
            "domain_tokens": self.domain_tokens,
            "total_tokens": self.total_tokens
        }

    # =========================
    # 상태 복구
    # =========================
    def load_state(self, state):

        if not state:
            return

        self.domain_tokens = state.get("domain_tokens", {})
        self.total_tokens = state.get("total_tokens", 0)

        # triggered 복구
        for d in self.domain_tokens:
            if d not in self.triggered:
                self.triggered[d] = set()