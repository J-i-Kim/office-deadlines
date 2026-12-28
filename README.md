# 채용마감: 공무원·공기업 사무행정

학사·신입이 지원할 수 있는 공무원·공기업 사무행정 채용을 모아 마감까지 초 단위로 보여 주는 웹앱입니다.
휴대폰 홈 화면에 추가하면 앱처럼 쓸 수 있습니다.

## 구성

| 파일 | 내용 |
|---|---|
| `data.js` | 사람이 조사해 넣는 정기 채용 일정 (공무원 시험, 공기업 공채) |
| `live_notices.js` | 자동 수집한 공고. 직접 고치지 않음 |
| `scripts/fetch_notices.py` | 잡알리오·서울시 채용시험 게시판·나라일터 수집 |
| `.github/workflows/update-notices.yml` | 6시간마다 수집 (KST 00:20, 06:20, 12:20, 18:20) |

## 일정 고치기

`data.js`에서 날짜를 고쳐 올리면 모든 기기에 반영됩니다.

- `status`: `confirmed`(공식 공고로 확인), `estimated`(지난 일정으로 잡은 예상), `rolling`(수시·날짜 미정)
- `bonusYn`: `yes`(자격증 가산 있음), `pro`(변호사·회계사 등 전문자격만), `no`(없음), `unknown`(확인 필요)

## 확인

```bash
node scripts/test_app.js
pip install pymupdf==1.27.1 olefile==0.47
python scripts/test_fetch_notices.py
```

날짜·과목·가산점은 참고 자료입니다. 지원 전에 공고문 원문을 확인하세요.
