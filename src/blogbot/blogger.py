"""Blogger API v3 클라이언트 (OAuth refresh token 사용)."""
from __future__ import annotations

import logging
import time

import requests

from .writer import Article

log = logging.getLogger(__name__)

TOKEN_URL = "https://oauth2.googleapis.com/token"
API = "https://www.googleapis.com/blogger/v3"
RETRY_CODES = {429, 500, 502, 503}
BACKOFF = [1, 2, 4]


class BloggerError(Exception):
    """블로거 호출 실패. 메시지에 토큰·시크릿을 넣지 않는다.

    uncertain=True: 서버가 요청을 처리했는지 알 수 없는 실패(5xx, 429, 네트워크 오류).
    """

    def __init__(self, message: str, uncertain: bool = False):
        super().__init__(message)
        self.uncertain = uncertain


class BloggerClient:
    def __init__(self, client_id, client_secret, refresh_token, blog_id, session=None, sleep=time.sleep):
        self._cid, self._secret, self._rt = client_id, client_secret, refresh_token
        self.blog_id = blog_id
        self._s = session or requests.Session()
        self._sleep = sleep
        self._token: str | None = None
        self._token_exp = 0.0

    def access_token(self) -> str:
        if self._token and time.time() < self._token_exp - 60:
            return self._token
        try:
            r = self._s.request(
                "POST",
                TOKEN_URL,
                data={
                    "client_id": self._cid,
                    "client_secret": self._secret,
                    "refresh_token": self._rt,
                    "grant_type": "refresh_token",
                },
                timeout=30,
            )
        except requests.RequestException as e:
            raise BloggerError(f"토큰 발급 요청 실패 ({type(e).__name__})") from None
        data = _json(r)
        if r.status_code != 200 or "access_token" not in data:
            if data.get("error") == "invalid_grant":
                raise BloggerError("refresh token 만료/폐기: docs/setup-guide.md 4단계를 다시 진행하세요")
            raise BloggerError(f"토큰 발급 실패 (HTTP {r.status_code}, {data.get('error', '알 수 없음')})")
        self._token = data["access_token"]
        self._token_exp = time.time() + float(data.get("expires_in", 3600))
        return self._token

    def _api(self, method: str, path: str, retry: bool = True, **kw) -> dict:
        attempt = 0
        while True:
            headers = {"Authorization": f"Bearer {self.access_token()}"}
            try:
                r = self._s.request(method, f"{API}{path}", headers=headers, timeout=60, **kw)
            except requests.RequestException as e:
                raise BloggerError(f"블로거 요청 실패 ({type(e).__name__})", uncertain=True) from None
            if retry and r.status_code in RETRY_CODES and attempt < len(BACKOFF):
                log.warning("블로거 오류 %s, %s초 후 재시도", r.status_code, BACKOFF[attempt])
                self._sleep(BACKOFF[attempt])
                attempt += 1
                continue
            if r.status_code >= 400:
                msg = (_json(r).get("error") or {})
                msg = msg.get("message", "") if isinstance(msg, dict) else str(msg)
                raise BloggerError(
                    f"블로거 API 실패 (HTTP {r.status_code}) {msg}".strip(), uncertain=r.status_code in RETRY_CODES
                )
            return _json(r)

    def publish(self, a: Article) -> str:
        """글 발행. 중복 발행을 막기 위해 POST는 재시도하지 않는다.

        처리 여부가 불확실한 실패면 최근 글에 같은 제목이 생겼는지 확인해 성공으로 간주한다.
        """
        try:
            data = self._api(
                "POST",
                f"/blogs/{self.blog_id}/posts/",
                retry=False,
                json={"title": a.title, "content": a.html, "labels": a.labels},
            )
            return data.get("url", "")
        except BloggerError as e:
            if not e.uncertain:
                raise
            log.warning("발행 응답 불확실(%s), 실제로 발행됐는지 확인합니다", e)
            for it in self._posts_page(5).get("items", []):
                if it.get("title") == a.title:
                    log.info("이미 발행되어 있음을 확인했습니다")
                    return it.get("url", "")
            raise

    def _posts_page(self, n: int, page_token: str | None = None) -> dict:
        params = {"maxResults": n, "fetchBodies": "false"}
        if page_token:
            params["pageToken"] = page_token
        return self._api("GET", f"/blogs/{self.blog_id}/posts", params=params)

    def recent_titles(self, n: int = 20) -> list[str]:
        return [it["title"] for it in self._posts_page(n).get("items", []) if it.get("title")]

    def all_titles(self, max_pages: int = 50) -> list[str]:
        titles: list[str] = []
        token = None
        for _ in range(max_pages):
            data = self._posts_page(100, token)
            titles += [it["title"] for it in data.get("items", []) if it.get("title")]
            token = data.get("nextPageToken")
            if not token:
                break
        return titles


def _json(r) -> dict:
    try:
        d = r.json()
        return d if isinstance(d, dict) else {}
    except ValueError:
        return {}
