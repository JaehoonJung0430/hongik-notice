"""새 공지를 디스코드 채널에 보낸다 (웹훅).

    python -m scraper.notify OLD.json NEW.json            # 두 파일을 비교해 새 글만 전송
    python -m scraper.notify OLD.json NEW.json --dry-run  # 보내지 않고 내용만 출력
    python -m scraper.notify --test                        # 최근 공지 3개로 웹훅 연결 확인

웹훅 주소는 환경 변수 DISCORD_WEBHOOK_URL에서 읽는다. 없으면 아무것도 하지 않는다.
GitHub Actions에서는 저장소 Secret으로 넣는다.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import requests

DATA_PATH = Path(__file__).resolve().parent.parent / "docs" / "data" / "notices.json"
SITE_URL = os.environ.get("SITE_URL", "https://jaehoonjung0430.github.io/hongik-notice/")

RECENT_DAYS = 3     # 이보다 오래된 글은 새로 보이더라도 알리지 않는다 (삭제됐다 다시 보이는 글 등)
MAX_NOTIFY = 30     # 오래 멈췄다 재개될 때 폭탄 알림 방지
EMBEDS_PER_MESSAGE = 10  # 디스코드 제한

LABELS = {"univ": "학교", "ce-dept": "컴공", "ce-job": "취업인턴"}
COLORS = {"univ": 0x2A5BD7, "ce-dept": 0x0F8A5F, "ce-job": 0xC2560B}
WEEK = "월화수목금토일"
KST = timezone(timedelta(hours=9))

# docs/app.js 의 isSejong 과 같은 규칙. 화면과 마찬가지로 세종캠퍼스 공지는 알리지 않는다.
SEJONG_TITLE = re.compile(r"\[세종|\(세종|세종캠퍼스|세종/|^(\[[^\]]*\]\s*)?세종\s")


def is_sejong(n: dict) -> bool:
    return n["source"] == "univ" and ("세종" in (n.get("category") or "") or bool(SEJONG_TITLE.search(n["title"])))


def kst_today() -> date:
    return datetime.now(KST).date()


def find_new(old: dict, new: dict, today: date) -> list[dict]:
    """old에 없던 글 중 알릴 만한 것을 오래된 순으로 돌려준다."""
    old_ids = {n["id"] for n in old.get("notices", [])}
    # 처음 수집하는 출처는 전부 "새 글"이 되므로 알리지 않는다.
    known_sources = {n["source"] for n in old.get("notices", [])}
    cutoff = (today - timedelta(days=RECENT_DAYS)).isoformat()
    picked = [
        n for n in new.get("notices", [])
        if n["id"] not in old_ids
        and n["source"] in known_sources
        and n["date"] >= cutoff
        and not is_sejong(n)
    ]
    return sorted(picked, key=lambda n: (n["date"], n["no"]))


def _day(iso: str) -> str:
    d = date.fromisoformat(iso)
    return f"{d.month}월 {d.day}일 ({WEEK[d.weekday()]})"


def embed(n: dict) -> dict:
    footer = " · ".join(x for x in (n.get("category"), _day(n["date"])) if x)
    if n.get("pinned"):
        footer += " · 고정"
    return {
        "author": {"name": LABELS.get(n["source"], n["source"])},
        "title": n["title"][:256],
        "url": n["url"],
        "color": COLORS.get(n["source"], 0x16161A),
        "footer": {"text": footer[:2048]},
    }


def build_messages(notices: list[dict], heading: str | None = None) -> list[dict]:
    shown = notices[:MAX_NOTIFY]
    extra = len(notices) - len(shown)
    messages = []
    for i in range(0, len(shown), EMBEDS_PER_MESSAGE):
        msg = {
            "username": "홍익 공지",
            "avatar_url": SITE_URL + "icon-192.png",
            "embeds": [embed(n) for n in shown[i:i + EMBEDS_PER_MESSAGE]],
            "allowed_mentions": {"parse": []},
        }
        if i == 0:
            text = heading or f"새 공지 {len(notices)}개"
            if extra:
                text += f" (최근 {len(shown)}개만 표시, 나머지 {extra}개는 사이트에서)"
            msg["content"] = f"{text} · <{SITE_URL}>"
        messages.append(msg)
    return messages


def send(webhook: str, messages: list[dict], session=None, sleep=time.sleep) -> None:
    session = session or requests.Session()
    for i, msg in enumerate(messages):
        if i:
            sleep(1)
        for attempt in range(4):
            res = session.post(webhook, params={"wait": "true"}, json=msg, timeout=15)
            if res.status_code == 429 and attempt < 3:  # 속도 제한: 알려준 만큼 기다렸다 다시
                try:
                    wait = float(res.json().get("retry_after", 2))
                except ValueError:
                    wait = 2
                sleep(min(wait, 30) + 0.5)
                continue
            if res.status_code >= 400:
                raise RuntimeError(f"디스코드 전송 실패: HTTP {res.status_code} {res.text[:200]}")
            break


def load(path: Path) -> dict:
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {"notices": []}


def main(argv=None) -> int:
    p = argparse.ArgumentParser()
    p.add_argument("old", nargs="?", type=Path)
    p.add_argument("new", nargs="?", type=Path, default=DATA_PATH)
    p.add_argument("--dry-run", action="store_true", help="보내지 않고 출력만")
    p.add_argument("--test", action="store_true", help="최근 공지 3개로 웹훅 연결 확인")
    args = p.parse_args(argv)

    if args.test:
        recent = [n for n in load(args.new)["notices"] if not is_sejong(n)][:3]
        messages = build_messages(recent, heading="연결 테스트: 최근 공지 3개")
    else:
        if args.old is None:
            p.error("OLD.json 경로가 필요합니다 (또는 --test)")
        notices = find_new(load(args.old), load(args.new), kst_today())
        print(f"알릴 새 공지: {len(notices)}개")
        for n in notices:
            print(f"  [{LABELS.get(n['source'])}] {n['date']} {n['title']}")
        if not notices:
            return 0
        messages = build_messages(notices)

    if args.dry_run:
        print(json.dumps(messages, ensure_ascii=False, indent=1))
        return 0
    webhook = os.environ.get("DISCORD_WEBHOOK_URL", "").strip()
    if not webhook:
        print("DISCORD_WEBHOOK_URL이 설정되지 않아 건너뜁니다.")
        return 0
    try:
        send(webhook, messages)
    except Exception as e:
        print(f"::warning::{e}")
        return 1
    print(f"디스코드로 보냄: 메시지 {len(messages)}개")
    return 0


if __name__ == "__main__":
    sys.exit(main())
