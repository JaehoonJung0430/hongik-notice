"""공지 수집 실행.

    python -m scraper.main            # 수집해서 docs/data/notices.json 갱신
    python -m scraper.main --check    # 저장된 JSON 검증만

종료 코드: 출처가 하나라도 성공하면 0, 전부 실패하면 1, 검증 실패면 2.
"""

from __future__ import annotations

import argparse
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests

from . import store
from .hongik import SOURCES, fetch_list, parse_list

DATA_PATH = Path(__file__).resolve().parent.parent / "docs" / "data" / "notices.json"
REQUEST_GAP = 2  # 요청 사이 간격(초)
KST = timezone(timedelta(hours=9))


def now_kst() -> str:
    return datetime.now(KST).isoformat(timespec="seconds")


def run(path: Path = DATA_PATH, fetch=None, sleep=time.sleep, now=now_kst) -> int:
    old = store.load(path)
    data = old
    session = requests.Session()
    fetch = fetch or (lambda url: fetch_list(url, session))
    stamp = now()
    succeeded = 0

    for i, source in enumerate(SOURCES):
        if i:
            sleep(REQUEST_GAP)
        try:
            items = parse_list(fetch(source["url"]), source["url"], source["id"])
            data = store.apply_success(data, source, items, stamp)
            succeeded += 1
            pinned = sum(n["pinned"] for n in items)
            print(f"[ok]   {source['label']}: {len(items)}개 (고정 {pinned}개)")
        except Exception as e:  # 한 출처가 실패해도 나머지는 계속
            data = store.apply_failure(data, source, f"{type(e).__name__}: {e}", stamp)
            kept = sum(1 for n in data["notices"] if n["source"] == source["id"])
            print(f"[fail] {source['label']}: {e} (기존 {kept}개 유지)")
            print(f"::warning::{source['label']} 수집 실패: {e}")

    store.validate(data)
    if store.content_of(data) != store.content_of(old) or not old.get("updated_at"):
        data["updated_at"] = stamp
        store.save(path, data)
        print(f"저장: {path} (공지 {len(data['notices'])}개)")
    else:
        print("변경 없음")
    return 0 if succeeded else 1


def check(path: Path = DATA_PATH) -> int:
    data = store.load(path)
    store.validate(data)
    missing = [s["label"] for s in SOURCES if not any(n["source"] == s["id"] for n in data["notices"])]
    if missing:
        raise ValueError(f"공지가 하나도 없는 출처: {', '.join(missing)}")
    print(f"검증 통과: 공지 {len(data['notices'])}개")
    return 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true", help="저장된 JSON 검증만 한다")
    parser.add_argument("--path", type=Path, default=DATA_PATH)
    args = parser.parse_args(argv)
    try:
        return check(args.path) if args.check else run(args.path)
    except ValueError as e:
        print(e, file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
