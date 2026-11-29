import pytest
import requests


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    """테스트 중 실제 HTTP 접속 금지."""

    def blocked(*a, **k):
        raise requests.ConnectionError("테스트 중 네트워크 차단")

    monkeypatch.setattr(requests, "head", blocked)
    monkeypatch.setattr(requests, "get", blocked)
