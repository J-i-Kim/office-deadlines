#!/usr/bin/env python3
"""학사·신입이 지원할 수 있는 사무·행정 공고를 모아 live_notices.js로 저장합니다.

- 잡알리오: 공공기관 (경영·회계·사무, 금융 / 신입 / 학력무관·대졸 / 모든 고용형태)
- 서울시 채용시험 게시판: 서울시 공사·출연기관
- 나라일터: 정부·지자체·학교의 청년인턴과 사무·행정직, 지방공기업·출자출연기관의 직원 채용

지방공기업 공고가 모이는 클린아이는 robots.txt로 자동 수집을 막아 두어 쓰지 않습니다.

자동 수집 공고는 항상 별도 카드로 넣고, data.js의 정기 채용 카드는 바꾸지 않습니다.
(같은 기관의 기간제·인턴 공고가 신입 공채 일정으로 둔갑하는 것을 막기 위함)
"""
from __future__ import annotations

import html
import io
import json
import re
import struct
import time
import urllib.parse
import urllib.request
import zipfile
import zlib
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path

KST = timezone(timedelta(hours=9))
OUT_FILE = Path(__file__).resolve().parent.parent / "live_notices.js"
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/130.0.0.0 Safari/537.36",
    "Accept-Language": "ko-KR,ko;q=0.9",
}

ALIO = "https://job.alio.go.kr"
ALIO_FILTER = {
    "detail_code": ["R600002", "R600003"],  # 경영·회계·사무, 금융·보험
    "ing": "2",  # 진행중
    "career": ["R2010", "R2030"],  # 신입, 신입+경력
    "education": ["R7010", "R7050"],  # 학력무관, 대졸(4년)
    "work_type": ["R1010", "R1030", "R1040", "R1060", "R1070"],  # 정규직, 무기계약직, 비정규직, 청년인턴(체험형·채용형)
    "pageSet": "30",
}
TEMP = "계약직·기간제"
SEOUL = "https://www.seoul.go.kr/news/news_employ.do"
# 채용방식 '기타'는 공사·출연기관 채용. shortcut: 모집 중 50건까지만 봄(2026-12 기준 26건), 넘으면 curPage를 늘림
SEOUL_LIST = {"bbsNo": "166", "srchEtc2": "기타", "srchEtc1": "공고", "srchMore": "Y", "cntPerPage": "50", "curPage": "1"}
SEOUL_ORGS = {
    "서울교통공사": "서울교통공사", "서울시설공단": "서울시설공단", "농수산식품공사": "서울시농수산식품공사", "주택도시개발공사": "서울주택도시개발공사(SH)",
    "서울에너지공사": "서울에너지공사", "물재생시설공단": "서울물재생시설공단", "서울의료원": "서울의료원", "서울연구원": "서울연구원", "서울경제진흥원": "서울경제진흥원",
    "서울신용보증재단": "서울신용보증재단", "세종문화회관": "세종문화회관", "여성가족재단": "서울시여성가족재단", "복지재단": "서울시복지재단", "서울문화재단": "서울문화재단",
    "시립교향악단": "서울시립교향악단", "디자인재단": "서울디자인재단", "미래인재재단": "서울미래인재재단", "평생교육진흥원": "서울시평생교육진흥원", "50플러스재단": "서울시50플러스재단",
    "AI재단": "서울AI재단", "다산콜재단": "120다산콜재단", "서울관광재단": "서울관광재단", "투자진흥재단": "서울투자진흥재단", "자원봉사센터": "서울시자원봉사센터", "통합채용": "서울시 공공기관 통합채용",
}
GOJOBS = "https://www.gojobs.go.kr"
GOJOBS_KEYWORDS = ("청년인턴", "사무", "행정", "공무직", "회계", "직원 채용", "공개채용", "공단", "공사", "재단", "진흥원", "통합채용")
GOJOBS_PAGES = 3
GOJOBS_OFFICE = re.compile(
    r"사무원|사무직|사무보조|사무행정|사무운영|행정사무(?!관)|행정실무|행정원|행정보조|행정지원사|교육행정|일반행정|행정직|행정\s*\d급"
    r"|총무|경리|(?<!학교)(?<!대학)회계(?!직)"
)
GOJOBS_TEMP = re.compile(r"기간제|(?<!무기)계약직|대체|임기제|별정우체국|위촉|한시")
# 지방공기업·출자출연기관은 제목에 '사무'가 없는 직원 채용도 담음
LOCAL_ORG = re.compile(
    r"^(?!.*(?:국립|한국|별정|중앙|정보통신|해양수산|국토교통|중소기업)).*(?:도시공사|도시관리공사|개발공사|교통공사|관광공사|에너지공사|농수산|시설(?:관리)?공단|도시관리공단|환경공단|문화(?:관광)?재단|복지재단|가족재단|청소년\S*재단"
    r"|장학재단|신용보증재단|테크노파크|(?:산업|경제|일자리|과학|에너지)\S*진흥원|사회서비스원|시정연구원|의료원)"
)
LOCAL_HIRE = re.compile(r"직원\s*\S{0,6}\s*채용|신입|신규\s*채용|정규직|일반직|공개\s*채용|통합\s*채용")
LOCAL_SKIP = re.compile(r"사전\s*안내|전문직|전문업무직|의사|간호|전문의|의무직|임상|약사|연구직|연구원 채용|강사|미화|경비|보안|조리|급식|변호사|친인척|센터장|팀장")
GOJOBS_PERMANENT = re.compile(r"공무직|무기계약|실무사")

REGIONS = ("서울", "인천", "대전", "대구", "부산", "울산", "경기", "강원", "충남", "충북", "경북", "경남", "전북", "제주", "세종")
REGION_ALIAS = {"충청남": "충남", "충청북": "충북", "경상북": "경북", "경상남": "경남", "전라북": "전북", "전라남": "광주·전남", "전남": "광주·전남", "광주": "광주·전남"}

FINANCE_ORGS = (
    "신용보증기금", "기술보증기금", "한국주택금융공사", "예금보험공사", "한국자산관리공사", "중소기업은행",
    "한국산업은행", "한국수출입은행", "서민금융진흥원", "주택도시보증공사", "한국무역보험공사",
)
# 장애인만 지원할 수 있는 공고는 넣지 않음. 일반 전형과 함께 뽑는 공고는 남김
SKIP_TITLE = re.compile(
    r"^(?!.*(?:일반\s*[·,/및]|일반\s*전형|비장애|포함)).*(?:장애인\s*(?:제한|특별|전형|대상|채용)|\(장애인?\))|합격|취소|철회|전입희망|추천 결과|임원|사장|상임이사|이사 공개|감사 공개|서류전형 결과|면접시험 일정|면접전형 안내"
    # 본부장급 자리만 뽑는 공고. 다른 직무와 함께 뽑으면 남김
    r"|^(?!.*(?:사무|행정|회계|신입|인턴|직원|[,·ㆍ/]|및|\s외\s)).*(?:본부장|센터장|부서장|사업단장|과정장|관리자급|개방형\s*직위)"
)
# 직접 읽어 보고 뺀 공고: 사무직 자리가 장애인 제한뿐, 본부장 1명
SKIP_IDS = {"alio-308017", "gojobs-403079"}
RESTRICTED_TITLE = re.compile(r"제한경쟁|장애인(?!\s*(?:문화|복지|고용|체육|개발))|\(장애\)|보훈|취업지원대상자|고령|시니어")
# 여러 직무 중 일부만 장애인·보훈·고령자로 제한한 공고. "부정채용 피해자 제한경쟁채용" 문구와 구분하려고 대상을 함께 봄
PARTLY_RESTRICTED = re.compile(
    r"장애인\s*(?:제한|특별\s*전형|전형|구분\s*모집)|제한\s*경쟁[\s/]*\((?:장애|보훈|고령)|\((?:보훈|장애인?|고령자?)\)[\s/]*(?:\d급|\d+명|행정|사무|제한)"
)
EXPERIENCED_TITLE = re.compile(r"경력경쟁|경력직")
CERT = r"(?:자격증|자격사항|자격(?=\s*\(\s*\d)|컴퓨터활용|컴활|한국사|재경관리|전산회계|전산세무|회계관리|한국어능력|사회조사)"  # 어학 점수는 요건으로 쓰이는 일이 많아 뺌
# "만점의 60점 이상" 같은 지원 요건은 가산이 아니므로 100점 이하이면서 '이상'이 붙지 않은 배점만 인정
SCORE = r"(?:(?:가점|가산)(?!\s*(?:사항|대상|여부|적용|항목|및))|(?<![\d.])(?:100|\d{1,2})(?:\.\d+)?\s*(?:%|점)(?!\s*이\s*상))"
CERT_SCORED = re.compile(CERT + r"[^\n]{0,30}?" + SCORE)
NOT_CERT_BONUS = re.compile("없음|폐지|미적용|사본|증명서|취업지원|장애|보훈")
NOT_NOTICE = re.compile(r"입사지원|지원서|응시원서|자기소개서|서식|양식|동의서|편의|반환|이의신청|서약|직무기술|직무설명|직무\s*명세")
# 첨부 공고문의 배점표는 칸마다 줄이 바뀌므로, 사무 자격증 이름과 배점이 가까이 있는지로 판단
OFFICE_CERT = (
    r"(?:컴퓨터\s*활용\s*능력|컴활|한국사\s*능력|재경관리|전산\s*회계|전산\s*세무|회계관리\s*[12]급|세무회계|기업회계|워드\s*프로세서|사무자동화"
    r"|(?<!외)국어\s*능력|사회조사분석|비서\s*[123]\s*급|정보처리(?:산업)?기[사능]|직업상담사)"
)
POINTS = r"(?<![\d.~])\d{1,2}(?:\.\d+)?\s*(?:%|점)(?!\s*(?:이\s*상|미\s*만|만\s*점))"
TABLE_SCORE = re.compile(POINTS + "|가점|가산")
NOT_TABLE_BONUS = re.compile(r"위조|허위|사본|블라인드|우수자|가점은\s*(?:별도로\s*)?부여하지\s*않")
# 자격증 이름 없이 "자격증 1개당 5점", "자격증 가점 적용 사항"처럼 적힌 경우
ANY_CERT_SCORED = re.compile(
    r"(?<!어학)자격증(?:(?!취업지원|장애|보훈|경력|어학|학점).){0,45}?" + POINTS + r"|(?<!어학)자격증[^/]{0,40}차등\s*배점|(?<!어학)자격증[\s/]*(?:가점|가산점|점수)(?!\s*(?:없음|미적용|증빙))"
)
# 점수 없이 우대만 하는 경우
CERT_PREFERRED = re.compile(r"자격증[^/]{0,12}(?:소지자|있는\s*자|보유자)\s*(?:우대|$)|우대(?:(?!제출|서식|증빙).){0,120}?자격증\s*(?:소지자|보유자)")
# 가산이 아니라 응시 요건인 경우
REQUIRED_CERT = re.compile(
    r"(?:필수\s*(?:\d|요건|자격)|응시\s*자격|자격\s*요건)(?:(?!우대).){0,170}?" + OFFICE_CERT
    + r"(?:(?!우대).){0,140}?(?:중[\s/]*(?:1\s*개|하나|한\s*가지|개[\s/,]*1)[\s/]*이상)"
    + r"|아래\s*자격증\s*중\s*1\s*개\s*이상\s*(?:소지|보유).{0,80}?" + OFFICE_CERT + ".{0,90}"
)
# 사무직 신입이 따기 어려운 전문자격만 가산하는 경우
PRO_CERT = re.compile(r"(?:건축사|기술사|변호사|회계사|세무사|노무사|감정평가사)[^/]{0,20}자격증?\s*소지자")
SUBJECTS = (
    ("경영학", re.compile(r"(?<![가-힣])경영학")),
    ("회계학", re.compile(r"(?<![가-힣])(?:회계학|회계원리|재무회계|중급회계)")),
    ("재무관리", re.compile(r"재무관리")),
    ("경제학", re.compile(r"(?<![가-힣])경제학")),
    ("행정학", re.compile(r"행정학")),
    ("행정법", re.compile(r"행정법")),
    ("법학", re.compile(r"(?<![가-힣])(?:법학|민법)")),
)
# 필기전형이라고 적었지만 인적성·인성검사만 보는 경우
APTITUDE_ONLY = re.compile(r"필기\s*(?:전형|시험)?\s*[:(]\s*(?:온라인\s*)?(?:인적성|인성)\s*검사")
NCS_EXAM = re.compile(r"필기[^\n]{0,60}?(?:NCS|직업기초능력|직업공통능력)")
# 이의신청 안내의 "출제기관", "필기도구 지참"은 필기시험이 있다는 뜻이 아님
WRITTEN_EXAM = re.compile(r"필\s*기(?!\s*도구)|논\s*술|시험\s*과목|출제\s*(?:범위|과목|수준)|직업기초능력\s*평가")
WRITTEN_STEP = re.compile(r"[→⇒➡▶>]\s*[①-⑨]?\s*필\s*기")
NO_WRITTEN = lambda steps: bool(re.search(r"서류", steps) and "면접" in steps and not WRITTEN_EXAM.search(steps))
# 공고문 PDF에는 전공 예시나 직무 설명에도 과목명이 나오므로 나란히 적힌 과목 목록만 인정
SUBJECT = r"(?:경영학|회계학|경제학|행정학|법학|재무관리)"
SHORT_SUBJECT = re.compile(r"(?<![가-힣])(경영|회계|경제|행정)(?=\s*[,·ㆍ‧・∙/]\s*(?:경영|회계|경제|행정)학)")  # "경영‧행정학"
SUBJECT_LIST = re.compile(rf"{SUBJECT}(?:\s*[,·ㆍ‧・∙/]\s*{SUBJECT})++(?!\s*(?:과|전공|관련|분야|학위|계열))")


def fetch_bytes(url: str, form: dict | None = None, attempts: int = 3) -> bytes:
    data = urllib.parse.urlencode(form, doseq=True).encode() if form else None
    for i in range(1, attempts + 1):
        try:
            req = urllib.request.Request(url, data=data, headers=HEADERS)
            with urllib.request.urlopen(req, timeout=18) as resp:
                return resp.read()
        except Exception as e:
            print(f"{url[:70]} {i}/{attempts} 실패: {type(e).__name__}: {e}")
            if i == attempts:
                raise
            time.sleep(5 * i)


def fetch(url: str, form: dict | None = None) -> str:
    return fetch_bytes(url, form).decode("utf-8", errors="replace")


def hwp_text(data: bytes) -> str:
    """HWP 5 본문. 압축을 풀고 문단 글자 레코드(태그 67)만 모읍니다."""
    import olefile

    ole, out = olefile.OleFileIO(io.BytesIO(data)), []
    packed = ole.openstream("FileHeader").read()[36] & 1
    for name in sorted((e for e in ole.listdir() if e[0] == "BodyText"), key=lambda e: int(e[1][7:])):
        raw = ole.openstream(name).read()
        raw, pos = zlib.decompress(raw, -15) if packed else raw, 0
        while pos + 4 <= len(raw):
            head = struct.unpack_from("<I", raw, pos)[0]
            pos, size = pos + 4, head >> 20
            if size == 4095:
                size = struct.unpack_from("<I", raw, pos)[0]
                pos += 4
            if head & 1023 == 67:
                chars, k, line = struct.unpack_from(f"<{size // 2}H", raw, pos), 0, []
                while k < len(chars):
                    # 32 미만은 제어 문자: 10·13·24~31은 1칸, 나머지(표·그림 등)는 8칸을 차지
                    wide = chars[k] < 32 and chars[k] not in (0, 10, 13, *range(24, 32))
                    line.append(chr(chars[k]) if chars[k] >= 32 else "\n" if chars[k] in (10, 13) else " ")
                    k += 8 if wide else 1
                out.append("".join(line))
            pos += size
    return "\n".join(out)


def file_text(data: bytes) -> str:
    """첨부 파일(PDF·HWP·HWPX, 이들이 든 ZIP)의 글자."""
    if data[:4] == b"%PDF":
        import pymupdf

        with pymupdf.open(stream=data, filetype="pdf") as doc:
            return "\n".join(page.get_text() for page in doc)
    if data[:4] == b"\xd0\xcf\x11\xe0":
        return hwp_text(data)
    if data[:2] == b"PK":
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            parts = sorted(n for n in z.namelist() if re.search(r"section\d+\.xml$", n))
            if parts:
                xml = "\n".join(z.read(n).decode("utf-8", "ignore") for n in parts)
                if "<hp:" not in xml:
                    raise ValueError("암호가 걸려 읽을 수 없는 HWPX")
                return html.unescape(re.sub(r"<[^>]+>", "", xml.replace("</hp:p>", "\n")))
            return "\n".join(file_text(z.read(n)) for n in z.namelist() if re.search(r"\.(?:pdf|hwpx?)$", n, re.I))
    return ""


READ_UNTIL = time.monotonic() + 600  # 서버가 느린 날에도 Actions 제한 시간(20분) 안에 끝내고, 남은 첨부는 다음 수집 때 읽음


def read_files(files: list) -> tuple[str, bool]:
    """[(파일 이름, 내려받는 함수)] 중 (공고문의 글자, 내려받지 못한 파일이 있는지)."""
    out, missed = [], False
    for name, download in files:
        if not re.search(r"\.(?:pdf|hwpx?|zip)$", name, re.I) or (NOT_NOTICE.search(name) and "공고" not in name):
            continue
        data = None
        try:
            if time.monotonic() > READ_UNTIL:
                raise TimeoutError("이번 수집의 첨부 읽기 시간을 다 씀")
            data = download()
            out.append(re.sub(r"[ \t\0\u00a0\ue000-\uf8ff]+", " ", file_text(data)).encode("utf-8", "ignore").decode())
        except Exception as e:
            missed |= data is None
            print(f"첨부 읽기 실패 {name}: {type(e).__name__}: {e}"[:200])
    return re.sub(r"\s*\n\s*", "\n", "\n".join(out)).strip(), missed


def text_lines(fragment: str) -> str:
    """태그를 지우되 <br>·문단 경계는 줄바꿈으로 남깁니다."""
    s = re.sub(r"\s+", " ", fragment)
    s = re.sub(r"<br\s*/?>|</p>|</dd>|</tr>", "\n", s)
    s = html.unescape(re.sub(r"<[^>]+>", " ", s))
    # 기관이 올릴 때 글머리표와 가운뎃점이 물음표로 깨진 글이 있음
    s = re.sub(r"(?<=[가-힣])\?(?=[가-힣])", "·", re.sub(r"(?m)^\s*\?\s+", "- ", s))
    return "\n".join(line for line in (" ".join(x.split()) for x in s.split("\n")) if line)


def text(fragment: str) -> str:
    return " ".join(text_lines(fragment).split())


def section(page: str, title: str) -> str:
    m = re.search(rf"<h4>\s*{re.escape(title)}\s*</h4>(.*?)(?=<h4>|<div|$)", page, re.S)
    return text_lines(m.group(1)) if m else ""


def judge_bonus(body: str) -> tuple[str, str]:
    """(가산 여부, 근거 문구). 점수·가점이 명시된 경우만 yes, 그 외에는 추측하지 않고 unknown."""
    denied = lambda m: NOT_CERT_BONUS.search(body[m.start() : m.end() + 10].split("\n")[0])
    hit = next((m for m in CERT_SCORED.finditer(body) if not denied(m)), None)
    mention = hit or re.search(CERT, body)
    if not mention:
        return "unknown", "공고문에서 확인하세요."
    start = body.rfind("\n", 0, mention.start()) + 1
    end = body.find("\n", mention.end())
    # 카드에는 두 줄만 보이므로 자격증 문구가 맨 앞에 오게 자름
    begin = mention.start() - len(re.split(r"[○◦▪□※ㅇ),:]\s*|\s-\s", body[max(start, mention.start() - 25) : mention.start()])[-1])
    line = body[begin : min(end if end >= 0 else len(body), mention.end() + 80)].strip()
    return ("yes" if hit else "unknown"), f"공고 문구: {'…' if begin > start else ''}{line}"


def judge_files(body: str) -> tuple[str, str]:
    """첨부 공고문의 (가산 여부, 근거 문구). 표는 칸마다 줄이 바뀌므로 줄 대신 거리로 봅니다."""
    flat, best = re.sub(r"\s*\n\s*", " / ", body), None
    quote = lambda start, end: f"공고 문구: …{flat[max(0, start - 40) : max(end + 40, start + 180)].strip(' /')}…"
    for m in re.finditer(OFFICE_CERT, flat):
        left = max(0, m.start() - 90)
        near = flat[left : m.end() + 90]
        scores = list(TABLE_SCORE.finditer(near))
        if scores and not NOT_TABLE_BONUS.search(near):
            numeric = [x for x in scores if x.group(0)[0].isdigit()]
            rank = (bool(numeric), len(scores) + len(set(re.findall(OFFICE_CERT, near))))
            if not best or rank > best[0]:
                score = min(numeric or scores, key=lambda x: abs(left + x.start() - m.start()))
                best = (rank, min(m.start(), left + score.start()), max(m.end(), left + score.end()))
    if best:
        return "yes", quote(*best[1:])
    hit = ANY_CERT_SCORED.search(flat)
    if hit:
        return "yes", quote(*hit.span())
    preferred = CERT_PREFERRED.search(flat)
    if preferred:
        return "unknown", "점수 표시 없이 우대만 적혀 있음. " + quote(*preferred.span())
    return "unknown", "첨부 공고문에서 자격증 가산 문구를 찾지 못했습니다. 지원 전에 직접 확인하세요." if len(flat) > 500 else "공고문에서 확인하세요."


def read_notice(card: dict, body: str) -> dict:
    """첨부 공고문을 읽어 알 수 있는 것(가산, 필수 자격증, 과목, 마감 시각)을 카드에 채웁니다. 상세 페이지에 적힌 내용이 우선."""
    card = dict(card)
    if card["bonusYn"] != "yes":
        found = judge_files(body)
        # 상세 페이지의 문구가 있으면, 첨부에서 새로 안 것이 없을 때 그대로 둠
        if found[0] == "yes" or not card["bonus"].startswith("공고 문구"):
            card["bonusYn"], card["bonus"] = found
    if card["bonusYn"] == "yes" and PRO_CERT.search(card["bonus"]) and not re.search(OFFICE_CERT, card["bonus"]):
        card["bonusYn"] = "pro"
    if card["jobType"] == "확인 필요":  # 정규직과 계약직이 함께 적힌 공고는 짐작하지 않음
        temp = re.search("기간제|계약직|임기제", body)
        if temp and not re.search("(?<!비)정규직|무기계약|공무직|일반직", body) and re.search(r"(?:계약|채용)\s*기간", body):
            card["jobType"] = TEMP
        elif not temp and re.search(r"(?<!비)정규직(?!\s*전환)", body):
            card["jobType"] = "정규직"
    required = REQUIRED_CERT.search(re.sub(r"\s*\n\s*", " / ", body))
    if required:
        card["bachelorReq"] = f"⚠️ 자격증이 응시 요건인 직무 있음 (공고문 확인) · {card['bachelorReq']}"
        if card["bonusYn"] != "yes":
            card["bonus"] = f"가산이 아니라 응시 요건. 공고 문구: {required.group(0)[:200].strip()}…"
    if not RESTRICTED_TITLE.search(card["role"]) and PARTLY_RESTRICTED.search(re.sub(r"\s*\n\s*", " / ", body)):
        card["bachelorReq"] = f"⚠️ 장애인·보훈 등으로 대상을 제한한 직무 있음 (공고문 확인) · {card['bachelorReq']}"
    if talent := find_talent(body):
        card["talent"] = talent
    subjects = find_subjects(body) if "확인 필요" in card["examTags"] else ""
    if subjects:
        ncs = "NCS" in card["examTags"] or NCS_EXAM.search(" ".join(body.split()))
        card["examTags"] = judge_exam(f"필기 {subjects}") + (["NCS"] if ncs else [])
        card["process"] = f"공고문 과목 문구: {subjects} · {card['process']}"
    if card["examTags"] == ["확인 필요"] and not re.search("서류|면접|필기", card["process"]) and len(body) > 500 and NO_WRITTEN(body):
        card["examTags"] = ["필기 없음"]
    if card["examTags"] == ["필기 없음"] and WRITTEN_STEP.search(re.sub(r"\s*\n\s*", " ", body)):
        card["examTags"] = ["확인 필요"]  # 상세 페이지와 공고문의 전형 절차가 다름
    due = find_due_time(body, card["end"][:10])
    return {**card, "end": f"{card['end'][:10]}T{due}:00+09:00", "dateOnly": False} if due else card


def find_talent(body: str) -> list[str]:
    """이전지역인재 채용을 적은 공고의 대상 지역(최종 학교 위치 기준). 지역이 분명하지 않으면 '공고문 확인'."""
    flat, found = " ".join(body.split()), set()
    skip_area = re.search(r"전체\s*분야는?\s*이전\s*지역\s*인재[^.]{0,20}미적용", flat)  # 한국부동산원 정규직 공고
    for m in re.finditer(r"(비수도권)\)?\s*(?:및\s*이전\s*지역\s*)?(?:지역\s*)?(?:균형\s*)?인재|이전\s*(?:공공기관\s*)?지역\s*(?:\([^)]{1,15}\)\s*)?인재", flat):
        near = flat[m.start() : m.end() + 200]
        if re.search(r"미적용|해당\s*없음|적용하지|적용\s*대상\s*제외", near[:80]) or (skip_area and not m.group(1)):
            continue
        # 부산과 울산·경남은 서로 다른 권역. 셋을 나란히 적은 공고는 둘 다로 봄
        areas = {a for a, p in (("대구·경북", "대구.{0,12}(?:경북|경상북도)"), ("부산", r"부산(?!대|에\s*위치|(?:광역시)?\s*제외)"), ("울산·경남", "울산.{0,12}(?:경남|경상남도)|(?:경남|경상남도).{0,12}울산")) if re.search(p, near)}
        if m.group(1):
            found.add("비수도권")
        elif areas and not (len(areas) > 1 and "대구·경북" in areas):
            found |= areas
        elif not areas and re.search("세종|대전|충청|충북|충남|전북|전주|광주|전남|나주|강원|원주|제주", near[:45]):
            found.add("그 밖의 지역")
        else:
            found.add("공고문 확인")
    return sorted(found - {"공고문 확인"}) or sorted(found)


def judge_exam(process: str) -> list[str]:
    """전형 절차에 적힌 시험 과목. 전공 과목이 있는지 모르면 '확인 필요'를 함께 남깁니다."""
    if NO_WRITTEN(process):
        return ["필기 없음"]
    if APTITUDE_ONLY.search(process):
        return ["전공시험 없음"]
    # "재무회계 3명" 같은 모집 분야를 과목으로 읽지 않게 필기가 적힌 경우만 봄
    found = [tag for tag, pattern in SUBJECTS if pattern.search(process)] if "필기" in process else []
    return (found or ["확인 필요"]) + (["NCS"] if NCS_EXAM.search(process) else [])


def find_subjects(body: str) -> str:
    """공고문에서 시험 과목을 나란히 적은 문구. 전공 목록과 섞이지 않게 바로 앞에 출제·과목·필기가 있을 때만 인정합니다."""
    flat = SHORT_SUBJECT.sub(r"\1학", " ".join(body.split()))
    return next((m.group(0) for m in SUBJECT_LIST.finditer(flat) if re.search("출제|과목|필기", flat[max(0, m.start() - 120) : m.start()])), "")


def find_due_time(body: str, end: str) -> str:
    """공고문에 적힌 마감일의 시각(HH:MM). 여러 개면 가장 이른 것, 없으면 빈 문자열.

    같은 날짜의 면접·발표 시각과 섞이지 않게 '~ 날짜 시각'이나 '날짜 시각까지/마감'만 인정합니다.
    """
    year, month, day = end[2:4], int(end[5:7]), int(end[8:10])
    pattern = (
        r"(~|마감일?|기한)?\s*:?\s*"
        rf"(?<!\d)(?:['‘’`΄]?(?:20)?{year}\s*[.년/-]\s*)?(?<!\d)0?{month}\s*[.월/-]\s*0?{day}(?!\d)\s*[.일]?\s*"
        r"(?:\(\s*[월화수목금토일]\s*\))?\s*[,\[(]?\s*(오전|오후)?\s*(\d{1,2})\s*(?::\s*(\d{2})(?::\d{2})?|시)\s*(까지|마감|限)?"
        r"(?:\s*[~-]\s*(?:오전|오후)?\s*(\d{1,2})\s*(?::\s*(\d{2})|시))?"
    )
    body = re.sub("[∼～〜∽˜]", "~", " ".join(body.split()))
    times = []
    for before, half, hour, minute, after, hour2, minute2 in re.findall(pattern, body):
        if hour2:  # "마지막 날 09:00~18:00"은 하루 접수 시간이므로 뒤 시각이 마감
            half, hour, minute = "오후" if int(hour2) < 9 else "", hour2, minute2
        hour = int(hour) + (12 if half == "오후" and int(hour) < 12 else 0)
        if (before or after) and hour <= 24:
            times.append("23:59" if hour == 24 else f"{hour:02d}:{minute or '00'}")
    return min(times, default="")


def to_regions(value: str) -> list[str]:
    """'서울,경기' 또는 '경기도 화성시' 같은 근무지·소재지를 필터용 지역 이름으로 바꿉니다."""
    found = []
    for part in re.split(r"[,\s]+", value):
        name = next((v for k, v in REGION_ALIAS.items() if part.startswith(k)), None) or next((r for r in REGIONS if part.startswith(r)), None)
        if name and name not in found:
            found.append(name)
    return found or ["확인 필요"]


def make_card(card_id: str, category: str, agency: str, title: str, job_type: str, start: str, end: str, **extra) -> dict:
    who = "⚠️ 지원 대상 제한 공고 (공고문 확인) · " if RESTRICTED_TITLE.search(title) else ""
    who += "⚠️ 경력·자격증 요건이 있을 수 있는 공고 (공고문 확인) · " if EXPERIENCED_TITLE.search(title) else ""
    return {
        "id": card_id,
        "category": "청년인턴" if job_type == "청년인턴" else category,
        "agency": agency,
        "role": title,
        "status": "confirmed",
        "auto": True,
        "jobType": job_type,
        "start": f"{start}T00:00:00+09:00",
        "end": f"{end}T23:59:00+09:00",
        "dateOnly": True,  # 수집처가 마감 시각을 주지 않음
        "bonusYn": "unknown",
        "bonus": "공고문에서 확인하세요.",
        "examTags": ["확인 필요"],
        "regions": ["확인 필요"],
        **extra,
        "bachelorReq": who + extra.get("bachelorReq", "학력 요건은 공고문 확인"),
    }


def refresh(card: dict, title: str, end: str) -> dict:
    """이미 받은 공고. 마감일이 바뀌면 전에 읽은 마감 시각은 버립니다."""
    if card["end"][:10] != end:
        card = {**card, "end": f"{end}T23:59:00+09:00", "dateOnly": True, "retry": 0}
    return {**card, "role": title}


def finish(card: dict, body: str, missed: bool, prev: dict[str, dict]) -> dict:
    """첨부를 못 받은 공고는 retry(읽은 글자 수)를 남겨 다 읽을 때까지 매번 다시 읽음. 그동안은 더 많이 읽은 쪽을 보여 줌."""
    card, old = read_notice(card, body), prev.get(card["id"], {})
    if not missed:
        return card
    if old.get("retry", -1) > len(body) and old["end"][:10] == card["end"][:10]:
        return refresh(old, card["role"], card["end"][:10])
    return {**card, "retry": len(body)}


def is_new(prev: dict[str, dict], card_id: str, end: str) -> bool:
    """처음 보거나, 마감일이 바뀌었거나(연장·재공고), 지난번에 다 읽지 못한 공고. 첨부까지 다시 읽어야 함."""
    return card_id not in prev or prev[card_id]["end"][:10] != end or "retry" in prev[card_id]


def is_open(card: dict, today: str) -> bool:
    return card["end"][:10] >= today


def attempt(build, *args):
    """공고 하나의 상세 조회가 실패해도 나머지는 살림. 빠진 공고는 다음 수집 때 다시 시도합니다."""
    try:
        return build(*args)
    except Exception as e:
        print(f"상세 조회 실패 {args}: {type(e).__name__}: {e}"[:200])
        return None


# scrape_*은 (카드 목록, 조회하지 못한 건수)를 돌려줍니다.
# ---------- 잡알리오 ----------
def parse_alio_list(page: str) -> list[dict]:
    rows = []
    for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", page, re.S):
        idx = re.search(r"recruitview\.do\?idx=(\d+)", tr)
        tds = [text(td) for td in re.findall(r"<td[^>]*>(.*?)</td>", tr, re.S)]
        if not idx or len(tds) < 9:
            continue
        due = re.search(r"(\d{2})\.(\d{2})\.(\d{2})", tds[7])
        if due:
            rows.append({
                "idx": idx.group(1), "title": tds[2], "agency": tds[3], "area": tds[4],
                "posted": tds[6].replace(".", "-"), "end": "20" + "-".join(due.groups()),
            })
    return rows


def parse_alio_detail(page: str) -> dict:
    fields = {text(k): text(v) for k, v in re.findall(r"<th[^>]*>(.*?)</th>\s*<td[^>]*>(.*?)</td>", page, re.S)}
    types = [t.strip() for t in fields.get("고용형태", "").split(",")]
    job_type = next((t for t in ("정규직", "무기계약직") if t in types), TEMP if "비정규직" in types else "청년인턴")
    start = re.search(r"(\d{2})\.(\d{2})\.(\d{2})", fields.get("채용기간", ""))
    process = section(page, "전형절차/방법")
    bonus_yn, bonus = judge_bonus(f"{section(page, '우대내용')}\n{process}")
    exam_tags = judge_exam(process)
    process = " ".join(process.split())[:220] or "공고문 확인"

    files = [
        (name.strip(), lambda url=url: fetch_bytes(html.unescape(url)))
        for url, name in re.findall(r'href="([^"]+)"[^>]*>\s*([^<]+\.(?:pdf|hwpx?|zip))\s*</a>', page, re.I)
    ]
    return {
        "files": files,
        "jobType": job_type,
        "start": "20" + "-".join(start.groups()) if start else "",
        "headcount": fields.get("채용인원", ""),
        "regions": to_regions(fields.get("근무지", "")),
        "bachelorReq": f"{fields.get('학력정보', '학력 공고문 확인')} · {fields.get('채용구분', '')}".rstrip(" ·"),
        "bonusYn": bonus_yn,
        "bonus": bonus,
        "examTags": exam_tags,
        "process": process,
    }


def scrape_alio(prev: dict[str, dict]) -> tuple[list[dict], int]:
    rows, page_no = [], 1
    while True:
        query = urllib.parse.urlencode({**ALIO_FILTER, "pageNo": page_no}, doseq=True)
        page = fetch(f"{ALIO}/recruit.do?{query}")
        got = parse_alio_list(page)
        if not got and (page_no == 1 or "마감일" not in page):  # 점검 화면을 '공고 없음'으로 보면 공고가 모두 사라짐
            raise ValueError("목록을 읽지 못함")
        rows += got
        if len(got) < 30:
            break
        page_no += 1

    rows = [r for r in rows if not SKIP_TITLE.search(r["title"])]
    view = lambda r: f"{ALIO}/recruitview.do?idx={r['idx']}"
    # 상세 페이지와 공고문은 새 공고와 마감일이 바뀐 공고만 받음
    new = [r for r in rows if is_new(prev, f"alio-{r['idx']}", r["end"])]

    def detail(r: dict) -> dict:
        d = parse_alio_detail(fetch(view(r)))
        d["read"] = read_files(d.pop("files"))
        return d

    with ThreadPoolExecutor(4) as pool:
        details = dict(zip((r["idx"] for r in new), pool.map(lambda r: attempt(detail, r), new)))

    cards = []
    for r in rows:
        card_id = f"alio-{r['idx']}"
        d = details.get(r["idx"])
        if d is None:
            if card_id in prev:
                cards.append(refresh(prev[card_id], r["title"], r["end"]))
            continue
        headcount, read = d.pop("headcount"), d.pop("read")
        card = make_card(
            card_id, "금융공기업" if r["agency"].startswith(FINANCE_ORGS) else "공기업·공공기관",
            r["agency"], r["title"], d.pop("jobType"), d.pop("start") or r["posted"], r["end"],
            posted=r["posted"], periodNote=" · ".join(x for x in (f"근무지 {r['area']}", headcount and f"채용 {headcount}") if x),
            url=view(r), urlLabel="잡알리오 공고", **d,
        )
        cards.append(finish(card, *read, prev))
    return cards, list(details.values()).count(None)


# ---------- 서울시 채용시험 게시판 (서울시 공사·출연기관) ----------
def scrape_seoul(prev: dict[str, dict]) -> tuple[list[dict], int]:
    rows = [
        (no.group(1), [text(td) for td in re.findall(r"<td[^>]*>(.*?)</td>", tr, re.S)])
        for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", fetch(f"{SEOUL}?{urllib.parse.urlencode(SEOUL_LIST)}"), re.S)
        if (no := re.search(r"fnTbbsView\('(\d+)'\)", tr))
    ]
    if not rows:
        raise ValueError("목록을 읽지 못함")
    cards, skipped = [], 0
    for no, tds in rows:
        title, dept, posted, end = tds[1].removesuffix("파일있음").strip(), *tds[2:5]
        agency = next((name for key, name in SEOUL_ORGS.items() if key in f"{title}{dept}".replace(" ", "")), "")
        if not agency or SKIP_TITLE.search(title) or (LOCAL_SKIP.search(title) and not GOJOBS_OFFICE.search(title)):
            continue
        card_id, url = f"seoul-{no}", f"{SEOUL}?bbsNo=166&nttNo={no}"
        if not is_new(prev, card_id, end):
            cards.append(refresh(prev[card_id], title, end))
            continue
        page = attempt(fetch, url)
        if page is None:
            skipped += 1
            if card_id in prev:
                cards.append(refresh(prev[card_id], title, end))
            continue
        # 첨부 파일 서버(seoulboard.seoul.go.kr)는 robots.txt로 자동 접근을 막아 두어 글 본문만 읽음
        body = re.search(r"글자 크기 작게 변경(.*?)(?:본 저작물은|페이지 만족도)", text_lines(re.sub(r"<script.*?</script>", "", page, flags=re.S)), re.S)
        card = read_notice(make_card(
            card_id, "지방공기업", agency, title, local_job_type(title), posted, end, posted=posted,
            process="공고문 확인", regions=["서울"], url=url, urlLabel="서울시 채용공고",
        ), body.group(1) if body else "")
        if card["bonus"].startswith("첨부 공고문에서"):
            card["bonus"] = "공고문에서 확인하세요."
        cards.append(card)
    return cards, skipped


# ---------- 나라일터 (정부·지자체·학교 청년인턴과 사무·행정직) ----------
def gojobs_job_type(text_: str) -> str:
    if "청년인턴" in text_:
        return "청년인턴"
    if GOJOBS_TEMP.search(text_):
        return TEMP
    return "무기계약직" if GOJOBS_PERMANENT.search(text_) else "확인 필요"


def local_job_type(title: str) -> str:
    known = gojobs_job_type(title)
    return "정규직" if known == "확인 필요" and re.search("정규직|일반직|신입", title) else known


def scrape_gojobs(prev: dict[str, dict]) -> tuple[list[dict], int]:
    # shortcut: 검색어마다 최근 30건만 봄, 6시간 사이에 그보다 많이 올라오면 GOJOBS_PAGES를 늘림
    cards = {i: c for i, c in prev.items() if i.startswith("gojobs-") and not SKIP_TITLE.search(c["role"])}
    new, failed = {}, 0
    for keyword in GOJOBS_KEYWORDS:
        for page_no in range(1, GOJOBS_PAGES + 1):
            page = attempt(fetch, f"{GOJOBS}/apmList.do", {
                "menuNo": "401", "mngrMenuYn": "N", "selMenuNo": "400", "upperMenuNo": "",
                "searchKeyword": keyword, "pageIndex": page_no,
            })
            if page is None:
                failed += 1
                break
            rows = 0
            for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", page, re.S):
                tds = [text(td) for td in re.findall(r"<td[^>]*>(.*?)</td>", tr, re.S)]
                emp = re.search(r"['\"](\d{5,})['\"]", tr)
                if len(tds) < 5 or not emp:
                    continue
                rows += 1
                title, end = tds[1], re.search(r"\d{4}-\d{2}-\d{2}", tds[4])
                local = LOCAL_ORG.search(tds[2]) and LOCAL_HIRE.search(title) and not GOJOBS_TEMP.search(title) and not LOCAL_SKIP.search(title)
                if not end or SKIP_TITLE.search(title) or not ("청년인턴" in title or GOJOBS_OFFICE.search(title) or local):
                    continue
                card_id = f"gojobs-{emp.group(1)}"
                if is_new(prev, card_id, end.group(0)):
                    new[card_id] = (emp.group(1), title, tds[2], end.group(0))
                if card_id in cards:
                    cards[card_id] = refresh(cards[card_id], title, end.group(0))
            if rows < 10:
                break
        if failed == 2:  # 자주 멈추는 사이트라 계속 기다리면 전체 제한 시간을 넘김
            break
    if failed == 2 and not new:
        raise TimeoutError("검색 결과를 받지 못함")

    def build(card_id: str) -> dict:
        emp_no, title, agency, end = new[card_id]
        url = f"{GOJOBS}/apmView.do?empmnsn={emp_no}&menuNo=401&mngrMenuYn=N&selMenuNo=400"
        page = fetch(url)
        fields = {text(k): text(v) for k, v in re.findall(r"<th[^>]*>(.*?)</th>\s*<td[^>]*>(.*?)</td>", page, re.S)}
        files = [
            (html.unescape(name), lambda name=name, uuid=uuid, gbn=gbn: fetch_bytes(f"{GOJOBS}/downFile.do", {"filenm": html.unescape(name), "uuid": uuid, "saveGbn": gbn}))
            for name, uuid, gbn in dict.fromkeys(re.findall(r"gfn_fileDown\('([^']+)','([^']+)','([^']+)'\)", page))
        ]
        date = lambda key: (re.search(r"\d{4}-\d{2}-\d{2}", fields.get(key, "")) or [""])[0]
        posted = date("등록일") or date("접수시작일") or datetime.now(KST).strftime("%Y-%m-%d")
        area, grade = fields.get("근무지역", ""), fields.get("채용직급", "")
        card = make_card(
            card_id, "지방공기업" if LOCAL_ORG.search(agency) else "정부·학교 사무직", agency, title,
            (local_job_type if LOCAL_ORG.search(agency) else gojobs_job_type)(f"{title} {grade}"),
            date("접수시작일") or posted, end, posted=posted,
            periodNote=" · ".join(x for x in (area and f"근무지 {area}", grade and f"채용 {grade}") if x),
            process="공고문 확인", regions=to_regions(area), url=url, urlLabel="나라일터 공고",
        )
        return finish(card, *read_files(files), prev)

    with ThreadPoolExecutor(4) as pool:
        built = dict(zip(new, pool.map(lambda i: attempt(build, i), new)))
    cards.update({i: c for i, c in built.items() if c})
    return list(cards.values()), failed + list(built.values()).count(None)


SOURCES = (
    ("잡알리오", "alio-", scrape_alio),
    ("서울시", "seoul-", scrape_seoul),
    ("나라일터", "gojobs-", scrape_gojobs),
)


def load_previous() -> dict:
    try:
        raw = OUT_FILE.read_text(encoding="utf-8")
        return json.loads(raw[raw.index("{") : raw.rindex("}") + 1])
    except (OSError, ValueError) as e:
        print(f"이전 데이터 없음: {type(e).__name__}: {e}")
        return {}


def collect() -> dict:
    now = datetime.now(KST)
    today = now.strftime("%Y-%m-%d")
    prev = load_previous()
    prev_cards = {c["id"]: c for c in prev.get("cards", [])}

    cards, sources, failed = [], [], 0
    for name, prefix, scrape in SOURCES:
        try:
            got, skipped = scrape(prev_cards)
            note = f" ({skipped}건 조회 실패, 다음 수집 때 다시 시도)" if skipped else ""
        except Exception as e:
            print(f"[{name}] 수집 실패: {type(e).__name__}: {e}")
            failed += 1
            got, note = [c for i, c in prev_cards.items() if i.startswith(prefix)], " (조회 실패, 이전 결과 유지)"
        got = [c for c in got if is_open(c, today) and c["id"] not in SKIP_IDS]
        sources.append((name, prefix, note))
        cards += got

    # 같은 공고가 나라일터에도 올라오면 잡알리오·서울시 쪽만 남김
    same = lambda c: (re.sub(r"재단법인|\(재\)|\(SH\)|특별시|시(?=[가-힣]+(?:재단|진흥원))|\s", "", c["agency"]), c["end"][:10], c["jobType"])
    others = {same(c) for c in cards if not c["id"].startswith("gojobs-")}
    cards = [c for c in cards if not (c["id"].startswith("gojobs-") and same(c) in others)]
    cards.sort(key=lambda c: (c["posted"], c["id"]), reverse=True)
    for c in cards:  # 앱의 '지난 방문 이후 새 공고' 기준. 첫 수집은 전부 새 공고로 보이지 않게 등록일을 씀
        seen = prev_cards.get(c["id"], {}).get("seenAt")
        c.setdefault("seenAt", seen or (now.isoformat(timespec="seconds") if prev_cards else f"{c['posted']}T00:00:00+09:00"))

    all_failed = failed == len(SOURCES)
    return {
        # 새로 받은 게 없으면 '마지막 갱신' 시각을 올리지 않음
        "lastUpdatedKST": prev.get("lastUpdatedKST", "-") if all_failed else now.strftime("%Y-%m-%d %H:%M KST"),
        "sources": [f"{name} {sum(c['id'].startswith(prefix) for c in cards)}건{note}" for name, prefix, note in sources],
        "cards": cards,
    }


def main() -> None:
    payload = collect()
    OUT_FILE.write_text(
        "// scripts/fetch_notices.py가 6시간마다 갱신합니다. 직접 고치지 마세요.\n"
        f"window.LIVE_NOTICES = {json.dumps(payload, ensure_ascii=False, indent=2)};\n",
        encoding="utf-8",
    )
    print(f"{payload['lastUpdatedKST']} | {', '.join(payload['sources'])}")


if __name__ == "__main__":
    main()
