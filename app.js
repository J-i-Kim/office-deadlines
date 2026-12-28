(() => {
  const STORAGE_KEY = "kr_office_deadlines_v1";
  const THEME_KEY = "kr_office_theme_v1";
  const VISIT_KEY = "kr_office_last_visit_v1";
  const FILTER_KEY = "kr_office_filters_v1";
  const HOUR = 3600000;
  const DAY = 24 * HOUR;
  const KST = 9 * HOUR;
  const LIVE = window.LIVE_NOTICES || {};
  const loadedAt = Date.now();
  const $ = id => document.getElementById(id);

  // ---------- 필터 정의 ----------
  // key는 화면 id, state, URL에 함께 쓰임. unknown은 "공고문을 직접 봐야 아는 값"
  const same = (...labels) => labels.map(v => ({ key: v, label: v }));
  // 흔히 부르는 이름으로도 검색되게 함
  const NICKNAMES = {
    "한국전력공사": "한전", "한국수력원자력": "한수원", "한국수자원공사": "수공 K-water", "한국도로공사": "도공", "한국토지주택공사": "엘에이치",
    "인천국제공항공사": "인국공 인천공항", "국민건강보험공단": "건보 건보공단", "건강보험심사평가원": "심평원", "근로복지공단": "근복", "한국산업인력공단": "산인공 산인",
    "소상공인시장진흥공단": "소진공", "중소벤처기업진흥공단": "중진공", "대한무역투자진흥공사": "코트라", "한국장학재단": "장재",
    "신용보증기금": "신보", "기술보증기금": "기보", "한국주택금융공사": "주금공 HF", "주택도시보증공사": "허그", "예금보험공사": "예보", "한국무역보험공사": "무보 K-SURE",
    "서울교통공사": "서교공", "부산교통공사": "부교공", "시·도교육청": "교행", "우정사업본부": "우체국 계리직"
  };
  // 광주·전남은 전남광주통합특별시
  const AREAS = { "대구·경북": ["대구", "경북"], "부울경": ["부산", "울산", "경남"] };
  const REGION_GROUPS = { "특별시": ["서울", "세종", "광주·전남"], "광역시": ["부산", "대구", "인천", "대전", "울산"], "도": ["경기", "강원", "충북", "충남", "전북", "경북", "경남", "제주"] };
  const FILTERS = [
    { key: "category", options: same("국가직 공무원", "지방직 공무원", "교육행정·특수직렬", "공기업·공공기관", "금융공기업", "지방공기업", "정부·학교 사무직", "청년인턴"), get: i => [i.category] },
    { key: "exam", options: same("경영학", "회계학", "재무관리", "경제학", "세법", "행정학", "행정법", "헌법", "법학", "NCS", "PSAT", "국어", "영어", "한국사", "기타 과목", "전공시험 없음", "필기 없음", "확인 필요"), unknown: "확인 필요", get: i => i.examTags || ["확인 필요"] },
    { key: "bonus", options: [{ key: "yes", label: "가산 있음" }, { key: "pro", label: "전문자격만" }, { key: "no", label: "가산 없음" }, { key: "unknown", label: "확인 필요" }], unknown: "unknown", get: i => [i.bonusYn || "unknown"] },
    { key: "job", options: same("정규직", "무기계약직", "청년인턴", "계약직·기간제", "확인 필요"), unknown: "확인 필요", get: i => [i.jobType] },
    { key: "region", options: same("서울", "경기", "인천", "강원", "대전", "세종", "충남", "충북", "광주·전남", "전북", "대구", "경북", "부산", "울산", "경남", "제주", "확인 필요"), unknown: "확인 필요", get: i => regionsOf(i) },
    { key: "talent", options: [{ key: "대구·경북", label: "지역인재 대구·경북" }, { key: "부산", label: "지역인재 부산" }, { key: "울산·경남", label: "지역인재 울산·경남" }, { key: "비수도권", label: "지역인재 비수도권" }, { key: "그 밖의 지역", label: "지역인재 그 밖의 지역" }, { key: "공고문 확인", label: "지역인재 공고 확인" }], get: i => i.talent || [] },
    { key: "status", options: [{ key: "confirmed", label: "확정 일정" }, { key: "estimated", label: "예상 일정" }, { key: "rolling", label: "수시·날짜 미정" }], get: i => [i.status] }
  ];
  const QUICK = { account: ["exam", ["경영학", "회계학", "재무관리", "전공시험 없음"]], bonus: ["bonus", ["yes"]], temp: ["job", ["정규직", "무기계약직", "청년인턴", "계약직·기간제", "확인 필요"]] };
  const VIEWS = {
    all: () => true,
    open: (i, t) => t.phase === "open",
    soon: (i, t, now) => t.phase === "open" && calendarDays(now, t.endMs) <= 3,
    fresh: (i, t) => t.phase !== "past" && isFresh(i),
    starred: i => i.starred
  };

  // 근무지가 10곳 이상이면 사실상 전국 모집. 지방직 공무원은 시·도마다 따로 뽑으므로 그 지역 공고로 봄
  function isNationwide(item) {
    const list = item.regions || [];
    return list.includes("전국") || (list.length >= 10 && item.category !== "지방직 공무원");
  }

  // 전국 모집은 어느 지역을 골라도 보여야 함
  function regionsOf(item) {
    const list = item.regions || ["확인 필요"];
    return list.includes("전국") ? FILTERS.find(f => f.key === "region").options.map(o => o.key) : list;
  }

  const emptyFilters = () => Object.fromEntries(FILTERS.map(f => [f.key, new Set()]));

  // 계약직은 고용 형태에서 직접 골랐을 때만 보임. 즐겨찾기와 직접 추가한 공고는 숨기지 않음
  const hiddenByDefault = (f, item) => f.key === "job" && item.jobType === "계약직·기간제" && !item.starred && !String(item.id).startsWith("custom-");

  // 같은 줄은 "또는", 다른 줄끼리는 "그리고". 아무것도 안 고른 줄은 제한 없음
  function passes(item, filters, skipKey) {
    return FILTERS.every(f => f.key === skipKey || (filters[f.key].size ? f.get(item).some(v => filters[f.key].has(v)) : !hiddenByDefault(f, item)));
  }

  // ---------- 저장 ----------
  // 폰에는 사용자가 바꾼 것만 저장. 전체 목록을 저장하면 data.js에서 고친 날짜가 반영되지 않음
  function loadUser() {
    const empty = { starred: [], edited: {}, deleted: [] };
    try {
      return { ...empty, ...JSON.parse(localStorage.getItem(STORAGE_KEY) || "{}") };
    } catch (e) {
      console.warn("저장된 내용을 읽지 못함:", e);
      return empty;
    }
  }

  function buildItems(defaults, liveCards, saved) {
    // 직접 조사한 카드와 같은 자동 수집 공고는 숨김. 마감일이 달라졌으면 연장됐을 수 있어 둘 다 보여 줌
    const replaced = new Set(defaults.filter(i => i.replaces && i.end).map(i => `${i.replaces} ${i.end.slice(0, 10)}`));
    const base = [...defaults, ...liveCards.filter(i => !replaced.has(`${i.id} ${i.end.slice(0, 10)}`))];
    const baseIds = new Set(base.map(i => i.id));
    const own = Object.values(saved.edited).filter(i => !baseIds.has(i.id));
    return [...own, ...base.map(i => saved.edited[i.id] || i)]
      .filter(i => !saved.deleted.includes(i.id))
      .map(i => ({ ...i, starred: saved.starred.includes(i.id) }));
  }

  const currentItems = () => buildItems(window.DEFAULT_DEADLINES || [], LIVE.cards || [], user);

  function saveUser() {
    try {
      localStorage.setItem(STORAGE_KEY, JSON.stringify(user));
    } catch (e) {
      alert("저장하지 못했습니다. 브라우저 저장 공간을 확인해 주세요.");
    }
    items = currentItems();
    render();
  }

  let user = loadUser();
  let items = currentItems();
  const state = { view: "all", filters: emptyFilters(), search: "", sort: "deadline" };

  // 지난 방문 이후 들어온 공고. 첫 방문이면 최근 3일
  const lastVisit = Number(localStorage.getItem(VISIT_KEY)) || loadedAt - 3 * DAY;
  localStorage.setItem(VISIT_KEY, String(loadedAt));
  const isFresh = item => Boolean(item.seenAt) && Date.parse(item.seenAt) > lastVisit;

  // ---------- URL ----------
  function loadStateFromURL() {
    // 홈 화면 아이콘은 늘 첫 주소로 열리므로 마지막에 고른 필터를 되살림
    const params = new URLSearchParams(location.search || localStorage.getItem(FILTER_KEY) || "");
    FILTERS.forEach(f => {
      const valid = f.options.map(o => o.key);
      state.filters[f.key] = new Set((params.get(f.key) || "").split(",").filter(v => valid.includes(v)));
    });
    if (Object.hasOwn(VIEWS, params.get("view") || "")) state.view = params.get("view");
    state.search = params.get("q") || "";
    $("search-input").value = state.search;
  }

  function syncURL() {
    const params = new URLSearchParams();
    FILTERS.forEach(f => state.filters[f.key].size && params.set(f.key, [...state.filters[f.key]].join(",")));
    const picked = params.toString();
    if (state.view !== "all") params.set("view", state.view);
    if (state.search.trim()) params.set("q", state.search.trim());
    const qs = params.toString();
    try {
      history.replaceState(null, "", qs ? `?${qs}` : location.pathname);
      localStorage.setItem(FILTER_KEY, picked);
    } catch (_) {
      // file://로 열면 브라우저에 따라 막힘. 기능에는 영향 없음
    }
  }

  function update() {
    syncURL();
    render();
  }

  // ---------- 시간 ----------
  const pad2 = n => String(n).padStart(2, "0");
  const dayStart = ms => Math.floor((ms + KST) / DAY) * DAY - KST;
  const calendarDays = (from, to) => (dayStart(to) - dayStart(from)) / DAY;
  // 예상 일정과 마감 시각을 모르는 공고는 날짜까지만 믿을 수 있음
  const isDateOnly = item => item.dateOnly || item.status === "estimated";

  function formatDate(ms, withTime = false) {
    const d = new Date(ms + KST);
    const date = `${d.getUTCMonth() + 1}월 ${d.getUTCDate()}일(${"일월화수목금토"[d.getUTCDay()]})`;
    return withTime ? `${date} ${pad2(d.getUTCHours())}:${pad2(d.getUTCMinutes())}` : date;
  }

  function formatFull(iso, dateOnly) {
    const ms = Date.parse(iso);
    // 시작 시각이 0시면 수집처가 시각을 주지 않은 것
    return `${new Date(ms + KST).getUTCFullYear()}년 ${formatDate(ms, !dateOnly && !iso.includes("T00:00"))}`;
  }

  function clock(ms) {
    const s = Math.max(0, Math.floor(ms / 1000));
    const days = Math.floor(s / 86400);
    const time = `${pad2(Math.floor(s / 3600) % 24)}:${pad2(Math.floor(s / 60) % 60)}:${pad2(s % 60)}`;
    return days ? `${days}일 ${time}` : time;
  }

  // phase: open(확정·기간 안) upcoming(확정·시작 전) expected(예상) rolling(수시) past(지남)
  function getTiming(item, now) {
    const startMs = Date.parse(item.start);
    const endMs = Date.parse(item.end);
    if (item.status === "rolling" || Number.isNaN(endMs)) return { phase: "rolling", sortMs: Infinity };
    if (now > endMs) return { phase: "past", startMs, endMs, sortMs: endMs };
    if (item.status === "estimated") return { phase: "expected", startMs, endMs, sortMs: startMs };
    if (now < startMs) return { phase: "upcoming", startMs, endMs, sortMs: startMs };
    return { phase: "open", startMs, endMs, sortMs: endMs };
  }

  // 마감 시각을 모르면 마감일 0시까지 셈. 실제보다 여유 있게 보여 마감을 놓치는 일을 막기 위함
  function countdown(item, t, now) {
    if (t.phase === "rolling") return { label: "접수일 미정", value: "공고 확인 필요", sub: "", level: "rolling" };
    if (t.phase === "past") return { label: item.status === "estimated" ? "예상 시기 지남" : "마감", value: formatDate(t.endMs), sub: "", level: "past" };

    const period = `${formatDate(t.startMs)} ~ ${formatDate(t.endMs)}`;
    if (t.phase === "expected") {
      const left = dayStart(t.startMs) - now;
      return left > 0
        ? { label: "예상 접수일까지", value: clock(left), sub: `${period} 예상`, level: "expected" }
        : { label: "예상 접수 기간", value: "공고 떴는지 확인", sub: `${period} 예상`, level: "expected" };
    }
    if (t.phase === "upcoming") {
      const target = item.dateOnly ? dayStart(t.startMs) : t.startMs;
      return { label: item.event ? "행사 시작까지" : "접수 시작까지", value: clock(target - now), sub: `${formatDate(t.startMs, !item.dateOnly && t.startMs !== dayStart(t.startMs))} 시작 · ${formatDate(t.endMs)} ${item.event ? "끝" : "마감"}`, level: "upcoming" };
    }

    const days = calendarDays(now, t.endMs);
    const level = days <= 1 ? "hot" : days <= 3 ? "warm" : "calm";
    if (!item.dateOnly) return { label: "마감까지", value: clock(t.endMs - now), sub: `${formatDate(t.endMs, true)} 마감`, level };
    if (days > 0) return { label: "마감일까지", value: clock(dayStart(t.endMs) - now), sub: `${formatDate(t.endMs)} 마감, 시각은 공고 확인`, level };
    return { label: "마감 시각은 공고 확인", value: "오늘 마감", sub: "", level };
  }

  // ---------- 카드 ----------
  function escapeHtml(str) {
    return String(str ?? "").replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
  }

  // 불러온 백업 파일에 javascript: 링크가 들어 있어도 실행되지 않게 함
  function safeUrl(url) {
    return /^https?:\/\//i.test(url || "") ? escapeHtml(url) : "#";
  }

  const link = (url, label, cls) => `<a class="${cls}" href="${safeUrl(url)}" target="_blank" rel="noopener noreferrer">${label}</a>`;
  // pro: 변호사·회계사·세무사 등 전문자격만 가산. 컴활 등으로 받는 가산과 섞이면 오해하므로 나눔
  const BONUS_LABEL = { yes: "가산 있음", pro: "전문자격만 가산", no: "가산 없음", unknown: "가산 확인 필요" };

  function regionText(item) {
    const list = item.regions || ["확인 필요"];
    if (list[0] === "확인 필요") return "공고 확인";
    return list.join(", ");
  }

  // 긴 설명을 문장마다 한 줄로 나눔. 괄호 안과 날짜(2027. 1. 5)의 점에서는 나누지 않음
  function toLines(text) {
    return String(text || "")
      .replace(/([^\d.\s]|\d[.:]\d+|\d\d)\.\s+(?=[가-힣A-Z"'‘“<[])(?![^(]*\))/g, "$1\n")
      .replace(/ · (?![^(]*\))/g, "\n")
      .replace(/\s+(?=[□○ㅇ◦※] )/g, "\n")
      .split("\n").map(l => l.trim().replace(/([^\d])\.$/, "$1")).filter(Boolean);
  }

  // 접수 기간에 이미 나온 날짜와 조사 메모는 뺌. 비공식 자료라는 경고는 남김
  function noteLines(item) {
    const dated = Boolean(item.start && item.end);
    return toLines((item.periodNote || "").replace(/,? ?\(?(?:공고에 시작 시각 없음|시작 시각은 공고에 없음)(?=\))\)?/g, m => (m.startsWith(",") ? ")" : "")))
      .map(l => (dated ? l.replace(/^예상: [^(]*(?:\([월화수목금토일]\)[^(]*)*\((20\d\d년.*)\)$/, "$1") : l))
      .filter(l => !(dated && /^(?:확정:|접수) [\d.:~\s()월화수목금토일]+$/.test(l)))
      .filter(l => !/^(?:공식 원문 확인|공식 공고문 이미지 확인|출처: 공고문 원문|시작 시각은 확인 못 함|추정$)/.test(l));
  }

  // 필기 과목에 이미 나온 내용만 되풀이하는 줄은 뺌
  function processLines(item) {
    const words = l => (l.match(/\d+|[가-힣A-Za-z]{2,}/g) || []).map(w => w.replace(/(..)(?:은|는|만|에|이|과|와)$/, "$1"));
    const all = toLines(item.process);
    const seen = item.exam ? `${item.exam.join(" ")} 필기 문항 또는 ${all[0]}` : "";
    return all.filter((l, n) => !n || !words(l).every(w => seen.includes(w)));
  }

  function linesHtml(lines) {
    if (lines.length < 2) return escapeHtml(lines[0] || "공고문 확인");
    return `<ul class="lines">${lines.map(l => `<li>${escapeHtml(l)}</li>`).join("")}</ul>`;
  }

  function examHtml(item) {
    const tags = (item.examTags || []).filter(t => t !== "확인 필요");
    if (tags[0] === "필기 없음") return "필기시험 없음";
    const lines = item.exam || (tags.length ? [tags.join(", "), "문항 수, 시간은 공고문 확인"] : ["공고문에서 확인하세요."]);
    const note = item.exam && item.status !== "confirmed" ? "지난 공고 기준이라 바뀔 수 있어요." : "";
    return `<ul class="exam-list">${lines.map(l => `<li>${escapeHtml(l)}</li>`).join("")}</ul>${note}`;
  }

  function countHtml(c) {
    return `<span class="count-label">${c.label}</span><strong class="count-value">${c.value}</strong><span class="count-sub">${c.sub}</span>`;
  }

  function buildCard(item, now) {
    const t = getTiming(item, now);
    const c = countdown(item, t, now);
    const bonus = BONUS_LABEL[item.bonusYn] ? item.bonusYn : "unknown";
    const tags = [
      `<span class="tag">${escapeHtml(item.category)}</span>`,
      item.jobType && item.jobType !== item.category && item.jobType !== "확인 필요" ? `<span class="tag">${escapeHtml(item.jobType)}</span>` : "",
      item.status === "estimated" ? `<span class="tag tag-expected">예상 · 지난 공고 기준</span>` : "",
      item.status === "rolling" ? `<span class="tag">지난 공고 기준</span>` : "",
      isFresh(item) ? `<span class="tag tag-new">NEW</span>` : "",
      ...(item.talent || []).map(t => `<span class="tag tag-talent">지역인재 ${escapeHtml(t)}</span>`),
      /지원 대상 제한/.test(item.bachelorReq) ? `<span class="tag tag-warn">지원 대상 제한</span>` : "",
      /제한한 직무 있음/.test(item.bachelorReq) ? `<span class="tag tag-warn">일부 직무 대상 제한</span>` : "",
      /응시 요건인 직무 있음/.test(item.bachelorReq) ? `<span class="tag tag-warn">자격증 필수 직무 있음</span>` : "",
      /거주(?:지|·학교)? (?:제한|요건)(?! ?없|을 두지)/.test(item.bachelorReq) ? `<span class="tag tag-warn">거주 요건 확인</span>` : "",
      /경력·자격증 요건/.test(item.bachelorReq) ? `<span class="tag tag-warn">경력·자격 요건 확인</span>` : "",
      user.edited[item.id] ? `<span class="tag tag-edited">직접 수정</span>` : "",
      item.sourceType === "secondary" ? `<span class="tag tag-warn">비공식 자료 기준</span>` : ""
    ].join("");
    const exams = (item.examTags || ["확인 필요"])
      .map(e => `<button type="button" class="exam ${state.filters.exam.has(e) ? "on" : ""}" data-exam="${escapeHtml(e)}" aria-pressed="${state.filters.exam.has(e)}">${e === "확인 필요" ? "공고 확인" : escapeHtml(e)}</button>`)
      .join("");
    const sources = (item.sourceUrls || []).map((u, n) => link(u, `출처 ${n + 1}`, "source")).join(" ");
    const period = item.start && item.end
      ? `${item.event ? "행사 기간" : item.auto ? "공고 기간" : item.status === "estimated" ? "예상 접수" : "접수 기간"} ${formatFull(item.start, isDateOnly(item))} ~ ${formatFull(item.end, isDateOnly(item))}`
      : "";

    const notes = noteLines(item);
    const card = document.createElement("article");
    card.className = `card level-${c.level}`;
    card.innerHTML = `
      <div class="card-top">
        <div class="tags">${tags}</div>
        <button class="star ${item.starred ? "on" : ""}" type="button" data-act="star" aria-label="즐겨찾기" aria-pressed="${item.starred}">${item.starred ? "★" : "☆"}</button>
      </div>
      <h3>${link(item.url, escapeHtml(item.agency), "agency")}</h3>
      <p class="role">${escapeHtml(item.role)}</p>
      <div class="count">${countHtml(c)}</div>
      ${item.caution ? `<p class="caution">${escapeHtml(item.caution)}</p>` : ""}
      <dl class="facts">
        <div class="fact"><dt>자격증</dt><dd><span class="bonus bonus-${bonus}">${BONUS_LABEL[bonus]}</span></dd></div>
        <div class="fact"><dt>필기</dt><dd>${exams}</dd></div>
        <div class="fact"><dt>지역</dt><dd>${escapeHtml(regionText(item))}</dd></div>
      </dl>
      <details class="more">
        <summary>자세히</summary>
        <dl>
          <dt>필기 과목</dt><dd>${examHtml(item)}</dd>
          <dt>전형 절차</dt><dd>${linesHtml(processLines(item))}</dd>
          <dt>지원 자격</dt><dd>${linesHtml(toLines(item.bachelorReq))}</dd>
          <dt>자격증 가산</dt><dd>${linesHtml(toLines(item.bonus).map(l => l.replace(/^가산: /, "")))}</dd>
          ${item.talent ? `<dt>지역인재</dt><dd>${linesHtml(toLines(item.talentNote || "사는 곳이 아니라 최종 학교 위치 기준. 적용 분야, 비율, 방식은 공고문 확인"))}</dd>` : ""}
          ${period ? `<dt>기간</dt><dd>${period}</dd>` : ""}
          ${notes.length ? `<dt>일정 참고</dt><dd>${linesHtml(notes)}</dd>` : ""}
          ${sources ? `<dt>출처</dt><dd>${sources}</dd>` : ""}
        </dl>
        <button class="btn btn-small" type="button" data-act="edit">이 공고 수정</button>
      </details>
      <div class="actions">
        ${link(item.url, `${escapeHtml(item.urlLabel || "공고 보기")} ↗`, "btn btn-primary")}
        ${["open", "upcoming", "expected"].includes(t.phase) ? `<button class="btn" type="button" data-act="ics">캘린더</button>` : ""}
      </div>`;

    const on = (act, fn) => card.querySelector(`[data-act="${act}"]`)?.addEventListener("click", fn);
    on("star", () => {
      user.starred = item.starred ? user.starred.filter(id => id !== item.id) : [...user.starred, item.id];
      saveUser();
    });
    on("edit", () => openModal(item));
    on("ics", () => downloadICS(item));
    // 카드의 과목을 누르면 그 과목을 보는 공고만 남김
    card.querySelectorAll("[data-exam]").forEach(b => b.addEventListener("click", () => {
      const picked = state.filters.exam;
      picked.has(b.dataset.exam) ? picked.delete(b.dataset.exam) : picked.add(b.dataset.exam);
      update();
      $("applied").scrollIntoView({ block: "start" });
    }));
    ticking.push({ item, phase: t.phase, box: card.querySelector(".count") });
    return card;
  }

  // ---------- 화면 ----------
  let ticking = []; // 1초마다 숫자만 바꿀 카운트다운들
  let renderedDay = 0;

  const GROUPS = [
    [0, "오늘 마감"],
    [3, "3일 안에 마감"],
    [7, "일주일 안에 마감"],
    [Infinity, "그 이후 마감"]
  ];

  function sortItems(list, now) {
    const by = {
      deadline: (a, b) => getTiming(a, now).sortMs - getTiming(b, now).sortMs || b.starred - a.starred,
      posted: (a, b) => String(b.posted || "").localeCompare(String(a.posted || "")),
      agency: (a, b) => a.agency.localeCompare(b.agency, "ko")
    };
    return [...list].sort(by[state.sort]);
  }

  function matchesSearch(item) {
    const text = [
      item.category, item.agency, item.role, item.jobType, item.periodNote, item.bachelorReq, item.bonus, item.process,
      ...(item.examTags || []), ...(item.regions || []), ...(item.talent || []).map(t => `지역인재 ${t}`),
      ...Object.keys(NICKNAMES).filter(name => (item.agency || "").includes(name)).map(name => NICKNAMES[name])
    ].join(" ").toLowerCase();
    return state.search.toLowerCase().split(/\s+/).every(word => text.includes(word)); // "부산 회계"는 둘 다 있는 공고
  }

  function fillList(id, list, now) {
    const box = $(id);
    box.replaceChildren(...list.map(i => buildCard(i, now)));
    box.closest("section").hidden = list.length === 0;
    $(`${id}-count`).textContent = list.length;
  }

  function appendGroup(box, title, group, now) {
    if (!group.length) return;
    const h = document.createElement("h3");
    h.className = "group-title";
    h.textContent = `${title} ${group.length}`;
    box.append(h, ...group.map(i => buildCard(i, now)));
  }

  function render() {
    const now = Date.now();
    ticking = [];
    renderedDay = dayStart(now);

    const searched = items.filter(matchesSearch);
    const inView = (i, name) => VIEWS[name](i, getTiming(i, now), now);
    const visible = searched.filter(i => inView(i, state.view) && passes(i, state.filters));

    renderFilters(searched.filter(i => inView(i, state.view)));
    document.querySelectorAll("[data-view]").forEach(b => {
      const on = b.dataset.view === state.view;
      b.classList.toggle("on", on);
      b.setAttribute("aria-pressed", on);
      b.querySelector("span").textContent = searched.filter(i => inView(i, b.dataset.view) && passes(i, state.filters)).length;
    });

    // 지역을 고르면 그 지역 공고를 먼저, 전국 공고는 그 아래에 따로 모음
    const split = state.filters.region.size > 0;
    const pickFrom = (list, ...phases) => sortItems(list.filter(i => phases.includes(getTiming(i, now).phase)), now);
    const pick = (...phases) => pickFrom(split ? visible.filter(i => !isNationwide(i)) : visible, ...phases);
    const open = pick("open");
    const later = pick("upcoming", "expected");
    const rolling = pick("rolling");
    const past = pickFrom(visible, "past").reverse();

    // 진행 중 공고는 마감이 가까운 순서로 묶어서 보여 줌
    const box = $("open-list");
    box.replaceChildren();
    if (state.sort === "deadline") {
      let from = -1;
      GROUPS.forEach(([to, title]) => {
        const group = open.filter(i => {
          const d = calendarDays(now, Date.parse(i.end));
          return d > from && d <= to;
        });
        from = to;
        appendGroup(box, title, group, now);
      });
    } else {
      box.append(...open.map(i => buildCard(i, now)));
    }
    box.closest("section").hidden = open.length === 0;
    $("open-list-count").textContent = open.length;
    fillList("later-list", later, now);
    fillList("rolling-list", rolling, now);
    fillList("past-list", past, now);

    const nation = $("nation-list");
    nation.replaceChildren();
    const groups = split ? [["진행 중", "open"], ["예정·예상", "upcoming", "expected"], ["수시·날짜 미정", "rolling"]] : [];
    groups.forEach(([title, ...phases]) => appendGroup(nation, title, pickFrom(visible.filter(isNationwide), ...phases), now));
    const nationCount = nation.querySelectorAll("article").length;
    nation.closest("section").hidden = nationCount === 0;
    $("nation-list-count").textContent = nationCount;

    $("empty").hidden = visible.length > 0;
    $("filter-result").textContent = `${visible.length}건 보기`;
    renderHero(visible, now);
    renderHiddenNote(searched.filter(i => inView(i, state.view)));
  }

  function renderFilters(pool) {
    FILTERS.forEach(f => {
      const selected = state.filters[f.key];
      // 이 줄을 뺀 나머지 조건으로 세야 "이걸 고르면 몇 건"이 맞음
      const others = pool.filter(i => passes(i, state.filters, f.key));
      const pill = (label, keys) => {
        const count = others.filter(i => f.get(i).some(v => keys.includes(v))).length;
        const on = keys.every(k => selected.has(k));
        const btn = document.createElement("button");
        btn.type = "button";
        btn.className = `pill ${on ? "on" : ""} ${count ? "" : "zero"}`;
        btn.setAttribute("aria-pressed", on);
        btn.innerHTML = `${label} <span>${count}</span>`;
        btn.addEventListener("click", () => {
          keys.forEach(k => (on ? selected.delete(k) : selected.add(k)));
          update();
        });
        return btn;
      };
      if (f.key !== "region") return $(`filter-${f.key}`).replaceChildren(...f.options.map(o => pill(o.label.replace("지역인재 ", ""), [o.key])));
      // 묶음을 누르면 그 안의 지역을 한꺼번에 고름
      $("filter-area").replaceChildren(...Object.entries(AREAS).map(([name, keys]) => pill(name, keys)));
      $("filter-area").childNodes.forEach(b => b.classList.add("pill-group"));
      document.querySelectorAll("#filter-region [data-group]").forEach(row => {
        const name = row.dataset.group;
        const group = pill(`${name} 전체`, REGION_GROUPS[name]);
        group.classList.add("pill-group");
        row.replaceChildren(group, ...REGION_GROUPS[name].map(r => pill(r, [r])), ...(name === "도" ? [pill("확인 필요", ["확인 필요"])] : []));
      });
    });

    const applied = FILTERS.filter(f => state.filters[f.key].size < f.options.length).flatMap(f => f.options.filter(o => state.filters[f.key].has(o.key)).map(o => ({ f, o })));
    $("filter-summary-count").textContent = applied.length || "";
    $("applied").replaceChildren(...applied.map(({ f, o }) => {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "applied-chip";
      btn.textContent = `${f.key === "bonus" && o.key === "unknown" ? "가산 확인 필요" : o.label} ✕`;
      btn.setAttribute("aria-label", `${o.label} 필터 해제`);
      btn.addEventListener("click", () => {
        state.filters[f.key].delete(o.key);
        update();
      });
      return btn;
    }));
    document.querySelectorAll("[data-quick]").forEach(b => {
      const [key, vals] = QUICK[b.dataset.quick];
      const on = state.filters[key].size === vals.length && vals.every(v => state.filters[key].has(v));
      b.classList.toggle("on", on);
      b.setAttribute("aria-pressed", on);
    });
  }

  // "확인 필요"라서 필터에 걸러진 공고가 조용히 사라지지 않게 알려 줌
  function withUnknown() {
    return Object.fromEntries(FILTERS.map(f => {
      const set = state.filters[f.key];
      return [f.key, set.size && f.unknown ? new Set([...set, f.unknown]) : set];
    }));
  }

  function renderHiddenNote(pool) {
    const wider = withUnknown();
    const hidden = pool.filter(i => !passes(i, state.filters) && passes(i, wider)).length;
    $("hidden-note").hidden = hidden === 0;
    $("hidden-count").textContent = hidden;
  }

  // 필터를 고르면 그 안에서 가장 급한 공고를 보여 줌
  function renderHero(list, now) {
    const open = sortItems(list.filter(i => getTiming(i, now).phase === "open" && (i.starred || !/^⚠️/.test(i.bachelorReq || ""))), now)
      .sort((a, b) => Date.parse(a.end) - Date.parse(b.end));
    // 오늘 0시가 지나 셀 시간이 없는 것보다, 즐겨찾기와 초 단위로 셀 수 있는 것을 먼저
    const canCount = i => !i.dateOnly || calendarDays(now, Date.parse(i.end)) > 0;
    const local = state.filters.region.size ? open.filter(i => !isNationwide(i)) : [];
    const first = local.length ? local : open;
    const item = open.find(i => i.starred) || first.find(canCount) || first[0];
    $("hero").hidden = !item;
    if (!item) return;
    $("hero-title").textContent = item.starred ? "즐겨찾기 중 가장 급한 공고" : "가장 먼저 마감되는 공고";
    $("hero-link").textContent = item.agency;
    $("hero-link").href = /^https?:\/\//i.test(item.url) ? item.url : "#";
    $("hero-role").textContent = item.role;
    $("hero-count").innerHTML = countHtml(countdown(item, getTiming(item, now), now));
    ticking.push({ item, phase: "open", box: $("hero-count") });
  }

  function tick() {
    const now = Date.now();
    $("clock").textContent = `${formatDate(now)} ${new Date(now + KST).toISOString().slice(11, 19)}`;
    // 마감되거나 접수가 시작되거나 날짜가 바뀌면 목록을 다시 묶음
    if (dayStart(now) !== renderedDay || ticking.some(x => getTiming(x.item, now).phase !== x.phase)) return render();
    ticking.forEach(({ item, phase, box }) => {
      if (phase === "past" || phase === "rolling") return;
      const c = countdown(item, getTiming(item, now), now);
      box.querySelector(".count-value").textContent = c.value;
    });
  }

  function renderSourceStatus() {
    const updated = LIVE.lastUpdatedKST || "";
    const ms = Date.parse(`${updated.slice(0, 10)}T${updated.slice(11, 16)}:00+09:00`);
    const hours = Math.floor((Date.now() - ms) / HOUR);
    $("updated").textContent = Number.isNaN(ms) ? "자동 수집 기록 없음" : `공고 갱신 ${formatDate(ms, true)}`;
    $("sources").textContent = (LIVE.sources || []).join(" · ");
    const broken = Number.isNaN(ms) || hours >= 24;
    $("stale").hidden = !broken;
    if (broken) $("stale").textContent = `자동 갱신이 ${Number.isNaN(ms) ? "아직 안 됐습니다" : `${hours}시간째 멈춰 있습니다`}. 새 공고는 아래 공고 사이트에서 직접 확인하세요.`;
  }

  // ---------- 내보내기 ----------
  function downloadFile(name, content, type) {
    const a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob([content], { type }));
    a.download = name;
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 10000);
  }

  function buildICS(item, now) {
    const t = getTiming(item, now);
    // 예상 일정은 마감이 아니라 접수 시작 무렵에 공고를 확인하라고 알림
    const target = t.phase === "expected" ? t.startMs : t.endMs;
    const utc = ms => new Date(ms).toISOString().replace(/[-:]/g, "").split(".")[0] + "Z";
    const esc = s => String(s || "").replace(/[\\;,]/g, "\\$&").replace(/\r?\n/g, "\\n");
    const summary = esc(`[${t.phase === "expected" ? "예상 접수 - 공고 확인" : "마감"}] ${item.agency} ${item.role}`);
    return [
      "BEGIN:VCALENDAR",
      "VERSION:2.0",
      "PRODID:-//KR Office Deadlines//KO",
      "BEGIN:VEVENT",
      `UID:${item.id}@kr-office-deadlines`,
      `DTSTAMP:${utc(now)}`,
      isDateOnly(item)
        ? `DTSTART;VALUE=DATE:${new Date(target + KST).toISOString().slice(0, 10).replace(/-/g, "")}`
        : `DTSTART:${utc(target)}`,
      `SUMMARY:${summary}`,
      `DESCRIPTION:${esc(`${item.periodNote || ""}\n${item.url || ""}`)}`,
      "BEGIN:VALARM",
      "TRIGGER:-P2D",
      "ACTION:DISPLAY",
      `DESCRIPTION:${summary}`,
      "END:VALARM",
      "END:VEVENT",
      "END:VCALENDAR"
    ].join("\r\n");
  }

  function downloadICS(item) {
    downloadFile(`${item.id}.ics`, buildICS(item, Date.now()), "text/calendar;charset=utf-8");
  }

  // ---------- 추가·수정 ----------
  const TEXT_FIELDS = ["agency", "role", "periodNote", "bonus", "bachelorReq", "process", "url"];
  const SELECT_FIELDS = ["category", "status", "jobType", "bonusYn"];
  const toInput = iso => (iso ? new Date(Date.parse(iso) + KST).toISOString().slice(0, 16) : "");
  const fromInput = val => (val ? `${val}:00+09:00` : "");
  const boxes = name => [...document.querySelectorAll(`input[name="${name}"]`)];

  function openModal(item) {
    const form = $("item-form");
    form.reset();
    form.dataset.id = item?.id || "";
    $("modal-title").textContent = item ? `${item.agency} 수정` : "공고 추가";
    $("btn-delete-item").hidden = !item;
    if (item) {
      [...TEXT_FIELDS, ...SELECT_FIELDS].forEach(k => ($(`field-${k}`).value = item[k] || ""));
      $("field-start").value = toInput(item.start);
      $("field-end").value = toInput(item.end);
      boxes("exam").forEach(b => (b.checked = (item.examTags || []).includes(b.value)));
      boxes("region").forEach(b => (b.checked = (item.regions || []).includes(b.value)));
    }
    $("modal").showModal();
  }

  $("item-form").addEventListener("submit", e => {
    e.preventDefault();
    const id = e.target.dataset.id || `custom-${Date.now()}`;
    const start = fromInput($("field-start").value);
    const end = fromInput($("field-end").value);
    const status = $("field-status").value;
    if (status !== "rolling" && (!start || !end || start >= end)) {
      alert("접수 시작과 마감을 확인해 주세요. 마감이 시작보다 늦어야 합니다.");
      return;
    }
    const picked = name => {
      const vals = boxes(name).filter(b => b.checked).map(b => b.value);
      return vals.length ? vals : ["확인 필요"];
    };
    const old = items.find(i => i.id === id);
    user.edited[id] = {
      ...old,
      exam: String(old?.examTags) === String(picked("exam")) ? old.exam : undefined, // 과목을 고치면 예전 과목 설명은 버림
      ...Object.fromEntries([...TEXT_FIELDS, ...SELECT_FIELDS].map(k => [k, $(`field-${k}`).value.trim()])),
      id,
      start,
      end,
      examTags: picked("exam"),
      regions: picked("region"),
      dateOnly: false
    };
    $("modal").close();
    saveUser();
  });

  $("btn-delete-item").addEventListener("click", () => {
    const id = $("item-form").dataset.id;
    if (!confirm("이 공고를 내 목록에서 지울까요?")) return;
    delete user.edited[id];
    user.deleted.push(id);
    $("modal").close();
    saveUser();
  });

  // ---------- 버튼 ----------
  document.querySelectorAll("[data-view]").forEach(b => b.addEventListener("click", () => {
    state.view = b.dataset.view;
    update();
  }));
  document.querySelectorAll("[data-quick]").forEach(b => b.addEventListener("click", () => {
    const [key, vals] = QUICK[b.dataset.quick];
    state.filters[key] = new Set(b.classList.contains("on") ? [] : vals);
    update();
  }));
  document.querySelectorAll("[data-reset]").forEach(b => b.addEventListener("click", () => {
    state.view = "all";
    state.filters = emptyFilters();
    state.search = "";
    $("search-input").value = "";
    update();
  }));
  $("btn-show-unknown").addEventListener("click", () => {
    state.filters = withUnknown();
    update();
  });
  $("search-input").addEventListener("input", e => {
    state.search = e.target.value;
    update();
  });
  $("sort-select").addEventListener("change", e => {
    state.sort = e.target.value;
    render();
  });
  document.querySelectorAll("[data-close]").forEach(b => b.addEventListener("click", () => b.closest("dialog").close()));
  $("btn-add-item").addEventListener("click", () => openModal(null));
  $("btn-filters").addEventListener("click", () => $("filters").showModal());
  $("btn-export").addEventListener("click", () => {
    downloadFile(`office-deadlines-${new Date().toISOString().slice(0, 10)}.json`, JSON.stringify(user, null, 2), "application/json");
  });
  $("input-import").addEventListener("change", async e => {
    const file = e.target.files[0];
    e.target.value = "";
    if (!file) return;
    try {
      const parsed = JSON.parse(await file.text());
      const isValid = Array.isArray(parsed?.starred) && Array.isArray(parsed.deleted) && parsed.edited &&
        Object.values(parsed.edited).every(i => i.id && i.agency && i.role && i.category);
      if (!isValid) throw new Error("이 앱에서 만든 백업 파일이 아닙니다.");
      user = { starred: parsed.starred, edited: parsed.edited, deleted: parsed.deleted };
      saveUser();
      alert("백업을 불러왔습니다.");
    } catch (err) {
      alert(`불러오지 못했습니다: ${err.message}`);
    }
  });
  $("btn-reset-data").addEventListener("click", () => {
    if (!confirm("즐겨찾기와 직접 추가·수정·삭제한 내용을 모두 지울까요?")) return;
    user = { starred: [], edited: {}, deleted: [] };
    saveUser();
  });

  function applyTheme(theme) {
    document.documentElement.dataset.theme = theme;
    $("btn-theme").textContent = theme === "dark" ? "밝게" : "어둡게";
  }
  applyTheme(localStorage.getItem(THEME_KEY) || (matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light"));
  $("btn-theme").addEventListener("click", () => {
    const next = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
    localStorage.setItem(THEME_KEY, next);
    applyTheme(next);
  });

  // ---------- 설치·새로고침 ----------
  if ("serviceWorker" in navigator && location.protocol !== "file:") navigator.serviceWorker.register("./sw.js").catch(() => {});

  // 카카오톡 같은 앱 안의 브라우저는 홈 화면 추가를 지원하지 않아, 진짜 브라우저로 먼저 보내야 함
  function installKind(ua, touchPoints) {
    const ios = /iPhone|iPad|iPod/.test(ua) || (/Macintosh/.test(ua) && touchPoints > 1);
    if (/KAKAOTALK/i.test(ua)) return "kakao";
    if (/NAVER\(inapp|Instagram|FBAN|FBAV|\bLine\/|DaumApps|; wv\)/i.test(ua)) return ios ? "inapp-ios" : "inapp-android";
    if (ios) return /CriOS|FxiOS|EdgiOS|Whale/.test(ua) ? "ios-other" : "ios-safari";
    if (/SamsungBrowser/.test(ua)) return "samsung";
    return /Android/.test(ua) ? "android" : "desktop";
  }

  const INSTALL_STEPS = {
    kakao: ["아래 <strong>브라우저로 열기</strong>를 누르세요.", "열린 브라우저에서 <strong>앱 설치</strong>를 다시 누르세요."],
    "inapp-android": ["아래 <strong>브라우저로 열기</strong>를 누르세요.", "열린 크롬에서 <strong>앱 설치</strong>를 다시 누르세요."],
    "inapp-ios": ["아래 <strong>주소 복사</strong>를 누르세요.", "Safari를 열고 주소창에 붙여 넣으세요.", "Safari에서 <strong>앱 설치</strong>를 다시 누르세요."],
    "ios-safari": ["화면 아래 <strong>공유</strong> 버튼(네모에 위쪽 화살표)을 누르세요. 안 보이면 <strong>⋯</strong> 버튼 안에 있습니다.", "목록을 내려 <strong>홈 화면에 추가</strong>를 누르세요.", "오른쪽 위 <strong>추가</strong>를 누르세요."],
    "ios-other": ["주소창 옆 <strong>공유</strong> 버튼을 누르세요.", "<strong>홈 화면에 추가</strong>를 누르세요. 없으면 Safari에서 열어 주세요."],
    samsung: ["화면 아래 <strong>메뉴(≡)</strong>를 누르세요.", "<strong>현재 페이지 추가</strong> → <strong>홈 화면</strong>을 누르세요.", "<strong>추가</strong>를 누르세요."],
    android: ["오른쪽 위 <strong>메뉴(⋮)</strong>를 누르세요.", "<strong>홈 화면에 추가</strong>를 누르세요.", "<strong>설치</strong>를 누르세요."],
    desktop: ["주소창 오른쪽 끝의 <strong>설치</strong> 아이콘을 누르세요.", "아이콘이 없으면 브라우저 메뉴에서 <strong>앱으로 설치</strong>를 찾으세요."]
  };

  const kind = installKind(navigator.userAgent, navigator.maxTouchPoints);
  const isInApp = kind === "kakao" || kind.startsWith("inapp");
  const isInstalled = matchMedia("(display-mode: standalone)").matches || navigator.standalone === true;
  let installPrompt = null;

  function openInBrowser() {
    if (kind === "kakao") location.href = `kakaotalk://web/openExternal?url=${encodeURIComponent(location.href)}`;
    else location.href = `intent://${location.host}${location.pathname}${location.search}#Intent;scheme=https;package=com.android.chrome;end`;
  }

  async function install() {
    if (installPrompt) {
      const prompt = installPrompt;
      installPrompt = null; // 한 번만 쓸 수 있음. 취소하면 다음에는 직접 설치 방법을 보여 줌
      prompt.prompt();
      if ((await prompt.userChoice).outcome === "accepted") hideInstall();
      return;
    }
    $("install-steps").innerHTML = INSTALL_STEPS[kind].map(s => `<li>${s}</li>`).join("");
    $("install-inapp").hidden = !isInApp;
    $("btn-open-browser").hidden = !isInApp || kind === "inapp-ios";
    $("btn-copy-link").hidden = kind !== "inapp-ios";
    $("install").showModal();
  }

  function hideInstall() {
    $("btn-install").hidden = true;
    $("install-banner").hidden = true;
  }

  addEventListener("beforeinstallprompt", e => {
    e.preventDefault();
    installPrompt = e;
  });
  addEventListener("appinstalled", hideInstall);
  $("btn-install").addEventListener("click", install);
  $("btn-banner-install").addEventListener("click", install);
  $("btn-open-browser").addEventListener("click", openInBrowser);
  $("btn-copy-link").addEventListener("click", async () => {
    try {
      await navigator.clipboard.writeText(location.href);
      $("btn-copy-link").textContent = "복사했습니다";
    } catch (_) {
      prompt("아래 주소를 길게 눌러 복사하세요.", location.href);
    }
  });
  if (isInstalled) hideInstall();
  else if (kind !== "desktop") {
    $("install-banner-text").textContent = isInApp ? "이 화면에서는 앱 설치가 안 됩니다. 브라우저로 열어 주세요." : "홈 화면에 추가하면 앱처럼 열 수 있어요.";
    $("btn-banner-install").textContent = isInApp ? "여는 방법" : "앱 설치";
    $("install-banner").hidden = false;
  }

  // 홈 화면 앱은 며칠 뒤 다시 열어도 예전 화면이 그대로 남아 있어 새로 받아야 함
  document.addEventListener("visibilitychange", () => {
    if (document.hidden) return;
    if (Date.now() - loadedAt > HOUR && !document.querySelector("dialog[open]")) location.reload();
    else tick();
  });

  loadStateFromURL();
  renderSourceStatus();
  render();
  tick();
  setInterval(tick, 1000);
})();
