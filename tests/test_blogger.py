import pytest

from blogbot.blogger import BloggerClient, BloggerError
from blogbot.writer import Article

RT = "REFRESH-TOKEN-SECRET"


class Resp:
    def __init__(self, status=200, payload=None):
        self.status_code, self._payload = status, payload or {}

    def json(self):
        return self._payload


class FakeSession:
    def __init__(self, *responses):
        self.responses = list(responses)
        self.requests = []

    def request(self, method, url, **kw):
        self.requests.append((method, url, kw))
        return self.responses.pop(0)


def client(session, sleeps=None):
    return BloggerClient("cid", "csecret", RT, "123", session=session, sleep=(sleeps if sleeps is not None else []).append)


TOKEN = Resp(200, {"access_token": "AT", "expires_in": 3600})
ART = Article(title="제목", html="<p>본문</p>", labels=["정부지원금"])


def test_publish_sends_title_labels_returns_url():
    s = FakeSession(TOKEN, Resp(200, {"url": "https://blog/post1"}))
    assert client(s).publish(ART) == "https://blog/post1"
    method, url, kw = s.requests[1]
    assert method == "POST" and url.endswith("/blogs/123/posts/")
    assert kw["json"] == {"title": "제목", "content": "<p>본문</p>", "labels": ["정부지원금"]}
    assert kw["headers"]["Authorization"] == "Bearer AT"


def test_access_token_cached():
    s = FakeSession(TOKEN, Resp(200, {"url": "a"}), Resp(200, {"url": "b"}))
    c = client(s)
    c.publish(ART)
    c.publish(ART)
    assert sum("oauth2" in r[1] for r in s.requests) == 1


def test_invalid_grant_message():
    s = FakeSession(Resp(400, {"error": "invalid_grant"}))
    with pytest.raises(BloggerError) as ei:
        client(s).publish(ART)
    assert RT not in str(ei.value) and "setup-guide" in str(ei.value)


def test_recent_titles_parses_items():
    s = FakeSession(TOKEN, Resp(200, {"items": [{"title": "A"}, {"title": "B"}]}))
    assert client(s).recent_titles(20) == ["A", "B"]
    assert s.requests[1][2]["params"] == {"maxResults": 20, "fetchBodies": "false"}
    assert client(FakeSession(TOKEN, Resp(200, {}))).recent_titles() == []


def test_get_retries_on_5xx():
    sleeps = []
    s = FakeSession(TOKEN, Resp(503), Resp(200, {"items": [{"title": "A"}]}))
    assert client(s, sleeps).recent_titles() == ["A"]
    assert sleeps == [1]


def test_publish_error_raises_without_secret():
    s = FakeSession(TOKEN, Resp(403, {"error": {"message": "forbidden"}}))
    with pytest.raises(BloggerError) as ei:
        client(s).publish(ART)
    assert "403" in str(ei.value) and RT not in str(ei.value)


def test_publish_does_not_retry_post_and_detects_created_post():
    sleeps = []
    # 503 후 재시도하지 않고, 최근 글에서 같은 제목을 찾으면 성공으로 처리
    s = FakeSession(TOKEN, Resp(503), Resp(200, {"items": [{"title": "제목", "url": "https://blog/already"}]}))
    assert client(s, sleeps).publish(ART) == "https://blog/already"
    assert [r[0] for r in s.requests[1:]] == ["POST", "GET"]


def test_publish_5xx_not_created_raises():
    s = FakeSession(TOKEN, Resp(503), Resp(200, {"items": [{"title": "다른 글", "url": "u"}]}))
    with pytest.raises(BloggerError):
        client(s).publish(ART)


def test_all_titles_pages_through():
    s = FakeSession(
        TOKEN,
        Resp(200, {"items": [{"title": "A"}], "nextPageToken": "n1"}),
        Resp(200, {"items": [{"title": "B"}]}),
    )
    assert client(s).all_titles() == ["A", "B"]
    assert s.requests[2][2]["params"]["pageToken"] == "n1"
