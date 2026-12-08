from pathlib import Path

import pytest

from scraper.hongik import ParseError, canonical_url, normalize_date, parse_list

FIX = Path(__file__).parent / "fixtures"
UNIV = "https://www.hongik.ac.kr/kr/newscenter/notice.do"
CE_DEPT = "https://wwwce.hongik.ac.kr/wwwce/0401.do"
CE_JOB = "https://wwwce.hongik.ac.kr/wwwce/0402.do"


def read(name):
    return (FIX / name).read_text(encoding="utf-8")


def test_univ_list():
    items = parse_list(read("univ_list.html"), UNIV, "univ")
    assert len(items) == 10
    first = items[0]
    assert first["id"] == "univ:161340"
    assert first["date"] == "2026-12-08"
    assert first["category"] == "International Students/留学生"
    assert first["views"] == 106
    assert first["pinned"] is False
    # 다른 게시판으로 가는 절대 경로 링크는 그 경로를 유지
    assert first["url"] == "https://www.hongik.ac.kr/kr/education/notice-grad.do?mode=view&articleNo=161340"
    # "?mode=view&articleNo=..&article.offset=0.." 상대 링크는 목록 위치 파라미터를 버림
    second = items[1]
    assert second["url"] == "https://www.hongik.ac.kr/kr/newscenter/notice.do?mode=view&articleNo=161338"
    assert second["title"] == "[서울] 26학년도 동계방학 학생회관 공사에 따른 여학생휴게실 폐쇄 안내"


def test_ce_dept_list():
    items = parse_list(read("ce_dept_list.html"), CE_DEPT, "ce-dept")
    assert len(items) == 10
    assert items[0]["url"] == "https://wwwce.hongik.ac.kr/wwwce/0401.do?mode=view&articleNo=161301"
    assert items[0]["category"] is None
    assert all(isinstance(n["views"], int) for n in items)


def test_ce_job_list_has_no_views():
    items = parse_list(read("ce_job_list.html"), CE_JOB, "ce-job")
    assert len(items) == 10
    assert all(n["views"] is None for n in items)
    assert items[0]["title"].startswith("[쎄트렉아이] 2026년 12월 신입 채용")


def row(num, no, title="제목", date="2026.12.01"):
    return f"""
    <tr class="b-top-box"><td class="b-num-box">{num}</td><td class="b-td-left">
      <div class="b-title-box"><a href="?mode=view&articleNo={no}&article.offset=0"><span class="b-title">{title}</span></a>
      <div class="b-m-con"><span class="b-date">{date}</span></div></div></td></tr>"""


def page(*rows):
    return f'<div class="bn-list-common"><table><tbody>{"".join(rows)}</tbody></table></div>'


def test_pinned_row_is_marked_and_not_duplicated():
    html = page(row('<span class="b-notice">공지</span>', 5, "고정 공지"), row("12", 7), row("11", 5, "고정 공지"))
    items = parse_list(html, CE_DEPT, "ce-dept")
    assert [n["no"] for n in items] == [5, 7]
    assert items[0]["pinned"] is True
    assert items[1]["pinned"] is False


def test_skips_empty_and_broken_rows():
    html = page(
        '<tr><td colspan="5">등록된 글이 없습니다.</td></tr>',
        row("3", "abc"),  # articleNo가 숫자가 아님
        row("2", 9, date="날짜없음"),
        row("1", 10),
    )
    assert [n["no"] for n in parse_list(html, CE_DEPT, "ce-dept")] == [10]


def test_missing_table_raises():
    with pytest.raises(ParseError):
        parse_list("<html><body>점검 중입니다</body></html>", UNIV, "univ")


@pytest.mark.parametrize(
    "text,expected",
    [("2026.12.08", "2026-12-08"), (" 2026. 1. 5 ", "2026-01-05"), ("2026-03-09", "2026-03-09"), ("2026.13.01", None), ("", None)],
)
def test_normalize_date(text, expected):
    assert normalize_date(text) == expected


def test_canonical_url():
    assert canonical_url(CE_JOB, "?mode=view&articleNo=1&article.offset=20&articleLimit=10") == (
        "https://wwwce.hongik.ac.kr/wwwce/0402.do?mode=view&articleNo=1",
        1,
    )
    assert canonical_url(CE_JOB, "javascript:void(0)") is None
