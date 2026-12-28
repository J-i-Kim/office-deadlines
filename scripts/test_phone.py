"""아이폰(WebKit)과 안드로이드(Chromium) 화면에서 손가락으로 눌러 보는 검사.

GitHub Actions(.github/workflows/test.yml)에서 브라우저별로 동시에 돌립니다.
실행: python scripts/test_phone.py webkit 또는 chromium
"""
import http.server
import shutil
import sys
import tempfile
import threading
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
OPEN_FILTERS = '  $("btn-filters").addEventListener("click", () => $("filters").showModal());\n'
failed = []


class Pages(http.server.SimpleHTTPRequestHandler):
    """GitHub Pages처럼 파일을 10분 동안 캐시하게 하는 서버. root를 바꾸면 새 버전을 배포한 것과 같음."""

    root = ROOT

    def __init__(self, *args):
        super().__init__(*args, directory=str(Pages.root))

    def do_GET(self):
        if Pages.root is None:  # 인터넷이 끊긴 것처럼 아무 답도 하지 않음
            self.close_connection = True
            return
        del self.headers["If-Modified-Since"]  # 복사한 파일은 수정 시각이 뒤바뀌어 있음
        super().do_GET()

    def end_headers(self):
        self.send_header("Cache-Control", "max-age=600")
        super().end_headers()

    def log_message(self, *args):
        pass


def check(name, ok, info=""):
    print("OK " if ok else "BAD", name, info)
    if not ok:
        failed.append(name)


def is_open(page, dialog):
    return page.evaluate("id => document.getElementById(id).open", dialog)


def visit(page, url):
    page.goto(url)
    page.wait_for_selector("article")


def test_taps(context, url, name):
    page = context.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    visit(page, url)
    cards = page.locator("article")
    total = cards.count()

    page.tap("#btn-filters")
    check(f"{name}: 필터 창 열림", is_open(page, "filters") and page.is_visible("#filter-result"))
    area = page.locator("#filter-area button").first
    count = int(area.locator("span").inner_text())
    area.tap()
    check(f"{name}: 몇 건 보기 숫자", page.inner_text("#filter-result") == f"{count}건 보기", page.inner_text("#filter-result"))
    page.tap("#filter-result")
    check(f"{name}: 몇 건 보기로 닫힘", not is_open(page, "filters"))
    check(f"{name}: 고른 지역만 남음", cards.count() == count < total, f"{cards.count()} / {total}")
    visit(page, url)
    check(f"{name}: 다시 열어도 필터 유지", cards.count() == count)

    page.tap("#btn-filters")
    page.tap("#filters summary")
    check(f"{name}: 더 보기 펼침", page.is_visible("#sort-select"))
    page.locator("#filters [data-reset]").tap()
    page.tap("#filters .modal-x")
    check(f"{name}: 초기화하고 X로 닫힘", not is_open(page, "filters") and cards.count() == total)

    page.tap("#btn-add-item")
    check(f"{name}: 공고 추가 창 열림", is_open(page, "modal"))
    page.tap("#modal .modal-x")
    check(f"{name}: 공고 추가 창 X로 닫힘", not is_open(page, "modal"))

    page.locator("article summary").first.tap()
    check(f"{name}: 자세히 펼침", page.locator("article .more dl").first.is_visible())
    check(f"{name}: 가로로 넘치지 않음", page.evaluate("document.documentElement.scrollWidth <= innerWidth"))
    check(f"{name}: 오류 없음", not errors, errors[:2])


def test_update(engine, options, url, name):
    """옛 버전을 쓰던 폰이 배포 직후 다시 열어도 화면(index.html)과 프로그램(app.js)이 같은 새 버전이어야 함."""
    with tempfile.TemporaryDirectory() as tmp:
        old = Path(tmp) / "old"
        shutil.copytree(ROOT, old, ignore=shutil.ignore_patterns(".git"))
        for file, new, before in (("app.js", OPEN_FILTERS, ""), ("index.html", 'id="btn-filters"', 'id="btn-old"')):
            text = (old / file).read_text(encoding="utf-8")
            assert text.count(new) == 1
            (old / file).write_text(text.replace(new, before), encoding="utf-8")

        for how in ("새로고침", "껐다 켜기"):
            Pages.root = old
            profile = tempfile.mkdtemp(dir=tmp)
            context = engine.launch_persistent_context(profile, **options)
            page = context.pages[0]
            visit(page, url)
            page.evaluate("navigator.serviceWorker.ready.then(() => true)")
            visit(page, url)
            page.wait_for_timeout(1000)
            Pages.root = ROOT
            if how == "껐다 켜기":
                context.close()
                context = engine.launch_persistent_context(profile, **options)
                page = context.pages[0]
            for when, address in (("업데이트 직후", url), ("인터넷 끊김", url + "?x=1")):
                visit(page, address)
                opened = page.locator("#btn-filters").count() == 1
                if opened:
                    page.tap("#btn-filters")
                check(f"{name}: {how}, {when}에도 필터 열림", opened and is_open(page, "filters"))
                page.wait_for_timeout(1000)
                Pages.root = None
            context.close()


server = http.server.ThreadingHTTPServer(("localhost", 0), Pages)
threading.Thread(target=server.serve_forever, daemon=True).start()
base = f"http://localhost:{server.server_port}/"
device = {"webkit": "iPhone 14", "chromium": "Pixel 7"}[sys.argv[1]]
with sync_playwright() as p:
    engine = getattr(p, sys.argv[1])
    options = {**p.devices[device], "locale": "ko-KR", "timezone_id": "Asia/Seoul"}
    options.pop("default_browser_type")
    try:
        browser = engine.launch()
        test_taps(browser.new_context(**options), base, device)
        browser.close()
        test_update(engine, options, base, device)
    except Exception as e:
        check(f"{device}: 검사 중단", False, str(e)[:300])
print("실패", len(failed))
raise SystemExit(bool(failed))
