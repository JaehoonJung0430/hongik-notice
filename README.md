# 홍익 공지

홍익대학교 전체 공지와 컴퓨터공학과 공지(학과공지, 취업인턴)를 한 페이지에서 보는 개인용 서비스.
서버 없이 GitHub Actions가 매일 09:07·13:07·18:07(KST)에 공지를 모아 JSON으로 저장하고, GitHub Pages가 정적 페이지로 보여준다. 비용은 0원.

| 출처 | 게시판 | 화면 표시 |
|---|---|---|
| 학교 | https://www.hongik.ac.kr/kr/newscenter/notice.do | 학교 |
| 컴공 학과공지 | https://wwwce.hongik.ac.kr/wwwce/0401.do | 컴공 |
| 컴공 취업인턴 | https://wwwce.hongik.ac.kr/wwwce/0402.do | 취업인턴 |

## 화면

- 전체 / 학교 / 컴공 / 취업인턴 필터 (마지막 선택 기억)
- 제목 검색: 띄어쓰기를 무시하고, 여러 단어는 모두 포함된 글만 (`/` 키로 검색창 이동, `Esc`로 지우기)
- 세종캠퍼스 공지는 기본으로 숨긴다. 목록 위 `세종 포함`을 체크하면 보인다.
- 작성일 최신순, 날짜별로 묶어서 표시. 고정 공지는 `고정` 표시만 하고 순서는 바꾸지 않는다.
- 수집에 실패한 출처가 있으면 경고를 띄우고, 36시간 넘게 갱신이 없으면 업데이트 시각을 주황색으로 바꾼다.
- 화면 모드: 기본은 시스템 설정을 따르고, 헤더 오른쪽 버튼으로 자동 → 라이트 → 다크 전환 (선택 기억)
- 오늘 올라온 글은 빨간 날짜 헤더와 `NEW` 표시, 날짜 헤더는 스크롤 시 상단에 고정
- 홈 화면에 추가 가능

## 디스코드 알림

수집할 때 새 글이 있으면 디스코드 채널에 올린다. 웹훅 방식이라 봇 서버가 필요 없다.

- 지난 수집 이후 새로 생긴 글만 보낸다. 세종캠퍼스 공지는 화면과 마찬가지로 빼고, 3일보다 오래된 글은 다시 나타나도 보내지 않는다.
- 데이터 커밋이 성공한 뒤에만 보내므로 같은 글이 두 번 가지 않는다.
- 한 번에 최대 30개까지 보낸다. 오래 멈췄다가 재개될 때 알림이 쏟아지는 것을 막기 위해서다.

설정:

1. 디스코드 채널 **설정(톱니) → 연동 → 웹후크 → 새 웹후크** → **웹후크 URL 복사**
2. 저장소 **Settings → Secrets and variables → Actions → New repository secret**
   이름 `DISCORD_WEBHOOK_URL`, 값은 복사한 URL. 터미널에서는 `gh secret set DISCORD_WEBHOOK_URL -R <아이디>/hongik-notice`
3. **Actions → Update notices → Run workflow**에서 `디스코드 연결 테스트` 체크 후 실행하면 최근 공지 3개가 올라온다.

Secret이 없으면 알림 단계는 아무것도 하지 않고 넘어간다. 웹훅 주소는 비밀번호처럼 다룬다. 주소만 알면 누구나 그 채널에 글을 쓸 수 있다.

로컬에서 확인: `python -m scraper.notify 이전.json docs/data/notices.json --dry-run`

## 구조

```
.github/workflows/update.yml  매일 수집 → 검증 → 바뀌었으면 커밋 → Pages 배포
scraper/
  hongik.py   게시판 주소, 요청, HTML 파싱
  store.py    출처별 교체, 실패 시 보존, 검증, 저장
  main.py     실행 진입점
  notify.py   새 글을 디스코드 웹훅으로 전송
docs/         GitHub Pages로 배포되는 정적 사이트
  index.html, style.css, app.js, manifest.webmanifest, 아이콘
  data/notices.json
tests/        파서와 갱신 로직 테스트 (fixtures는 실제 목록 HTML 일부)
```

## 동작 방식

- 세 게시판 모두 같은 CMS를 쓴다. `?mode=list&articleLimit=100&article.offset=0` 요청 한 번으로 최근 100개를 받으므로, 실행 한 번에 요청은 3개뿐이다 (요청 사이 2초 간격, 실패 시 2회 재시도).
- 게시글 ID는 URL의 `articleNo`. 같은 글이 고정 공지와 일반 목록에 함께 나와도 하나로 합친다.
- 출처마다 받은 100개로 그 출처의 데이터를 통째로 교체한다. 새 글 추가, 제목·조회수 변경, 삭제된 글 정리가 따로 처리할 필요 없이 함께 된다. 데이터는 출처당 최근 100개만 유지한다.
- 한 출처가 실패하거나(네트워크 오류, HTTP 오류) 5개 미만만 파싱되면(사이트 개편 등) 그 출처의 기존 데이터는 그대로 두고 오류만 기록한다. 다른 출처는 정상 갱신한다.
- JSON은 내용이 바뀐 경우에만 다시 쓴다. 그래서 바뀐 게 없으면 커밋도 생기지 않는다. 조회수가 계속 바뀌므로 보통은 실행할 때마다 커밋된다.
- 날짜는 `YYYY-MM-DD`, 링크는 `https://…?mode=view&articleNo=N` 형태의 절대 URL로 통일한다.
- robots.txt(두 사이트 동일)는 `/_attach/`, `/_res/` 등만 막고 게시판 경로는 허용한다. 첨부파일이나 본문은 받지 않는다.

## 로컬 실행

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt

.venv/bin/python -m pytest -q          # 테스트
.venv/bin/python -m scraper.main       # 실제 수집 → docs/data/notices.json
.venv/bin/python -m scraper.main --check   # 저장된 JSON 검증만

python3 -m http.server -d docs 8000    # http://localhost:8000
```

`index.html`을 파일로 직접 열면 브라우저가 `data/notices.json` 요청을 막는다. 위처럼 서버로 연다.

## 배포 (처음 한 번)

1. GitHub에 **public** 저장소를 만들고 push한다. 무료 플랜에서 Pages를 쓰려면 public이어야 한다.
2. 저장소 **Settings → Pages → Build and deployment → Source**를 **GitHub Actions**로 바꾼다.
3. **Actions** 탭 → `Update notices` → **Run workflow**로 한 번 실행한다.
4. 실행이 끝나면 `https://<아이디>.github.io/<저장소>/`에서 확인한다.

모든 리소스를 상대 경로로 불러오므로 저장소 하위 경로에서도 그대로 동작한다.

워크플로가 실행되는 경우:

| 계기 | 하는 일 |
|---|---|
| 매일 00:07·04:07·09:07 UTC (= 09:07·13:07·18:07 KST), 30분 뒤 보조 실행 | 테스트 → 수집 → 검증 → 바뀌었으면 커밋 → 디스코드 알림 → 배포 |
| Actions 탭에서 수동 실행 | 위와 같음 |
| `docs/` 또는 워크플로 파일을 고쳐서 main에 push | 수집 없이 배포만 |

## 유지보수

- **업데이트 시각이 주황색이거나 `…가져오지 못했습니다` 경고가 뜨면** Actions 탭에서 최근 실행 로그를 본다. `[fail]` 줄에 원인이 나온다.
- **사이트 개편으로 파싱이 깨졌을 때**: `scraper/hongik.py` 맨 위 주석에 지금 쓰는 선택자가 정리되어 있다. 실제 페이지를 보고 `parse_list`의 선택자를 고친 뒤, `tests/fixtures/`의 HTML을 새 페이지로 바꾸고 테스트를 맞춘다.
- **게시판 추가**: 같은 CMS(주소가 `….do?mode=list` 형태)라면 `scraper/hongik.py`의 `SOURCES`에 한 줄 추가하고, `docs/app.js`의 `LABELS`, `docs/index.html`의 필터 버튼, `docs/style.css`의 출처 색상을 추가한다.
- **수집 시각 변경**: `.github/workflows/update.yml`의 `cron`을 바꾼다. UTC 기준이므로 KST에서 9시간을 뺀다. 지금은 `"7 0,4,9 * * *"`(09·13·18시 KST), 하루 한 번(09시)만 하려면 `"7 0 * * *"`.
- GitHub은 public 저장소에서 60일 동안 활동이 없으면 예약 실행을 끈다. 보통은 매일 데이터 커밋이 생기므로 문제없지만, 꺼졌다면 Actions 탭에서 다시 켠다.

## 알려진 한계

- 2026-12 확인 당시 세 게시판 모두 고정 공지가 없어서, 고정 공지의 실제 HTML은 확인하지 못했다. 번호 칸이 숫자가 아니면(`공지` 아이콘 등) 고정으로 판단하도록 만들어 두었다.
- 취업인턴 게시판은 조회수를 제공하지 않는다.
- 세종캠퍼스 판별은 분류(`세종캠퍼스`)와 제목 패턴(`[세종…]`, `(세종)`, `세종캠퍼스`, `세종/…`, 제목이 `세종 `으로 시작)으로 한다. 새로운 표기가 나오면 `docs/app.js`의 `isSejong`을 고친다.
- GitHub Actions 예약 실행은 몇 분에서 수십 분 늦어지거나 통째로 빠질 수 있다. 그래서 각 시각 30분 뒤에 보조 실행을 둔다. 두 번 돌아도 커밋과 알림은 중복되지 않는다.
