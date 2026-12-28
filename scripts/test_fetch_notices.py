"""실행: python scripts/test_fetch_notices.py (네트워크 불필요)"""
import re
import io
import json
import tempfile
import zipfile
from datetime import datetime, timedelta
from pathlib import Path

import fetch_notices as f

# ---------- 가산 여부: 실제 공고 문구 ----------
YES = [
    "○ 자격증 : 서류전형 만점의 3~10%",
    "- 외국어성적(100점) + 자격증가점(최대 40점)",
    "가. 서류전형 : 4배수, 영어 TOEIC(필수, 최대 100점), 자격증(최대 10점)",
    "ㅇ 한국사능력검정 1급 자격소지자 : 만점의 1% 가점(공통, 1차 전형)",
    "- 자격사항(10%): 자격증 등",
    "인정자격배점인정개수컴퓨터활용능력 1급20점1개",
    "컴퓨터 활용컴퓨터활용능력 1급, 워드프로세서 단일등급2.5점",
]
UNKNOWN = [
    "○ 장애인 : 전형 각 단계별 만점의 10% 가점",  # 자격증이 아닌 가점
    "취업지원대상자 : 만점의 5% 또는 10%\n제출서류: 자격증 사본",  # 점수와 자격증이 다른 줄
    "1. 서류전형-전문성, 자기소개서, 자격증 등 평가",  # 점수 없음
    "자격증 가점 없음",
    "외국어 : 토익 700점 이상",  # 지원 요건
    "한국사능력검정 60점 이상",
    "자격증 사본 1부, 취업지원대상자 5%",
    "",
]
for s in YES:
    assert f.judge_bonus(s)[0] == "yes", s
for s in UNKNOWN:
    assert f.judge_bonus(s)[0] == "unknown", s
assert "한국사능력검정 1급" in f.judge_bonus(YES[3])[1]

assert f.judge_exam("필기(직무수행능력: 경영학, 경제학 중 택1)") == ["경영학", "경제학"]
assert f.judge_exam("필기(NCS) - 면접") == ["확인 필요", "NCS"]  # 전공 과목이 있는지는 모름
assert f.judge_exam("서류 - NCS 기반 면접") == ["필기 없음"]
assert f.judge_exam("서류전형 - 필기전형(인적성검사) - 면접전형") == ["전공시험 없음"]
assert f.judge_exam("재무회계 3명, 경영학 전공자") == ["확인 필요"]
assert f.find_subjects("출제범위\n5급가\n일반행정, 고객지원\n행정학, 경영학, 경제학") == "행정학, 경영학, 경제학"
assert f.find_subjects("필기 " + "가" * 130 + " 임업경영학, 경제학, 경영학, 원예학 등") == ""  # 전공 목록
assert f.SUBJECT_LIST.search("일반행정, 고객지원행정학, 경영학, 경제학AI·디지털").group(0) == "행정학, 경영학, 경제학"
for s in ("경영학, 경제학, 회계학 전공자", "경영학과, 회계학과", "경영학 전공의 석사를 취득한 후", "경영지도사(재무관리), 경영지도사"):
    assert not f.SUBJECT_LIST.search(s), s

for s, want in (
    ("원서접수 2026.12.16.(수) ~ 2027.1.7.(목) 13:00", "13:00"),
    ("기간: ‘26. 12. 22.(화) ~ ‘27. 1. 7.(목) 23:59", "23:59"),
    ("2026. 12. 1. ~ 1. 7.(목) 오후 6시까지", "18:00"),
    ("12.1 ~ 2027년 1월 7일 24:00", "23:59"),
    ("~ 2027.1.7.(목) 18:00 ... ~ 2027.1.7. 15:00", "15:00"),
    ("~ 2027.1.17.(일) 13:00", ""),
    ("2027.1.7.(목) 10:00 면접", ""),
    ("’26. 12. 28.(월) ∼ ’27. 1. 7.(목) 18:00:00까지", "18:00"),
    ("12.22.(화)∼ 1.7.(목)14시ㅇ (접수방법)", "14:00"),
    ("2026.12.21.(월)~2027.01.07.(목)[15:00마감]", "15:00"),
    ("서류접수 마감일: 2027.1.7.(목) 18:00까지", "18:00"),
    ("2026.12.17.(목) ~ 2027.1.7.(목) 11:00:00 限2027.1.22.(금)17:00", "11:00"),
    ("접수마감일(΄27.1.7.) 기준 유효한 면허증", ""),
    ("~ 2027.11.7. 13:00", ""),
    ("2027. 1. 5.(화) ~ 2027. 1. 7.(목) 09:00~18:00", "18:00"),  # 하루 접수 시간의 시작을 마감으로 읽지 않음
    ("2027.1.5.(화)～2027.1.7.(목) (09:00～18:00)", "18:00"),
):
    assert f.find_due_time(s, "2027-01-07") == want, s

assert f.to_regions("서울,경기,전남광주") == ["서울", "경기", "광주·전남"]
assert f.to_regions("경기도 화성시") == ["경기"] and f.to_regions("전라남도") == ["광주·전남"]
assert f.to_regions("행정안전부") == ["확인 필요"]

# 실제 공고에서 잘못 읽었던 문구
for wrong in (
    "컴퓨터활용능력 우수자 나. 가점사항 ◦ 「국가유공자 등 예우 및 지원에 관한 법률」",
    "자격사항,채용우대사항정보는가점사항적용및검증을위한진위확인용도로만활용",
    "TOEIC850점,TOEFLIBT99점,TEPS419점",
):
    assert f.judge_bonus(wrong)[0] == "unknown", wrong
assert f.judge_bonus("○ 사무자동화 관련 자격증 소지자 : 서류전형 만점(100점)의 5% 부여") == (
    "yes", "공고 문구: …사무자동화 관련 자격증 소지자 : 서류전형 만점(100점)의 5% 부여")

# ---------- 첨부 공고문: 실제 문구 (칸마다 줄이 바뀜) ----------
FILE_YES = [
    "자격증 분류표\n구분\n기능사(5점)\n산업기사(10점)\n사무관리\n워드프로세서\n컴퓨터활용능력2급",
    "자격사항\n5\nOA 관련 자격증 소지자\n- 1개 이상 5점",
    "자격증 소지자의 경우 자격증 당 1점~5점",
    "➁ 자격증 가점 적용 사항(가점이 가장 높은 자격증 1개만 적용)",
    "직무관련 자격증 소지자(소지한 자격증 개수에 따라 차등 배점)",
]
FILE_UNKNOWN = [
    "우대조건: 컴퓨터활용능력 우수자\n나. 가점사항\n취업지원 대상자: 만점의 10% 또는 5% 가점",
    "정보처리기사 자격증 소지자\n※ 우대사항은 서류전형 평가 시 반영하며, 별도의 가점은 부여하지 않음",
    "학업성적 및 외국어 능력\n배점\n30%",
    "어학자격증 2개 이상 5점",
    "자격증, 경력증명, 가점 증빙 등 서류 미제출",
    "",
]
for s in FILE_YES:
    assert f.judge_files(s)[0] == "yes", s
for s in FILE_UNKNOWN:
    assert f.judge_files(s)[0] == "unknown", s
for title in ("단기계약근로자 채용 공고(장애인 제한채용)", "사무지원(장애) 공개채용", "청년인턴(장애인제한경쟁) 채용"):
    assert f.SKIP_TITLE.search(title), title
for title in ("일반·장애인 전형 채용 공고", "장애인복지관 사무원 채용", "사무원 채용(장애인 전형 포함)"):
    assert not f.SKIP_TITLE.search(title), title
assert "우대만" in f.judge_files("해당분야 경력 및 자격증이 있는 자 우대")[1]

BLANK = f.make_card("x", "공기업·공공기관", "기관", "사무원 채용", "정규직", "2027-01-01", "2027-01-07", process="공고문 확인")
need = f.read_notice(BLANK, "자격요건\n필수1\n워드프로세서, 컴퓨터활용능력, 전산회계운용사 중\n1개 이상의 자격증 소지자\n접수 ~ 2027.1.7.(목) 18:00")
assert need["bonusYn"] == "unknown" and "응시 요건" in need["bonus"] and need["bachelorReq"].startswith("⚠️ 자격증이 응시 요건")
assert (need["end"][11:16], need["dateOnly"]) == ("18:00", False)
assert "응시 요건" not in f.read_notice(BLANK, "우대사항\n워드프로세서, 컴퓨터활용능력 중 1개 이상 소지자")["bachelorReq"]
assert "대상을 제한한 직무" in f.read_notice(BLANK, "⑤계약직\n(장애인제한)\n행정")["bachelorReq"]
assert "대상을 제한한 직무" not in f.read_notice(BLANK, "피해자 그룹을 대상으로 제한경쟁채용을 실시\n장애인: 만점의 5% 가점")["bachelorReq"]
pro = {**BLANK, "bonusYn": "yes", "bonus": "공고 문구: 건축사 및 기술사 이상 자격증 소지자 : 서류전형 5% 부여"}
assert f.read_notice(pro, "")["bonusYn"] == "pro"
steps = "1차 서류전형, 2차 면접전형 " * 40
assert f.read_notice({**BLANK, "process": "-"}, steps)["examTags"] == ["필기 없음"]
assert f.read_notice(BLANK, steps + "필기도구 지참, 외부 출제기관")["examTags"] == ["필기 없음"]
assert f.read_notice({**BLANK, "examTags": ["필기 없음"]}, "서류전형\n→\n필기전형\n→\n면접전형")["examTags"] == ["확인 필요"]
assert f.read_notice(BLANK, steps + "필기시험")["examTags"] == f.read_notice(BLANK, "서류전형, 면접")["examTags"] == ["확인 필요"]
unknown = {**BLANK, "jobType": "확인 필요"}
kind = lambda body: f.read_notice(unknown, body)["jobType"]
assert kind("고용형태 일반계약직 / 계약기간 2년 미만") == f.TEMP and kind("근무형태: 정규직(수습 6개월)") == "정규직"
assert kind("경력란: 정규직, 계약직 / 계약기간") == kind("비정규직 채용") == kind("") == "확인 필요"  # 짐작하지 않음
assert f.read_notice(BLANK, "필기전형 직무수행능력평가(20문제) - 경영‧행정학")["examTags"] == ["경영학", "행정학"]
assert f.read_notice(BLANK, "필기전형\n∘직업기초능력평가(50문제)\n∘직무수행 과목\n경영학, 행정학")["examTags"] == ["경영학", "행정학", "NCS"]
assert f.SKIP_TITLE.search("경북농업마이스터대학 과정장 공개경쟁 채용 공고") and f.SKIP_TITLE.search("경영본부장 공개모집")
assert not f.SKIP_TITLE.search("센터장 및 행정원 채용") and not f.SKIP_TITLE.search("신입직원 채용(본부장, 사무직)")
talent = lambda body: f.read_notice(BLANK, body).get("talent")
assert talent("이전지역인재 채용목표제: 대구광역시·경북 소재 학교 졸업자 30%") == ["대구·경북"]
assert talent("이전 지역인재(부산, 울산, 경남 소재 대학 졸업자)\n비수도권 지역인재 35%") == ["부산", "비수도권", "울산·경남"]
assert talent("이전지역인재(부산 소재 학교 졸업자) 30%") == ["부산"] and talent("이전지역인재: 울산·경남 소재 학교") == ["울산·경남"]
assert talent("이전지역인재 해당 지역: 대구, 경북, 부산, 울산, 경남, 전북") == ["공고문 확인"]
# 실제 공고 문구: 예시로 든 부산대, "부산 제외"는 부산 대상이 아님
assert talent("이전 지역인재의 경우 부산대 본교는 부산에 위치, 지방캠퍼스인 양산캠퍼스의 경우 경남에 위치하므로") == ["공고문 확인"]
assert talent("이전 지역인재: 울산광역시 또는 경상남도(부산 제외) 학교를 졸업") == ["울산·경남"]
assert talent("이전지역인재: 울산광역시, 경상남도(부산광역시 제외)에 소재한 학교") == ["울산·경남"]
assert talent("※ 이전지역(부산) 인재의 경우 소재지를 확인") == ["부산"]
assert talent("비수도권 지역균형인재가 목표비율 35%에 미달하는 경우") == ["비수도권"]
assert talent("이전지역인재(대구, 경북 소재 학교) 채용목표제. 단, 당해 채용 전체 분야는 이전지역인재 채용목표제 미적용. 비수도권 지역인재 범위") == ["비수도권"]
assert talent("이전지역 인재(세종, 대전, 충북, 충남지역)") == ["그 밖의 지역"] and talent("이전지역인재 채용목표제 적용대상 제외") is None
assert talent("비수도권 및 이전지역 인재 서류 3% 가점") == ["비수도권"] == talent("지역균형(비수도권)인재 3%")
assert talent("이전지역인재 여부 ( )") == ["공고문 확인"] and talent("이전지역인재 채용목표제 미적용") is None and talent("지역 인재") is None
assert f.LOCAL_ORG.search("성북구도시관리공단") and not f.LOCAL_ORG.search("정보통신산업진흥원") and not f.LOCAL_ORG.search("한국환경공단")
assert not f.RESTRICTED_TITLE.search("한국장애인문화예술원 채용") and f.RESTRICTED_TITLE.search("장애인 제한경쟁 채용")
assert f.read_notice(BLANK, "")["bonus"] == "공고문에서 확인하세요."  # 못 읽은 공고를 '문구 없음'으로 적지 않음


def zipped(name, data):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr(name, data)
    return buf.getvalue()


HWPX = zipped("Contents/section0.xml", "<hp:p><hp:t>자격증 &amp; 가점</hp:t></hp:p><hp:p><hp:t>5점</hp:t></hp:p>")


def broken():
    raise TimeoutError("timed out")


assert f.read_files([("공고문.hwpx", lambda: HWPX)]) == ("자격증 & 가점\n5점", False)
assert f.read_files([("묶음.zip", lambda: zipped("공고.hwpx", HWPX)), ("입사지원서.hwpx", broken), ("공고.pdf", broken)]) == ("자격증 & 가점\n5점", True)
assert f.read_files([("공고문.hwpx", lambda: b"PK")]) == ("", False)  # 받았지만 열 수 없는 파일은 다시 받아도 같음
assert f.text_lines("ㅇ 서류전형<br/>? 지원자격 심사<br/>품성?태도<br/>경력 있나요?") == "ㅇ 서류전형\n- 지원자격 심사\n품성·태도\n경력 있나요?"

# ---------- 파서 ----------
NOW = datetime.now(f.KST)
DAY = lambda n: (NOW + timedelta(days=n)).strftime("%Y-%m-%d")
SHORT = lambda n: (NOW + timedelta(days=n)).strftime("%y.%m.%d")


def alio_row(idx, title, agency="테스트공사", end=5):
    return (
        f'<tr><td><input value="{idx}"/></td><td>1</td><td class="left"><a href="/recruitview.do?idx={idx}"/>{title}</a></td>'
        f"<td>{agency}</td><td> 서울 외 1</td><td>정규직</td><td>{DAY(-1).replace('-', '.')}</td>"
        f"<td>{SHORT(end)}</br><span>D-5</span></td><td>진행중</td></tr>"
    )


ALIO_DETAIL = (
    "<table><tr><th>학력정보</th><td>학력무관</td></tr><tr><th>채용구분</th><td>신입</td></tr>"
    "<tr><th>고용형태</th><td>비정규직,무기계약직</td></tr><tr><th>채용인원</th><td>3명</td></tr>"
    f"<tr><th>채용기간</th><td>{SHORT(-1)} ~ {SHORT(5)}</td></tr>"
    '<tr><th>공고문</th><td><a href="https://x/f?no=1&amp;a=2">공고.pdf</a></td></tr></table>'
    "<h4>우대내용</h4>\n<p>○ 장애인 : 10% 가점\n<br/>○ 전산회계 1급 : 5점</p>\n"
    "<h4>전형절차/방법</h4>\n<p>필기: 경영학</p></div><div>"
)
SEOUL_PAGE = "".join(
    f"<tr><td>1</td><td><a href=\"javascript:fnTbbsView('{i}');\">{t}</a> <span>파일있음</span></td><td>{dept}</td><td>{DAY(-1)}</td><td>{DAY(3)}</td></tr>"
    for i, t, dept in (
        (1, "2027년 신입사원 공개채용", "서울교통공사"),
        (2, "임원(상임이사) 초빙 공고", "서울교통공사"),
        (3, "전문의 모집 공고", "서울의료원"),
        (4, "[민간위탁] 센터 활동가 채용", "공원여가과"),  # 공사·출연기관이 아님
        (5, "2027년 상반기 통합채용 일정 사전 안내", "공기업담당관"),
    )
)
SEOUL_DETAIL = f"<script>x</script>본문 글자 크기 작게 변경 <p>접수 ~ {DAY(3).replace('-', '.')}.(월) 17:00</p> 페이지 만족도 조사"
GOJOBS_PAGE = "".join(
    f"<tr><td>1</td><td><a onclick=\"go('{i}')\">{t}</a></td><td>{org}</td><td>{DAY(-1)}</td><td>{DAY(5)}</td></tr>"
    for i, t, org in (
        (10001, "행정부 청년인턴 채용", "행정부"),
        (10002, "청년인턴 최종합격자 발표", "행정부"),
        (10003, "공무직(사무원) 채용", "테스트공사"),  # 잡알리오와 중복
        (10004, "공무직근로자(사무원) 채용시험 공고", "대전지방청"),
        (10005, "공무직근로자(환경미화) 채용 공고", "대전지방청"),
        (10006, "기간제근로자(사무원) 채용 공고", "부산지방우정청 마산우체국"),
        (10007, "사무원 채용 취소 공고", "대전지방청"),
        (10009, "전입희망자[행정 5급] 모집 공고", "대전지방청"),
        (10010, "노무 분야 행정사무관 채용 공고", "대전지방청"),
        (10008, "행정 8급 경력경쟁채용시험 공고", "대전지방청"),
        (10011, "2026년 하반기 직원채용(일반직)", "대전도시공사"),
        (10012, "기간제근로자 공개채용 공고", "대전도시공사"),
        (10013, "신규직원 채용 공고", "국립소방병원"),
    )
)


GOJOBS_DETAIL = (
    f"<table><tr><th>등록일</th><td>{DAY(-1)}</td></tr><tr><th>접수시작일</th><td>{DAY(2)}</td></tr>"
    "<tr><th>채용직급</th><td>1명</td></tr><tr><th>근무지역</th><td>경상남도 창원시</td></tr></table>"
    "<a onclick=\"gfn_fileDown('공고문.hwpx','u-1','apm')\">공고문.hwpx</a>"
)


def run(down=(), prev=None, alio_rows=None, alio_page=None):
    """down에 든 문자열이 URL에 있으면 타임아웃을 흉내 냅니다."""
    details = []

    def fake(url, form=None):
        if any(d in url for d in down):
            raise TimeoutError("timed out")
        if "recruitview" in url:
            details.append(url)
            return ALIO_DETAIL
        if "recruit.do" in url:
            return alio_page or "".join(alio_rows or [alio_row(1, "신입 채용"), alio_row(2, "사장 공개모집")])
        if "news_employ" in url:
            return SEOUL_DETAIL if "nttNo" in url else SEOUL_PAGE
        if "apmView" in url:
            return GOJOBS_DETAIL
        return GOJOBS_PAGE

    f.fetch = fake
    notice = zipped("Contents/section0.xml", f"<hp:p>전산회계 1급: 5점</hp:p><hp:p>접수 ~ {DAY(5).replace('-', '.')}.(월) 14:00</hp:p>")
    files = {("https://x/f?no=1&a=2", None): notice, (f"{f.GOJOBS}/downFile.do", "u-1"): notice}

    def fake_file(url, form=None):
        if any(d in url for d in down):
            raise TimeoutError("timed out")
        return files[url, form and form["uuid"]]

    f.fetch_bytes = fake_file
    with tempfile.TemporaryDirectory() as d:
        f.OUT_FILE = Path(d) / "live_notices.js"
        if prev is not None:
            f.OUT_FILE.write_text(f"// 주석\nwindow.LIVE_NOTICES = {json.dumps(prev)};\n", encoding="utf-8")
        f.main()
        return f.load_previous(), details


out, details = run()
out_ok = out
cards = {c["id"]: c for c in out["cards"]}
assert set(cards) == {"alio-1", "seoul-1", "gojobs-10001", "gojobs-10004", "gojobs-10006", "gojobs-10008", "gojobs-10011"}
assert sum(int(re.search(r"(\d+)건", s)[1]) for s in out["sources"]) == len(cards)  # 중복을 합친 뒤의 건수
g = cards["gojobs-10006"]
assert (cards["gojobs-10011"]["category"], cards["gojobs-10011"]["jobType"]) == ("지방공기업", "정규직")
assert (g["category"], g["jobType"], g["regions"]) == ("정부·학교 사무직", "계약직·기간제", ["경남"])  # 기관명이 아니라 근무지
assert (g["posted"], g["start"][:10]) == (DAY(-1), DAY(2))
assert [cards[f"gojobs-{n}"]["jobType"] for n in (10004, 10008)] == ["무기계약직", "확인 필요"]
assert "⚠️ 경력" in cards["gojobs-10008"]["bachelorReq"]
a = cards["alio-1"]
assert (a["jobType"], a["bonusYn"], a["examTags"]) == ("무기계약직", "yes", ["경영학"])
assert (a["start"][:10], a["end"][:10], a["dateOnly"]) == (DAY(-1), DAY(5), False)
assert a["end"][11:16] == "14:00"
assert (g["bonusYn"], g["end"][11:16]) == ("yes", "14:00")  # 나라일터 첨부 공고문
s = cards["seoul-1"]
assert (s["agency"], s["role"], s["category"], s["jobType"], s["end"][11:16]) == ("서울교통공사", "2027년 신입사원 공개채용", "지방공기업", "정규직", "17:00")
assert s["bonus"] == "공고문에서 확인하세요."  # 첨부는 받지 않으므로 '문구 없음'으로 적지 않음
assert cards["gojobs-10001"]["category"] == "청년인턴"

# 마감이 연장되면 공고문을 다시 읽고 처음 본 시각은 유지. 다시 읽지 못하면 새 마감일만 반영
extended = [alio_row(1, "신입 채용", end=9)]
for down, reads in (((), 1), (("recruitview",), 0)):
    again, details = run(down=down, prev=out, alio_rows=extended)
    assert len(details) == reads
    b = next(c for c in again["cards"] if c["id"] == "alio-1")
    assert (b["end"][:16], b["dateOnly"], b["seenAt"]) == (f"{DAY(9)}T23:59", True, a["seenAt"])
again, details = run(prev=out)
assert details == []  # 바뀐 게 없으면 상세 페이지를 다시 받지 않음
assert next(c for c in again["cards"] if c["id"] == "alio-1")["end"] == a["end"]

# 한 곳만 실패: 그곳의 이전 공고만 유지하고, 마감 지난 것과 다른 곳에서 내려간 공고는 제거
old = {
    "lastUpdatedKST": "이전 시각",
    "cards": [
        {**a, "id": "alio-old"},
        {**a, "id": "alio-closed", "end": f"{DAY(-1)}T23:59:00+09:00"},
        {**cards["seoul-1"], "id": "seoul-withdrawn"},
    ],
}
out, _ = run(down=["job.alio"], prev=old)
assert {c["id"] for c in out["cards"]} == {"alio-old", "seoul-1", "gojobs-10001", "gojobs-10004", "gojobs-10006", "gojobs-10008", "gojobs-10011"}
assert "조회 실패" in out["sources"][0] and "조회 실패" not in out["sources"][1]
assert out["lastUpdatedKST"] != "이전 시각"

# 전부 실패: 이전 공고와 갱신 시각 유지
out, _ = run(down=["http"], prev=old)
assert {c["id"] for c in out["cards"]} == {"alio-old", "seoul-withdrawn"}
assert out["lastUpdatedKST"] == "이전 시각"

# 새로 들어온 공고만 seenAt이 지금 시각이고, 기존 공고는 처음 본 시각을 유지
first, _ = run()
assert all(c["seenAt"] == f"{c['posted']}T00:00:00+09:00" for c in first["cards"])
later, _ = run(prev=first, alio_rows=[alio_row(1, "신입 채용"), alio_row(7, "추가 채용")])
seen = {c["id"]: c["seenAt"] for c in later["cards"]}
assert seen["alio-1"] == f"{DAY(-1)}T00:00:00+09:00" and seen["alio-7"][:10] == DAY(0)

# 상세 페이지 하나만 실패하면 그 공고만 빠지고, 다음 수집 때 다시 들어옴
part, _ = run(down=("recruitview.do?idx=7", "empmnsn=10006"), alio_rows=[alio_row(1, "신입 채용"), alio_row(7, "추가 채용")])
ids = {c["id"] for c in part["cards"]}
assert {"alio-1", "gojobs-10004"} <= ids and not {"alio-7", "gojobs-10006"} & ids
assert "잡알리오 1건 (1건 조회 실패" in part["sources"][0] and "1건 조회 실패" in part["sources"][2]
healed, _ = run(prev=part, alio_rows=[alio_row(1, "신입 채용"), alio_row(7, "추가 채용")])
assert {"alio-7", "gojobs-10006"} <= {c["id"] for c in healed["cards"]}

# 첨부 서버만 멈추면 카드는 남기고, 읽힐 때까지 매번 다시 읽음
pick = lambda o, i: next(c for c in o["cards"] if c["id"] == i)
FILES = ("https://x/f", "downFile")
miss, _ = run(down=FILES)
miss, details = run(down=FILES, prev=miss)
assert len(details) == 1 and all("retry" in pick(miss, i) and pick(miss, i)["dateOnly"] for i in ("alio-1", "gojobs-10006"))
healed, _ = run(prev=miss)
assert all("retry" not in pick(healed, i) and pick(healed, i)["end"][11:16] == "14:00" for i in ("alio-1", "gojobs-10006"))
assert run(prev=healed)[1] == []

# 일부만 읽었던 내용은 다음에 덜 읽혀도 지우지 않음
half = {"cards": [{**a, "bonus": "전에 읽은 내용", "retry": 500}]}
assert pick(run(down=FILES, prev=half)[0], "alio-1")["bonus"] == "전에 읽은 내용"
assert "retry" not in pick(run(prev=half)[0], "alio-1")

# 마감이 연장됐는데 상세 페이지가 안 열리면 다음 수집 때 다시 읽음
longer = [alio_row(1, "신입 채용", end=9)]
late, _ = run(down=["recruitview"], prev=out_ok, alio_rows=longer)
assert pick(late, "alio-1")["end"][:10] == DAY(9) and len(run(prev=late, alio_rows=longer)[1]) == 1

# 잡알리오가 점검 화면을 보내도 이전 공고를 지우지 않음
kept, _ = run(prev=out_ok, alio_page="<html>시스템 점검 중</html>")
assert pick(kept, "alio-1") and "조회 실패" in kept["sources"][0]

# 첨부 읽기 시간을 다 쓰면 남은 첨부는 다음 수집으로 미룸
until, f.READ_UNTIL = f.READ_UNTIL, 0
assert "retry" in pick(run()[0], "alio-1")
f.READ_UNTIL = until

# 이전 파일이 없어도 동작
out, _ = run(down=["http"])
assert out["cards"] == []

print("OK")
