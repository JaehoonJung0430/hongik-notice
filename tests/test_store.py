import json
from pathlib import Path

import pytest

from scraper import main, store
from scraper.hongik import SOURCES

FIX = Path(__file__).parent / "fixtures"
HTML = {
    "univ": (FIX / "univ_list.html").read_text(encoding="utf-8"),
    "ce-dept": (FIX / "ce_dept_list.html").read_text(encoding="utf-8"),
    "ce-job": (FIX / "ce_job_list.html").read_text(encoding="utf-8"),
}
URL_TO_ID = {s["url"]: s["id"] for s in SOURCES}


def fake_fetch(fail=(), html=None):
    html = html or HTML

    def fetch(url):
        sid = URL_TO_ID[url]
        if sid in fail:
            raise RuntimeError("HTTP 503")
        return html[sid]

    return fetch


def run(path, fetch, now="2026-12-08T09:07:00+09:00"):
    return main.run(path, fetch=fetch, sleep=lambda s: None, now=lambda: now)


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def test_first_run_collects_all_sources(tmp_path):
    path = tmp_path / "notices.json"
    assert run(path, fake_fetch()) == 0
    data = load(path)
    store.validate(data)
    assert len(data["notices"]) == 30
    assert data["updated_at"] == "2026-12-08T09:07:00+09:00"
    assert {s: m["count"] for s, m in data["sources"].items()} == {"univ": 10, "ce-dept": 10, "ce-job": 10}


def test_sorted_newest_first_across_sources(tmp_path):
    path = tmp_path / "notices.json"
    run(path, fake_fetch())
    notices = load(path)["notices"]
    keys = [(n["date"], n["no"]) for n in notices]
    assert keys == sorted(keys, reverse=True)
    # 출처별로 뭉쳐 있지 않고 날짜에 따라 섞여 있어야 한다 (뭉쳐 있으면 경계가 2번뿐)
    switches = sum(a["source"] != b["source"] for a, b in zip(notices, notices[1:]))
    assert switches > 2


def test_one_source_failing_keeps_its_old_data(tmp_path):
    path = tmp_path / "notices.json"
    run(path, fake_fetch(), now="2026-12-07T09:07:00+09:00")
    before = [n for n in load(path)["notices"] if n["source"] == "ce-job"]

    assert run(path, fake_fetch(fail={"ce-job"})) == 0
    data = load(path)
    after = [n for n in data["notices"] if n["source"] == "ce-job"]
    assert after == before
    assert "HTTP 503" in data["sources"]["ce-job"]["error"]
    assert data["sources"]["ce-job"]["failing_since"] == "2026-12-08T09:07:00+09:00"
    assert "error" not in data["sources"]["univ"]


def test_all_sources_failing_leaves_file_untouched(tmp_path):
    path = tmp_path / "notices.json"
    run(path, fake_fetch())
    original = path.read_text(encoding="utf-8")
    # 전부 실패하면 종료 코드 1. 공지는 그대로이고 오류 기록만 추가된다.
    assert run(path, fake_fetch(fail={"univ", "ce-dept", "ce-job"})) == 1
    data = load(path)
    assert data["notices"] == json.loads(original)["notices"]
    assert all("error" in m for m in data["sources"].values())


def test_failure_on_first_run_does_not_crash(tmp_path):
    path = tmp_path / "notices.json"
    assert run(path, fake_fetch(fail={"univ"})) == 0
    data = load(path)
    assert data["sources"]["univ"]["count"] == 0
    assert len(data["notices"]) == 20


def test_layout_change_is_treated_as_failure(tmp_path):
    path = tmp_path / "notices.json"
    run(path, fake_fetch())
    broken = dict(HTML, univ='<div class="bn-list-common"><table><tbody></tbody></table></div>')
    run(path, fake_fetch(html=broken))
    data = load(path)
    assert sum(n["source"] == "univ" for n in data["notices"]) == 10
    assert "1개만" in data["sources"]["univ"]["error"] or "0개만" in data["sources"]["univ"]["error"]


def test_recovery_clears_error(tmp_path):
    path = tmp_path / "notices.json"
    run(path, fake_fetch(fail={"univ"}))
    run(path, fake_fetch())
    meta = load(path)["sources"]["univ"]
    assert "error" not in meta and "failing_since" not in meta


def test_unchanged_data_is_not_rewritten(tmp_path):
    path = tmp_path / "notices.json"
    run(path, fake_fetch(), now="2026-12-07T09:07:00+09:00")
    first = path.read_text(encoding="utf-8")
    run(path, fake_fetch(), now="2026-12-08T09:07:00+09:00")
    assert path.read_text(encoding="utf-8") == first  # 커밋할 변경 없음


def test_repeated_failure_does_not_change_file(tmp_path):
    path = tmp_path / "notices.json"
    run(path, fake_fetch(fail={"ce-job"}), now="2026-12-07T09:07:00+09:00")
    first = path.read_text(encoding="utf-8")
    run(path, fake_fetch(fail={"ce-job"}), now="2026-12-08T09:07:00+09:00")
    assert path.read_text(encoding="utf-8") == first


def test_new_post_and_updated_views_replace_old_snapshot(tmp_path):
    path = tmp_path / "notices.json"
    run(path, fake_fetch(), now="2026-12-07T09:07:00+09:00")
    changed = HTML["ce-dept"].replace("조회수 173", "조회수 999")
    run(path, fake_fetch(html=dict(HTML, **{"ce-dept": changed})))
    data = load(path)
    n = next(n for n in data["notices"] if n["id"] == "ce-dept:161301")
    assert n["views"] == 999
    assert data["sources"]["ce-dept"]["updated_at"] == "2026-12-08T09:07:00+09:00"
    assert data["sources"]["univ"]["updated_at"] == "2026-12-07T09:07:00+09:00"
    assert len({n["id"] for n in data["notices"]}) == len(data["notices"]) == 30


def test_validate_rejects_bad_data():
    data = {
        "updated_at": None,
        "sources": {"univ": {}},
        "notices": [
            {"id": "univ:1", "source": "univ", "no": 1, "title": "a", "date": "2026.12.01",
             "url": "/rel", "category": None, "pinned": False, "views": None},
        ],
    }
    with pytest.raises(ValueError) as e:
        store.validate(data)
    assert "날짜 형식" in str(e.value) and "절대 URL" in str(e.value)


def test_check_command(tmp_path):
    path = tmp_path / "notices.json"
    run(path, fake_fetch())
    assert main.check(path) == 0
