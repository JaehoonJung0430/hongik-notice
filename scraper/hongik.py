"""홍익대 공지 게시판 목록을 가져와 파싱한다.

학교 통합공지와 컴퓨터공학과 게시판은 같은 CMS를 쓴다.
목록 페이지(`?mode=list&articleLimit=N&article.offset=0`) 한 번이면 최근 N개를 받을 수 있다.

행 구조 (2026-12 확인):
    div.bn-list-common table tbody tr
      td.b-num-box            글 번호 (고정 공지는 숫자가 아닐 것으로 본다)
      span.b-mini-cate        분류 (학교 공지에만 있음)
      .b-title-box a[href]    ?mode=view&articleNo=161338&...
      span.b-title            제목
      span.hit                "조회수 106" (취업인턴 게시판에는 없음)
      span.b-date             "2026.12.08"
"""

from __future__ import annotations

import re
import time
from urllib.parse import parse_qs, urlencode, urljoin, urlsplit, urlunsplit

import requests
from bs4 import BeautifulSoup

LIST_LIMIT = 100
TIMEOUT = 20
RETRY_WAITS = (3, 10)  # 실패 시 재시도 전 대기(초)
USER_AGENT = "Mozilla/5.0 (compatible; hongik-notice/1.0; personal notice reader)"

SOURCES = [
    {"id": "univ", "label": "학교", "url": "https://www.hongik.ac.kr/kr/newscenter/notice.do"},
    {"id": "ce-dept", "label": "컴공", "url": "https://wwwce.hongik.ac.kr/wwwce/0401.do"},
    {"id": "ce-job", "label": "취업인턴", "url": "https://wwwce.hongik.ac.kr/wwwce/0402.do"},
]

DATE_RE = re.compile(r"(\d{4})\s*[.\-/]\s*(\d{1,2})\s*[.\-/]\s*(\d{1,2})")


class ParseError(Exception):
    pass


def fetch_list(url: str, session: requests.Session | None = None) -> str:
    """목록 페이지 HTML을 받는다. 일시적 실패는 두 번까지 재시도한다."""
    session = session or requests.Session()
    params = {"mode": "list", "articleLimit": LIST_LIMIT, "article.offset": 0}
    last_error: Exception | None = None
    for attempt in range(len(RETRY_WAITS) + 1):
        if attempt:
            time.sleep(RETRY_WAITS[attempt - 1])
        try:
            res = session.get(url, params=params, timeout=TIMEOUT, headers={"User-Agent": USER_AGENT})
            if res.status_code == 200:
                res.encoding = "utf-8"
                return res.text
            last_error = RuntimeError(f"HTTP {res.status_code}")
            if 400 <= res.status_code < 500 and res.status_code != 429:
                break  # 다시 시도해도 같은 결과
        except requests.RequestException as e:
            last_error = e
    raise RuntimeError(f"요청 실패: {url} ({last_error})")


def _text(el) -> str:
    return " ".join(el.get_text(" ", strip=True).split()) if el else ""


def normalize_date(text: str) -> str | None:
    m = DATE_RE.search(text or "")
    if not m:
        return None
    y, mo, d = (int(x) for x in m.groups())
    if not (1 <= mo <= 12 and 1 <= d <= 31):
        return None
    return f"{y:04d}-{mo:02d}-{d:02d}"


def canonical_url(page_url: str, href: str) -> tuple[str, int] | None:
    """상대 링크를 절대 URL로 바꾸고 목록 위치 같은 파라미터를 버린다."""
    absolute = urljoin(page_url, href)
    parts = urlsplit(absolute)
    no = parse_qs(parts.query).get("articleNo", [""])[0]
    if not no.isdigit():
        return None
    query = urlencode({"mode": "view", "articleNo": no})
    return urlunsplit((parts.scheme, parts.netloc, parts.path, query, "")), int(no)


def _is_pinned(row) -> bool:
    # 모든 행에 b-top-box 클래스가 붙어 있어서 그 클래스로는 구분할 수 없다.
    # 일반 글은 번호 칸이 숫자이므로, 숫자가 아니면(공지 아이콘/글자) 고정으로 본다.
    num = row.select_one("td.b-num-box")
    if num is not None and not _text(num).isdigit():
        return True
    classes = " ".join(row.get("class") or [])
    return "notice" in classes or row.select_one(".b-notice") is not None


def _views(row) -> int | None:
    hit = row.select_one("span.hit")
    if not hit:
        return None
    digits = re.sub(r"\D", "", _text(hit))
    return int(digits) if digits else None


def parse_list(html: str, page_url: str, source_id: str) -> list[dict]:
    soup = BeautifulSoup(html, "html.parser")
    table = soup.select_one("div.bn-list-common table")
    if table is None:
        raise ParseError("목록 테이블(div.bn-list-common table)을 찾지 못했습니다")

    by_no: dict[int, dict] = {}
    for row in table.select("tbody tr"):
        link = row.select_one(".b-title-box a[href]")
        if link is None:
            continue  # "등록된 글이 없습니다" 같은 행
        canon = canonical_url(page_url, link["href"])
        if canon is None:
            continue
        url, no = canon
        title = _text(row.select_one("span.b-title")) or _text(link)
        date = normalize_date(_text(row.select_one("span.b-date"))) or normalize_date(_text(row))
        if not title or not date:
            continue
        category = _text(row.select_one("span.b-mini-cate")) or None
        item = {
            "id": f"{source_id}:{no}",
            "source": source_id,
            "no": no,
            "title": title,
            "date": date,
            "url": url,
            "category": category,
            "pinned": _is_pinned(row),
            "views": _views(row),
        }
        if no in by_no:  # 고정 공지가 일반 목록에도 나오는 경우
            by_no[no]["pinned"] = by_no[no]["pinned"] or item["pinned"]
        else:
            by_no[no] = item
    return list(by_no.values())
