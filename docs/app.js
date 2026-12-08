(() => {
  "use strict";

  const LABELS = { univ: "학교", "ce-dept": "컴공", "ce-job": "취업인턴" };
  const WEEK = ["일", "월", "화", "수", "목", "금", "토"];
  const STALE_HOURS = 36;

  const $ = (sel) => document.querySelector(sel);
  const els = {
    q: $("#q"),
    chips: [...document.querySelectorAll(".chip[data-filter]")],
    sejong: $("#sejong"),
    count: $("#count"),
    bar: $(".bar"),
    updated: $("#updated"),
    alerts: $("#alerts"),
    status: $("#status"),
    list: $("#list"),
  };

  const state = {
    notices: [],
    filter: read("filter", "all"),
    showSejong: read("showSejong", "0") === "1", // 기본은 세종캠퍼스 공지 숨김
    q: "",
  };
  if (!(state.filter in LABELS) && state.filter !== "all") state.filter = "all";

  function read(key, fallback) {
    try { return localStorage.getItem(key) ?? fallback; } catch { return fallback; }
  }
  function write(key, value) {
    try { localStorage.setItem(key, value); } catch { /* 사파리 사생활 보호 모드 등 */ }
  }

  function el(tag, cls, text) {
    const node = document.createElement(tag);
    if (cls) node.className = cls;
    if (text != null) node.textContent = text;
    return node;
  }

  // ---- 날짜 ----
  const kstToday = () => new Intl.DateTimeFormat("en-CA", { timeZone: "Asia/Seoul" }).format(new Date());

  function shiftDay(iso, days) {
    const [y, m, d] = iso.split("-").map(Number);
    const t = new Date(Date.UTC(y, m - 1, d + days));
    return t.toISOString().slice(0, 10);
  }

  function dayLabel(iso, today) {
    const [y, m, d] = iso.split("-").map(Number);
    const wd = WEEK[new Date(Date.UTC(y, m - 1, d)).getUTCDay()];
    const base = `${m}월 ${d}일 (${wd})`;
    if (iso === today) return `오늘 · ${base}`;
    if (iso === shiftDay(today, -1)) return `어제 · ${base}`;
    return y === Number(today.slice(0, 4)) ? base : `${y}년 ${base}`;
  }

  function formatStamp(isoStamp) {
    const t = new Date(isoStamp);
    if (Number.isNaN(t.getTime())) return "";
    const parts = Object.fromEntries(
      new Intl.DateTimeFormat("ko-KR", {
        timeZone: "Asia/Seoul", month: "numeric", day: "numeric", hour: "2-digit", minute: "2-digit", hourCycle: "h23",
      }).formatToParts(t).map((p) => [p.type, p.value])
    );
    return `${parts.month}월 ${parts.day}일 ${parts.hour}:${parts.minute}`;
  }

  // ---- 필터 ----
  const isSejong = (n) =>
    n.source === "univ" &&
    (/세종/.test(n.category || "") || /\[세종|\(세종|세종캠퍼스|세종\/|^(\[[^\]]*\]\s*)?세종\s/.test(n.title));

  const normalize = (s) => s.toLowerCase().replace(/\s+/g, "");

  function matches(n, terms) {
    if (!state.showSejong && isSejong(n)) return false;
    if (!terms.length) return true;
    const t = n._norm;
    return terms.every((term) => t.includes(term));
  }

  function currentTerms() {
    return state.q.trim().split(/\s+/).filter(Boolean).map(normalize);
  }

  // ---- 그리기 ----
  function renderChips(base) {
    const counts = { all: base.length };
    for (const n of base) counts[n.source] = (counts[n.source] || 0) + 1;
    for (const chip of els.chips) {
      const f = chip.dataset.filter;
      chip.setAttribute("aria-pressed", String(f === state.filter));
      chip.querySelector(".n").textContent = state.notices.length ? counts[f] || 0 : "";
    }
    els.sejong.checked = state.showSejong;
  }

  function renderItem(n) {
    const li = el("li", n.pinned ? "item pinned" : "item");
    const a = el("a");
    a.href = n.url;
    a.target = "_blank";
    a.rel = "noopener";
    const meta = el("span", "meta");
    meta.append(el("span", `src ${n.source}`, LABELS[n.source] || n.source));
    if (n.category) { meta.append(el("span", "dot")); meta.append(el("span", "cat", n.category)); }
    if (n.views != null) { meta.append(el("span", "dot")); meta.append(el("span", "views", `조회 ${n.views.toLocaleString("ko-KR")}`)); }
    if (n.pinned) meta.append(el("span", "pin", "고정"));
    a.append(meta, el("span", "title", n.title));
    li.append(a);
    return li;
  }

  function render() {
    const terms = currentTerms();
    const base = state.notices.filter((n) => matches(n, terms));
    renderChips(base);
    const shown = state.filter === "all" ? base : base.filter((n) => n.source === state.filter);

    els.list.replaceChildren();
    els.bar.hidden = !state.notices.length;
    els.count.textContent = `${shown.length.toLocaleString("ko-KR")}개`;
    if (!state.notices.length) return showStatus("아직 수집된 공지가 없습니다.");
    if (!shown.length) return showStatus(terms.length ? `‘${state.q.trim()}’ 검색 결과가 없습니다.` : "표시할 공지가 없습니다.");
    els.status.hidden = true;

    // 이미 작성일 최신순으로 정렬되어 있다. 고정 공지도 같은 순서에 둔다.
    const today = kstToday();
    const frag = document.createDocumentFragment();
    let ul = null;
    let lastDate = null;
    for (const n of shown) {
      if (n.date !== lastDate) {
        const sec = el("section", "day");
        sec.append(el("h2", null, dayLabel(n.date, today)));
        ul = el("ul");
        sec.append(ul);
        frag.append(sec);
        lastDate = n.date;
      }
      ul.append(renderItem(n));
    }
    els.list.append(frag);
  }

  function showStatus(text, retry) {
    els.status.hidden = false;
    els.status.replaceChildren(text);
    if (retry) {
      const b = el("button", null, "다시 시도");
      b.type = "button";
      b.addEventListener("click", load);
      els.status.append(b);
    }
  }

  function renderHeader(data) {
    const stamp = data.updated_at ? formatStamp(data.updated_at) : "";
    els.updated.textContent = stamp ? `${stamp} 업데이트` : "";
    const stale = data.updated_at && Date.now() - new Date(data.updated_at).getTime() > STALE_HOURS * 3600e3;
    els.updated.classList.toggle("stale", Boolean(stale));
    if (stale) els.updated.textContent += " · 최근 갱신 없음";

    els.alerts.replaceChildren();
    for (const [id, meta] of Object.entries(data.sources || {})) {
      if (!meta.error) continue;
      const since = meta.failing_since ? ` (${formatStamp(meta.failing_since)}부터)` : "";
      const msg = meta.count
        ? `${meta.label || LABELS[id]} 공지를 가져오지 못했습니다${since}. 이전에 받은 ${meta.count}개를 보여줍니다.`
        : `${meta.label || LABELS[id]} 공지를 가져오지 못했습니다${since}.`;
      els.alerts.append(el("p", "alert", msg));
    }
  }

  async function load() {
    showStatus("불러오는 중…");
    els.bar.hidden = true;
    try {
      const res = await fetch("data/notices.json", { cache: "no-cache" });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const data = await res.json();
      state.notices = (data.notices || []).map((n) => ({ ...n, _norm: normalize(n.title) }));
      renderHeader(data);
      render();
    } catch (e) {
      console.error(e);
      els.list.replaceChildren();
      els.bar.hidden = true;
      showStatus("공지를 불러오지 못했습니다.", true);
    }
  }

  // ---- 이벤트 ----
  for (const chip of els.chips) {
    chip.addEventListener("click", () => {
      state.filter = chip.dataset.filter;
      write("filter", state.filter);
      render();
    });
  }
  els.sejong.addEventListener("change", () => {
    state.showSejong = els.sejong.checked;
    write("showSejong", state.showSejong ? "1" : "0");
    render();
  });
  els.q.addEventListener("input", () => {
    state.q = els.q.value;
    render();
  });
  document.addEventListener("keydown", (e) => {
    if (e.key === "/" && document.activeElement !== els.q && !e.metaKey && !e.ctrlKey) {
      e.preventDefault();
      els.q.focus();
    } else if (e.key === "Escape" && document.activeElement === els.q) {
      els.q.value = "";
      state.q = "";
      render();
    }
  });

  renderChips([]);
  load();
})();
