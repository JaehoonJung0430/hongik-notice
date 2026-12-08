"""notices.json 읽기, 출처별 갱신, 검증, 저장."""

from __future__ import annotations

import json
import os
import re
import tempfile
from copy import deepcopy
from pathlib import Path

# 정상이라면 게시판마다 100개 가까이 나온다.
# 이보다 적으면 사이트 구조가 바뀌었거나 오류 페이지를 받은 것으로 보고 기존 데이터를 지킨다.
MIN_ITEMS = 5

DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
NOTICE_KEYS = {"id", "source", "no", "title", "date", "url", "category", "pinned", "views"}


def empty() -> dict:
    return {"updated_at": None, "sources": {}, "notices": []}


def load(path: Path) -> dict:
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return empty()
    if not isinstance(data, dict) or not isinstance(data.get("notices"), list):
        raise ValueError(f"{path} 형식이 올바르지 않습니다")
    data.setdefault("sources", {})
    return data


def sort_notices(notices: list[dict]) -> list[dict]:
    # 작성일 최신순. 같은 날이면 글 번호(articleNo, 사이트 전체에서 증가)가 큰 쪽이 최신.
    # 고정 여부는 정렬에 쓰지 않는다.
    return sorted(notices, key=lambda n: (n["date"], n["no"]), reverse=True)


def apply_success(data: dict, source: dict, items: list[dict], now: str) -> dict:
    """출처 하나의 공지를 새로 받은 목록으로 교체한다."""
    if len(items) < MIN_ITEMS:
        raise ValueError(f"공지가 {len(items)}개만 파싱되어 결과를 버립니다 (최소 {MIN_ITEMS}개)")
    data = deepcopy(data)
    sid = source["id"]
    old = sort_notices([n for n in data["notices"] if n["source"] == sid])
    new = sort_notices(items)
    meta = data["sources"].setdefault(sid, {})
    meta.update({"label": source["label"], "url": source["url"], "count": len(new)})
    if new != old or not meta.get("updated_at"):
        meta["updated_at"] = now
    meta.pop("error", None)
    meta.pop("failing_since", None)
    data["notices"] = sort_notices([n for n in data["notices"] if n["source"] != sid] + new)
    return data


def apply_failure(data: dict, source: dict, error: str, now: str) -> dict:
    """수집 실패: 기존 공지는 그대로 두고 오류만 기록한다."""
    data = deepcopy(data)
    meta = data["sources"].setdefault(source["id"], {})
    meta.update({"label": source["label"], "url": source["url"]})
    meta.setdefault("count", sum(1 for n in data["notices"] if n["source"] == source["id"]))
    meta.setdefault("updated_at", None)
    meta["error"] = error[:300]
    meta.setdefault("failing_since", now)
    return data


def content_of(data: dict) -> dict:
    """변경 여부 비교용: 전체 updated_at은 빼고 본다."""
    return {k: v for k, v in data.items() if k != "updated_at"}


def validate(data: dict) -> None:
    errors = []
    ids = set()
    for i, n in enumerate(data.get("notices", [])):
        where = f"notices[{i}]"
        if set(n) != NOTICE_KEYS:
            errors.append(f"{where}: 키가 다릅니다 {sorted(set(n) ^ NOTICE_KEYS)}")
            continue
        if n["id"] in ids:
            errors.append(f"{where}: 중복 id {n['id']}")
        ids.add(n["id"])
        if n["source"] not in data["sources"]:
            errors.append(f"{where}: 알 수 없는 출처 {n['source']}")
        if not isinstance(n["title"], str) or not n["title"].strip():
            errors.append(f"{where}: 제목 없음")
        if not DATE_RE.match(str(n["date"])):
            errors.append(f"{where}: 날짜 형식 {n['date']!r}")
        if not str(n["url"]).startswith("https://"):
            errors.append(f"{where}: 절대 URL 아님 {n['url']!r}")
        if not isinstance(n["pinned"], bool):
            errors.append(f"{where}: pinned가 bool이 아님")
        if n["views"] is not None and not isinstance(n["views"], int):
            errors.append(f"{where}: views가 정수가 아님")
    if data.get("notices") != sort_notices(data.get("notices", [])):
        errors.append("notices가 최신순으로 정렬되어 있지 않습니다")
    if errors:
        raise ValueError("데이터 검증 실패:\n  " + "\n  ".join(errors[:20]))


def save(path: Path, data: dict) -> None:
    """임시 파일에 쓴 뒤 교체해서, 중간에 실패해도 기존 파일이 깨지지 않게 한다."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(data, ensure_ascii=False, indent=1) + "\n"
    fd, tmp = tempfile.mkstemp(dir=path.parent, suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(text)
        os.replace(tmp, path)
    except BaseException:
        os.unlink(tmp)
        raise
