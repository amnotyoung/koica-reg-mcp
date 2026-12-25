"""Compare office phrasing with links disabled and enabled on the same local index.

These are authored examples, not an independent sample of user traffic. The target
is a regulation, not necessarily the first or only valid article.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import duty_search
import koica_search as ks

CASES = [
    ("해외사무소에서 연수생 동창회 소식지를 내려고 합니다", "글로벌연수사업 규정"),
    ("사무소에서 귀국한 연수생들의 동창회 홈페이지를 관리해요", "글로벌연수사업 규정"),
    ("사무소가 수원기관과 초청 연수과정 기획을 협의하려면?", "글로벌연수사업 규정"),
    ("봉사단원이 임기를 연장하고 싶다고 합니다. 사무소는 무엇을 확인해야 하나요?", "해외봉사단파견 규정"),
    ("사무소에서 활동 중인 봉사단원의 근무지 변경을 승인할 수 있나요?", "해외봉사단파견 규정 시행세칙"),
    ("해외사무소에서 추진하는 민관협력사업의 예산을 경미하게 변경해도 돼?", "민관협력사업 규정"),
    ("민관협력사업 사후관리를 위해 사무소가 지원하는 사항은?", "민관협력사업 규정"),
    ("해외사무소에서 국제기구와 약정을 맺을 때 참고할 규정을 찾아줘", "국제기구사업 규정"),
    ("다자협력사업 집행계획의 초안은 사무소가 작성하나요?", "국제기구사업 규정"),
    ("해외사무소에서 프로젝트 분기별 추진현황을 본부에 보고하고 싶어", "국별협력사업 규정"),
    ("사무소에서 현지 법규를 조사해서 입찰 환경을 분석해야 합니다", "국제조달규정"),
    ("현지에서 사무소가 사업평가단의 활동을 지원하는 절차는?", "사업평가 규정"),
    ("프로젝트 사후관리 실시계획을 해외사무소에서 세우고 있어", "국별협력사업 사후관리지침"),
    ("사업 기자재가 도착했는데 사무소가 통관과 설치를 어디까지 도와야 해?", "대외무상협력사업에 관한 조달 및 계약규정 시행세칙"),
]


def main():
    off = duty_search.DutyIndex([])
    for label, index in [("off", off), ("all", None)]:
        ranks = []
        for query, expected in CASES:
            rows = ks.search(query, duty_index=index)
            if not rows or rows[0]["search_mode"] != "hybrid":
                raise RuntimeError(f"hybrid 결과 없음: {query}")
            rank = next((i for i, r in enumerate(rows, 1) if r["source"] == expected), 11)
            ranks.append(rank)
            print(label, rank if rank <= 10 else "MISS", query, "→", rows[0]["citation"])
        for n in (1, 3, 10):
            print(f"{label} Top {n}: {sum(r <= n for r in ranks)}/{len(ranks)}")


if __name__ == "__main__":
    main()
