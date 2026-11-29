"""라이브 Pages URL 검증 — 렌더링·계산·테마 전환·PNG 저장·문서 전환·모바일.

실행: cd /workspace && LD_LIBRARY_PATH=/workspace/.tmp/root/usr/lib/x86_64-linux-gnu \
      python3 work/oneclick-quote-deploy/verify_live.py
"""
import os, hashlib, urllib.request
from playwright.sync_api import sync_playwright

LIVE = "https://bom636365-458.github.io/oneclick-quote/"
SRC = "/workspace/apps/oneclick-quote/index.html"
CHROME = "/workspace/.pw-browsers/chromium-1255/chrome-linux64/chrome"
UA = ("Mozilla/5.0 (iPhone; CPU iPhone OS 17_5 like Mac OS X) AppleWebKit/605.1.15 "
      "(KHTML, like Gecko) Version/17.5 Mobile/15E148 Safari/604.1")
OUT = "/workspace/browser"

results = []
def check(name, cond, detail=""):
    results.append((name, bool(cond), detail))
    print(("PASS " if cond else "FAIL ") + name + ((" | " + str(detail)) if detail != "" else ""))

def money(p, sel):
    return p.locator(sel).inner_text().strip()

# 1) HTTP / sha256
req = urllib.request.Request(LIVE, headers={"Cache-Control": "no-cache"})
body = urllib.request.urlopen(req, timeout=30).read()
live_sum = hashlib.sha256(body).hexdigest()
src_sum = hashlib.sha256(open(SRC, "rb").read()).hexdigest()
check("HTTP 200 + sha256 일치", live_sum == src_sum, live_sum)

try:
    with sync_playwright() as pw:
        b = pw.chromium.launch(executable_path=CHROME)

        # ---------------- 데스크톱 ----------------
        ctx = b.new_context(viewport={"width": 1440, "height": 900}, device_scale_factor=2,
                            accept_downloads=True)
        page = ctx.new_page()
        errs, cerrs, failed = [], [], []
        page.on("pageerror", lambda e: errs.append(str(e)))
        page.on("console", lambda m: cerrs.append(m.text) if m.type == "error" else None)
        page.on("requestfailed", lambda r: failed.append(r.url + " :: " + str(r.failure)))
        page.goto(LIVE, wait_until="load")
        page.wait_for_timeout(1200)

        check("제목 견적서", page.locator("#pTitle").inner_text() == "견적서", page.locator("#pTitle").inner_text())
        check("킥커 QUOTATION", page.locator("#pKicker").inner_text() == "QUOTATION")
        check("공급자 렌더", page.locator("#pCoName").inner_text().strip() != "", page.locator("#pCoName").inner_text())
        check("품목 3행", page.locator("#pRows tr").count() == 3, page.locator("#pRows tr").count())
        check("기본 계산: 공급가액 1,500,000", money(page, "#pSupply") == "1,500,000", money(page, "#pSupply"))
        check("기본 계산: 부가세 150,000", money(page, "#pVat") == "150,000", money(page, "#pVat"))
        check("기본 계산: 합계 1,650,000", money(page, "#pTotal") == "1,650,000", money(page, "#pTotal"))
        check("한글 금액", page.locator("#pWords").inner_text() == "일백육십오만원정", page.locator("#pWords").inner_text())
        check("A4 비율", abs(page.evaluate("() => {const r=document.querySelector('#paper').getBoundingClientRect(); return r.width/r.height;}") - 210/297) < 0.01)
        check("외부 요청 실패 0", len(failed) == 0, failed)
        page.screenshot(path=f"{OUT}/oneclick_live_desktop.png")
        page.locator("#paper").screenshot(path=f"{OUT}/oneclick_live_paper.png")

        # 계산: 수량 변경
        page.locator('[data-i="0"][data-f="qty"]').fill("3")
        page.wait_for_timeout(400)
        check("수량 3 → 행 금액 3,600,000", page.locator('.item[data-i="0"] .i-amt').inner_text() == "3,600,000",
              page.locator('.item[data-i="0"] .i-amt').inner_text())
        check("수량 3 → 합계 4,290,000", money(page, "#pTotal") == "4,290,000", money(page, "#pTotal"))
        page.locator('[data-i="0"][data-f="qty"]').fill("1")
        page.wait_for_timeout(300)

        # 세금 모드 포함/면세
        page.locator('#taxSeg button[data-tax="incl"]').click(); page.wait_for_timeout(350)
        check("부가세 포함: 합계 1,500,000 / 공급 1,363,636 / 세액 136,364",
              (money(page, "#pTotal"), money(page, "#pSupply"), money(page, "#pVat")) == ("1,500,000", "1,363,636", "136,364"),
              (money(page, "#pTotal"), money(page, "#pSupply"), money(page, "#pVat")))
        page.locator('#taxSeg button[data-tax="exempt"]').click(); page.wait_for_timeout(350)
        check("면세: 부가세 0 / 합계 1,500,000", money(page, "#pVat") == "0" and money(page, "#pTotal") == "1,500,000")
        page.locator('#taxSeg button[data-tax="excl"]').click(); page.wait_for_timeout(350)
        check("별도 복귀: 1,650,000", money(page, "#pTotal") == "1,650,000")

        # 할인
        page.fill('[data-k="discount"]', "100000"); page.wait_for_timeout(400)
        check("할인 100,000 → 합계 1,540,000", money(page, "#pTotal") == "1,540,000", money(page, "#pTotal"))
        page.fill('[data-k="discount"]', "0"); page.wait_for_timeout(300)

        # 문서 전환
        page.locator('.docseg button[data-doc="statement"]').click(); page.wait_for_timeout(400)
        check("거래명세서 전환 (제목/번호 TS)", page.locator("#pTitle").inner_text() == "거래명세서"
              and page.locator("#pNo").inner_text().startswith("TS-"), page.locator("#pNo").inner_text())
        page.locator('.docseg button[data-doc="quote"]').click(); page.wait_for_timeout(300)

        # 테마 전환 3종
        for theme, cssvar, expect in [("emerald", "--d-accent", "#047857"),
                                      ("black", "--d-ink", "#0B0B0C"),
                                      ("navy", "--d-accent", "#1E3A8A")]:
            page.locator(f'.themes button[data-theme="{theme}"]').click(); page.wait_for_timeout(350)
            got_theme = page.evaluate("() => document.body.dataset.theme")
            got = page.evaluate(f"() => getComputedStyle(document.body).getPropertyValue('{cssvar}').trim()")
            check(f"테마 {theme}: data-theme + {cssvar}={expect}", got_theme == theme and got.lower() == expect.lower(),
                  f"{got_theme}/{got}")
            page.locator("#paper").screenshot(path=f"{OUT}/oneclick_live_theme_{theme}.png")
        page.locator('.themes button[data-theme="navy"]').click(); page.wait_for_timeout(300)

        # PNG 저장
        with page.expect_download(timeout=30000) as dl:
            page.locator(".js-png").first.click()
        d = dl.value
        png = f"{OUT}/oneclick_live_export.png"
        d.save_as(png)
        size = os.path.getsize(png)
        check("PNG 다운로드 파일명", d.suggested_filename.startswith("견적서_") and d.suggested_filename.endswith(".png"),
              d.suggested_filename)
        check("PNG 크기 >100KB", size > 100_000, size)
        from PIL import Image
        im = Image.open(png)
        check("PNG 해상도 1588x2246", im.size == (1588, 2246), im.size)
        gray = im.convert("L").resize((200, 283))
        nonwhite = sum(1 for v in gray.getdata() if v < 230) / (200 * 283)
        check("PNG 내용 렌더(잉크 2%+)", nonwhite > 0.02, round(nonwhite, 4))

        # 새로고침 후 localStorage 유지
        page.fill('[data-k="supplier.name"]', "노트웍스 디자인랩"); page.wait_for_timeout(450)
        page.reload(wait_until="load"); page.wait_for_timeout(1000)
        check("새로고침 후 자동저장 유지", page.locator("#pCoName").inner_text() == "노트웍스 디자인랩",
              page.locator("#pCoName").inner_text())
        page.locator("#btnReset").click(); page.wait_for_timeout(250)
        page.locator("#btnReset").click(); page.wait_for_timeout(600)
        check("초기화 복귀", page.locator("#pCoName").inner_text() == "스튜디오 노트", page.locator("#pCoName").inner_text())

        check("데스크톱 가로 오버플로 없음", page.evaluate("() => document.documentElement.scrollWidth") <= 1440,
              page.evaluate("() => document.documentElement.scrollWidth"))
        check("데스크톱 콘솔 에러 0", len(cerrs) == 0, cerrs)
        check("데스크톱 페이지 에러 0", len(errs) == 0, errs)
        ctx.close()

        # ---------------- 모바일 390 ----------------
        m = b.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2,
                          is_mobile=True, has_touch=True, user_agent=UA, accept_downloads=True)
        p = m.new_page()
        me, mc = [], []
        p.on("pageerror", lambda e: me.append(str(e)))
        p.on("console", lambda x: mc.append(x.text) if x.type == "error" else None)
        p.goto(LIVE, wait_until="load"); p.wait_for_timeout(1200)
        check("모바일: 입력 탭 기본", p.evaluate("() => document.body.dataset.tab") == "edit")
        check("모바일: 가로 오버플로 없음", p.evaluate("() => document.documentElement.scrollWidth") == 390,
              p.evaluate("() => document.documentElement.scrollWidth"))
        p.screenshot(path=f"{OUT}/oneclick_live_mobile_edit.png")
        p.locator('.mtabs button[data-tab="view"]').click(); p.wait_for_timeout(600)
        box = p.evaluate("() => {const r=document.querySelector('#paper').getBoundingClientRect(); return [Math.round(r.width), Math.round(r.left), Math.round(r.right)];}")
        check("모바일: A4 미리보기 화면 안", box[1] >= 0 and box[2] <= 390 and box[0] > 330, box)
        p.screenshot(path=f"{OUT}/oneclick_live_mobile_view.png")
        with p.expect_download(timeout=30000) as dl2:
            p.locator(".mobilebar .js-png").click()
        check("모바일: PNG 저장", os.path.getsize(dl2.value.path()) > 100_000)
        check("모바일: 콘솔/페이지 에러 0", len(mc) == 0 and len(me) == 0, (mc, me))
        m.close()
        b.close()
finally:
    ok = sum(1 for _, c, _ in results if c)
    print(f"\n== {ok}/{len(results)} PASS ==")
    for n, c, det in results:
        if not c:
            print("FAILED:", n, det)
