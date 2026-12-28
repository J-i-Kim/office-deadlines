// 실행: node scripts/test_app.js
// 폰에 저장된 내용과 새로 배포된 data.js를 합치는 규칙, 그리고 data.js 형식을 확인합니다.
const assert = require("assert");
const fs = require("fs");
const path = require("path");
const root = path.join(__dirname, "..");
const src = fs.readFileSync(path.join(root, "app.js"), "utf8");
const buildItems = eval(`(${src.match(/function buildItems\([\s\S]*?\n  }\n/)[0]})`);

const user = { starred: ["a"], edited: { b: { id: "b", end: "내가 고침" }, mine: { id: "mine" } }, deleted: ["c"] };
const byId = Object.fromEntries(
  buildItems([{ id: "a", end: "새 날짜" }, { id: "b", end: "새 날짜" }, { id: "c" }], [{ id: "live", end: "2027-01-01T18" }], user).map(i => [i.id, i])
);
assert.equal(byId.a.end, "새 날짜"); // 즐겨찾기한 공고도 배포된 새 날짜를 따라감
assert.equal(byId.a.starred, true);
assert.equal(byId.b.end, "내가 고침"); // 직접 수정한 공고는 수정본 우선
assert.equal(byId.c, undefined); // 삭제한 공고는 되살아나지 않음
assert.ok(byId.mine && byId.live);

// 직접 조사한 카드와 겹치는 자동 수집 공고는 숨기되, 마감이 달라지면 둘 다 보여 줌
const none = { starred: [], edited: {}, deleted: [] };
const mineCard = { id: "m", replaces: "live", end: "2027-01-06T10:00" };
assert.deepEqual(buildItems([mineCard], [{ id: "live", end: "2027-01-06T23:59" }], none).map(i => i.id), ["m"]);
assert.deepEqual(buildItems([mineCard], [{ id: "live", end: "2027-01-09T10:00" }], none).map(i => i.id), ["m", "live"]);

// 지역을 골랐을 때 아래로 내리는 전국 공고
const isNationwide = eval(`(${src.match(/function isNationwide\([\s\S]*?\n  }\n/)[0]})`);
const many = Array(15).fill("대구");
assert.deepEqual(
  [{ regions: ["전국"] }, { regions: many, category: "공기업·공공기관" }, { regions: many, category: "지방직 공무원" }, { regions: ["대구", "부산"] }, {}].map(isNationwide),
  [true, true, false, false, false]
);

// 여는 환경별 설치 안내
const installKind = eval(`(${src.match(/function installKind\([\s\S]*?\n  }\n/)[0]})`);
const ANDROID = "Mozilla/5.0 (Linux; Android 15; SM-S928N) AppleWebKit/537.36 (KHTML, like Gecko)";
const IPHONE = "Mozilla/5.0 (iPhone; CPU iPhone OS 18_1 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko)";
for (const [ua, kind] of [
  [`${ANDROID} Version/4.0 Chrome/130.0.0.0 Mobile Safari/537.36;KAKAOTALK 2511000`, "kakao"],
  [`${IPHONE} Mobile/15E148 KAKAOTALK/11.0.0 (INAPP)`, "kakao"],
  [`${ANDROID} Chrome/130.0.0.0 Mobile Safari/537.36 NAVER(inapp; search; 2000; 12.0)`, "inapp-android"],
  [`${IPHONE} Mobile/15E148 Instagram 350.0`, "inapp-ios"],
  [`${ANDROID} SamsungBrowser/27.0 Chrome/125.0.0.0 Mobile Safari/537.36`, "samsung"],
  [`${ANDROID} Chrome/130.0.0.0 Mobile Safari/537.36`, "android"],
  [`${IPHONE} Version/18.1 Mobile/15E148 Safari/604.1`, "ios-safari"],
  [`${IPHONE} CriOS/130.0 Mobile/15E148 Safari/604.1`, "ios-other"],
  ["Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/130.0.0.0 Safari/537.36", "desktop"]
]) assert.equal(installKind(ua, 5), kind, ua);

global.window = {};
require(path.join(root, "data.js"));
const list = window.DEFAULT_DEADLINES;
const options = key => [...src.match(new RegExp(`key: "${key}", options: same\\((.*?)\\)`))[1].matchAll(/"([^"]+)"/g)].map(m => m[1]);
// 지역 묶음(특별시·광역시·도)에서 빠지거나 겹치는 지역이 없음
const groups = eval(`(${src.match(/REGION_GROUPS = (\{.*?\});/)[1]})`);
assert.deepEqual([...Object.values(groups).flat(), "확인 필요"].sort(), options("region").sort());
const areas = eval(`(${src.match(/AREAS = (\{.*?\});/)[1]})`);
assert.ok(Object.values(areas).flat().every(r => options("region").includes(r)));
const ISO = /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:00\+09:00$/;
assert.equal(new Set(list.map(i => i.id)).size, list.length, "id 중복");
for (const i of list) {
  assert.ok(i.agency && i.role && i.bachelorReq && i.bonus && i.process, `${i.id}: 빈 항목`);
  assert.ok(options("category").includes(i.category), `${i.id}: ${i.category}`);
  assert.ok(options("job").includes(i.jobType), `${i.id}: ${i.jobType}`);
  assert.ok(i.examTags.length && i.examTags.every(t => options("exam").includes(t)), `${i.id}: ${i.examTags}`);
  assert.ok(i.regions.length && i.regions.every(r => r === "전국" || options("region").includes(r)), `${i.id}: ${i.regions}`);
  assert.ok(["yes", "pro", "no", "unknown"].includes(i.bonusYn), `${i.id}: ${i.bonusYn}`);
  assert.ok(["confirmed", "estimated", "rolling"].includes(i.status), `${i.id}: ${i.status}`);
  assert.match(i.url, /^https?:\/\//, i.id);
  if (i.exam) assert.ok(i.exam.length && i.exam.every(l => typeof l === "string" && l.trim()) && i.examTags[0] !== "필기 없음", `${i.id}: 필기 과목`);
  if (i.status === "rolling") assert.ok(!i.end, `${i.id}: 수시인데 마감일 있음`);
  else assert.ok(ISO.test(i.start) && ISO.test(i.end) && i.start < i.end, `${i.id}: ${i.start} ~ ${i.end}`);
}

// 날짜 없는 항목이 섞여도 앱이 열리고, 실제 데이터로 카드 목록이 만들어짐
assert.equal(buildItems([{ id: "m", replaces: "live" }], [{ id: "live", end: "2027-01-06T23:59" }], none).length, 2);
require(path.join(root, "live_notices.js"));
const cards = window.LIVE_NOTICES.cards;

// 긴 글을 줄로 나눠도 내용은 그대로여야 하고, 뺀 줄의 숫자는 필기 과목이나 접수 기간에 남아 있어야 함
const fn = name => eval(`(${src.match(new RegExp(`function ${name}\\([\\s\\S]*?\\n  }\\n`))[0]})`);
const toLines = fn("toLines"), processLines = fn("processLines"), noteLines = fn("noteLines");
const bare = t => String(t || "").replace(/[\s.·]/g, "");
for (const i of [...list, ...cards]) {
  for (const key of ["periodNote", "bachelorReq", "talentNote", "process", "bonus"]) assert.equal(bare(toLines(i[key]).join("")), bare(i[key]), `${i.id}: ${key}`);
  const kept = `${processLines(i).join(" ")} ${(i.exam || []).join(" ")}`;
  for (const n of i.process.match(/\d+/g) || []) assert.ok(kept.includes(n), `${i.id}: 전형에서 ${n} 사라짐`);
}
assert.deepEqual(toLines("서류(2배수. 적부) → 면접. 필기 10.3. 발표 2027. 1. 5. 끝"), ["서류(2배수. 적부) → 면접", "필기 10.3", "발표 2027. 1. 5. 끝"]);
const note = periodNote => noteLines({ start: "a", end: "b", periodNote });
assert.deepEqual(note("예상: 5.5(수) ~ 5.11(화) (2026년 실제 접수 5.6(수) ~ 5.12(화) 16:00, 시작 시각은 공고에 없음) · 공식 원문 확인(공고문) · 연 1회"), ["2026년 실제 접수 5.6(수) ~ 5.12(화) 16:00", "연 1회"]);
assert.deepEqual(note("확정: 2026.12.29 ~ 2027.1.6 10:00 (공고에 시작 시각 없음) · 2차 출처만 확인(언론 보도)"), ["2차 출처만 확인(언론 보도)"]);
const merged = buildItems(list, cards, none);
assert.ok(merged.length > list.length || !cards.length);
assert.equal(new Set(merged.map(i => i.id)).size, merged.length, "합친 목록 id 중복");
console.log(`OK (${list.length}건, 자동 수집 합쳐 ${merged.length}건)`);
