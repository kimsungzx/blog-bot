"""테스트 공용 도우미."""
from blogbot.llm import LLMResult


class FakeLLM:
    """응답을 순서대로 돌려주는 가짜 Gemini. 항목이 Exception이면 raise."""

    def __init__(self, *responses):
        self.responses = list(responses)
        self.calls: list[tuple[str, bool]] = []

    def generate(self, prompt, grounding=False):
        self.calls.append((prompt, grounding))
        r = self.responses.pop(0)
        if isinstance(r, Exception):
            raise r
        return r if isinstance(r, LLMResult) else LLMResult(text=r)


def good_body(h2: int = 5, filler_chars: int = 2400, extra: str = "") -> str:
    """구조 기준을 만족하는 본문 HTML."""
    per = filler_chars // h2
    parts = ["<p>도입 문단입니다.</p>"]
    for i in range(h2 - 1):
        parts.append(f"<h2>소제목 {i + 1}</h2><p>{'가' * per}</p>")
    parts.append("<ul><li>항목 하나</li><li>항목 둘</li></ul>")
    parts.append(
        "<h2>자주 묻는 질문</h2><h3>Q1. 질문?</h3><p>답.</p><h3>Q2. 질문?</h3><p>답.</p>"
        f"<h3>Q3. 질문?</h3><p>답. {'나' * per}</p><p>요약: 정리합니다.</p>"
    )
    parts.append(extra)
    return "".join(parts)
