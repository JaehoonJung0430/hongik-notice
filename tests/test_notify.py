from datetime import date

from scraper import notify

TODAY = date(2026, 12, 8)


def n(source, no, day="2026-12-08", title="제목", category=None, pinned=False):
    return {
        "id": f"{source}:{no}", "source": source, "no": no, "title": title, "date": day,
        "url": f"https://example.ac.kr/?mode=view&articleNo={no}", "category": category,
        "pinned": pinned, "views": None,
    }


def data(*notices):
    return {"notices": list(notices)}


def test_only_unseen_recent_posts_oldest_first():
    old = data(n("univ", 1), n("ce-job", 2))
    new = data(n("ce-job", 5, "2026-12-08"), n("univ", 4, "2026-12-07"), n("univ", 1), n("ce-job", 2))
    assert [x["id"] for x in notify.find_new(old, new, TODAY)] == ["univ:4", "ce-job:5"]


def test_first_run_of_a_source_is_silent():
    old = data(n("univ", 1))
    new = data(n("univ", 1), n("ce-dept", 9))  # ce-dept는 처음 수집됨
    assert notify.find_new(old, new, TODAY) == []
    assert notify.find_new(data(), new, TODAY) == []


def test_old_posts_reappearing_are_ignored():
    old = data(n("univ", 1))
    new = data(n("univ", 1), n("univ", 3, "2026-11-20"), n("univ", 4, "2026-12-05"))
    assert [x["id"] for x in notify.find_new(old, new, TODAY)] == ["univ:4"]


def test_sejong_posts_are_skipped():
    old = data(n("univ", 1))
    new = data(
        n("univ", 1),
        n("univ", 2, category="세종캠퍼스"),
        n("univ", 3, title="[세종캠퍼스] 시험감독 모집", category="일반"),
        n("univ", 4, title="[제26-56호] 세종 디자인컨버전스학부 구입", category="입찰"),
        n("univ", 5, title="세종대왕 탄신 기념 행사", category="일반"),  # 캠퍼스 표기가 아님
        n("univ", 6, title="장학 안내", category="장학"),
    )
    assert [x["no"] for x in notify.find_new(old, new, TODAY)] == [5, 6]


def test_messages_are_chunked_and_capped():
    items = [n("ce-job", i) for i in range(35)]
    msgs = notify.build_messages(items)
    assert [len(m["embeds"]) for m in msgs] == [10, 10, 10]
    assert "새 공지 35개" in msgs[0]["content"] and "나머지 5개" in msgs[0]["content"]
    assert "content" not in msgs[1]
    assert all(m["allowed_mentions"] == {"parse": []} for m in msgs)


def test_embed_fields():
    e = notify.embed(n("univ", 7, title="가" * 300, category="학사", pinned=True))
    assert e["author"]["name"] == "학교"
    assert len(e["title"]) == 256
    assert e["url"].endswith("articleNo=7")
    assert e["footer"]["text"] == "학사 · 12월 8일 (화) · 고정"


class FakeRes:
    def __init__(self, status, body=None):
        self.status_code, self._body, self.text = status, body or {}, str(body)

    def json(self):
        return self._body


class FakeSession:
    def __init__(self, responses):
        self.responses, self.posts = list(responses), []

    def post(self, url, **kw):
        self.posts.append(kw["json"])
        return self.responses.pop(0)


def test_send_retries_after_rate_limit():
    s = FakeSession([FakeRes(429, {"retry_after": 1.2}), FakeRes(200), FakeRes(200)])
    waits = []
    notify.send("https://hook", [{"a": 1}, {"b": 2}], session=s, sleep=waits.append)
    assert len(s.posts) == 3 and waits == [1.7, 1]


def test_send_raises_on_error():
    s = FakeSession([FakeRes(404, {"message": "Unknown Webhook"})])
    try:
        notify.send("https://hook", [{"a": 1}], session=s, sleep=lambda _: None)
    except RuntimeError as e:
        assert "404" in str(e)
    else:
        raise AssertionError("예외가 나야 함")


def test_main_without_webhook_does_nothing(tmp_path, monkeypatch, capsys):
    monkeypatch.delenv("DISCORD_WEBHOOK_URL", raising=False)
    monkeypatch.setattr(notify, "kst_today", lambda: TODAY)
    old, new = tmp_path / "old.json", tmp_path / "new.json"
    old.write_text('{"notices": [%s]}' % __import__("json").dumps(n("univ", 1)), encoding="utf-8")
    new.write_text('{"notices": [%s, %s]}' % tuple(__import__("json").dumps(x) for x in (n("univ", 2), n("univ", 1))), encoding="utf-8")
    assert notify.main([str(old), str(new)]) == 0
    out = capsys.readouterr().out
    assert "알릴 새 공지: 1개" in out and "건너뜁니다" in out
