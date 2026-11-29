from blogbot.history import History, is_duplicate, load_history, merge_remote_titles, save_history


def test_load_missing_returns_empty(tmp_path):
    h = load_history(tmp_path / "none.json")
    assert h.posts == []
    assert h.consecutive_failures == 0
    assert h.last_run is None


def test_load_corrupt_backs_up(tmp_path):
    p = tmp_path / "history.json"
    p.write_text("{broken", encoding="utf-8")
    h = load_history(p)
    assert h.posts == []
    assert (tmp_path / "history.json.bak").read_text(encoding="utf-8") == "{broken"


def test_roundtrip_korean(tmp_path):
    p = tmp_path / "history.json"
    h = History(posts=[{"title": "청년 지원금", "topic": "청년", "url": "u", "published_at": "t"}],
                consecutive_failures=1, last_run="2026-11-29T00:00:00")
    save_history(p, h)
    assert "청년" in p.read_text(encoding="utf-8")
    assert load_history(p) == h


def test_is_duplicate():
    h = History(posts=[{"title": "x", "topic": "청년도약계좌 신청 방법", "url": "", "published_at": ""}])
    assert is_duplicate("청년도약계좌 신청방법", h)
    assert not is_duplicate("근로장려금 신청 자격", h)


def test_merge_remote_titles():
    h = History(posts=[{"title": "A 제목", "topic": "A", "url": "", "published_at": ""}])
    merge_remote_titles(h, ["A 제목", "B 제목"])
    assert [p["title"] for p in h.posts] == ["A 제목", "B 제목"]


def test_duplicate_against_recovered_long_title():
    h = History()
    merge_remote_titles(h, ["청년도약계좌 신청 방법과 자격 조건 총정리 (2026년 기준)"])
    assert is_duplicate("청년도약계좌 신청 방법", h)


def test_load_invalid_utf8_backs_up(tmp_path):
    p = tmp_path / "history.json"
    p.write_bytes(b"\xff\xfe\x00bad")
    assert load_history(p).posts == []
    assert (tmp_path / "history.json.bak").exists()


def test_load_drops_non_dict_posts(tmp_path):
    p = tmp_path / "history.json"
    p.write_text('{"posts": ["x", {"title": "A", "topic": "A"}]}', encoding="utf-8")
    h = load_history(p)
    assert [x["title"] for x in h.posts] == ["A"]
    assert not is_duplicate("전혀 다른 주제", h)
