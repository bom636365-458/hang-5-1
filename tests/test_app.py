import asyncio, json, os, sys, subprocess, time
os.environ.setdefault("LD_LIBRARY_PATH", "/workspace/.libs:/workspace/.tmp/root/usr/lib/x86_64-linux-gnu")
from playwright.async_api import async_playwright
CHROME = "/workspace/.pw-browsers/chromium-1255/chrome-linux64/chrome"

ROOT = "/workspace/work/ilpum-5-1"
SHOTS = os.path.join(ROOT, "_check/shots")
os.makedirs(SHOTS, exist_ok=True)
URL = "http://127.0.0.1:8765/index.html"

results = []
def check(name, cond, detail=""):
    results.append((name, bool(cond), detail))
    print(("PASS " if cond else "FAIL ") + name + (" :: " + str(detail) if detail else ""))

async def draw_stroke(page, sel, pts):
    box = await page.locator(sel).bounding_box()
    x0 = box["x"] + box["width"] * pts[0][0]
    y0 = box["y"] + box["height"] * pts[0][1]
    await page.mouse.move(x0, y0)
    await page.mouse.down()
    for (nx, ny) in pts[1:]:
        await page.mouse.move(box["x"] + box["width"] * nx, box["y"] + box["height"] * ny, steps=6)
    await page.mouse.up()

async def ink_pixels(page, sel):
    return await page.evaluate("""(sel) => {
        const c = document.querySelector(sel); const d = c.getContext('2d').getImageData(0,0,c.width,c.height).data;
        let n=0; for (let i=3;i<d.length;i+=4) if (d[i]>10) n++; return n; }""", sel)

async def main():
    async with async_playwright() as p:
        browser = await p.chromium.launch(executable_path=CHROME, args=["--no-sandbox"])
        # ───────── desktop ─────────
        ctx = await browser.new_context(viewport={"width": 1280, "height": 900}, accept_downloads=True)
        page = await ctx.new_page()
        errors = []
        page.on("console", lambda m: errors.append("console:" + m.text) if m.type == "error" else None)
        page.on("pageerror", lambda e: errors.append("pageerror:" + str(e)))
        bad = []
        page.on("response", lambda r: bad.append(str(r.status) + " " + r.url) if r.status >= 400 else None)
        await page.goto(URL)
        await page.wait_for_selector(".chip")
        await page.wait_for_function("() => document.querySelector('.page-img') && document.querySelector('.page-img').complete && document.querySelector('.page-img').naturalWidth > 0")
        check("desktop: 18 chips", await page.locator(".chip").count() == 18, await page.locator(".chip").count())
        check("desktop: starts at page 98", (await page.locator(".sheet-label b").first.text_content()) == "98쪽")
        check("desktop: section bar", "혼합 계산의 순서" in (await page.locator("#sectionName").text_content()), await page.locator("#sectionName").text_content())
        check("desktop: 1 sheet visible", await page.locator(".sheet").count() == 1)
        await page.screenshot(path=os.path.join(SHOTS, "desktop_01_image.png"))

        # chips click
        await page.locator(".chip", has_text="104").click()
        check("desktop: chip 104 -> page 104", (await page.locator(".sheet-label b").first.text_content()) == "104쪽")
        check("desktop: chip 104 section", "4. 혼합 계산의 활용" in (await page.locator("#sectionName").text_content()), await page.locator("#sectionName").text_content())
        # prev / next buttons
        await page.locator("#nextBtn").click()
        check("next -> 105", (await page.locator(".sheet-label b").first.text_content()) == "105쪽")
        await page.locator("#prevBtn").click()
        await page.locator("#prevBtn").click()
        check("prev x2 -> 103", (await page.locator(".sheet-label b").first.text_content()) == "103쪽")
        # jump input
        await page.fill("#jumpInput", "120")
        await page.locator("#jumpForm button").click()
        check("jump 120 -> 120", (await page.locator(".sheet-label b").first.text_content()) == "120쪽")
        await page.fill("#jumpInput", "111")
        await page.locator("#jumpForm button").click()
        await page.wait_for_timeout(200)
        check("jump 111 -> toast and stay", (await page.locator(".sheet-label b").first.text_content()) == "120쪽" and "아직 없어요" in (await page.locator("#toast").text_content()), await page.locator("#toast").text_content())
        # keyboard
        await page.keyboard.press("ArrowLeft")
        check("keyboard ArrowLeft -> 119", (await page.locator(".sheet-label b").first.text_content()) == "119쪽")
        await page.keyboard.press("ArrowRight")
        check("keyboard ArrowRight -> 120", (await page.locator(".sheet-label b").first.text_content()) == "120쪽")
        check("desktop: next disabled at last page", await page.locator("#nextBtn").is_disabled())

        # text mode
        await page.locator("#modeText").click()
        await page.wait_for_selector(".text-sheet")
        check("text: text-sheet rendered", await page.locator(".text-sheet").count() == 1)
        probs = await page.locator(".text-sheet .problem").count()
        check("text: page 120 has 8 problems", probs == 8, probs)
        first_stem = await page.locator(".text-sheet .problem .p-stem").first.text_content()
        check("text: stem content", "정사각형 4개" in first_stem, first_stem[:40])
        ans0 = page.locator(".text-sheet .answer").first
        check("text: answer hidden by default", await ans0.is_hidden())
        await page.locator(".text-sheet .ans-toggle").first.click()
        check("text: answer opens", await ans0.is_visible())
        check("text: answer content", "3가지" in (await ans0.text_content()))
        await page.locator(".text-sheet .tx-allbtn").click()
        check("text: all answers open (8/8)", await page.evaluate("() => [...document.querySelectorAll('.text-sheet .answer')].filter(a=>!a.hidden).length") == 8)
        await page.locator(".text-sheet .tx-allbtn").click()
        await page.screenshot(path=os.path.join(SHOTS, "desktop_04_text.png"))
        await page.locator(".chip", has_text="99").click()
        check("text: chip nav works", (await page.locator(".text-sheet .tx-page").text_content()) == "99")
        check("text: 7 problems page 99", await page.locator(".text-sheet .problem").count() == 7)
        await page.screenshot(path=os.path.join(SHOTS, "desktop_05_text_99.png"))

        # ── 텍스트 보기: 그림·도형·기호 보강 (인라인 SVG·기호 배지·카드) ──
        async def svg_texts(page_no):
            await page.locator(".chip", has_text=str(page_no)).click()
            await page.wait_for_timeout(150)
            return " ".join(await page.locator(".text-sheet svg.vis-svg text").all_text_contents())

        check("text 99: 2 step-arrow diagrams", await page.locator(".text-sheet svg.vis-svg").count() == 2, await page.locator(".text-sheet svg.vis-svg").count())
        t99 = " ".join(await page.locator(".text-sheet svg.vis-svg text").all_text_contents())
        check("text 99: arrow diagram expressions", "15+9" in t99 and "20\u22122" in t99, t99[:60])
        t100 = await svg_texts(100)
        check("text 100: match cards 2 expressions + 2 numbers", "{34\u2212(15+20)\u00f75}\u00d73" in t100 and "81" in t100 and "82" in t100, t100[:80])
        check("text 100: match list not duplicated", await page.locator('.problem[data-no="12"] .p-choices').count() == 0 and await page.locator('.problem[data-no="12"] .p-items').count() == 0)
        t102 = await svg_texts(102)
        check("text 102: matrix notation svg", "69" in t102 and "\u00d7" in t102, t102[:80])
        check("text 102: [보기] tab box", (await page.locator('.problem[data-no="32"] .boki-tab').text_content()) == "보기")
        t105 = await svg_texts(105)
        check("text 105: tape diagrams", await page.locator(".text-sheet svg.vis-svg").count() == 2 and all(x in t105 for x in ["50cm", "2cm", "3cm", "5cm"]), t105[:120])
        check("text 105: no answer in svg", "146" not in t105 and "114" not in t105)
        t120 = await svg_texts(120)
        check("text 120: square pattern svg in 보기 box", await page.locator(".text-sheet .boki-box .vis-svg").count() == 1)
        check("text 120: no answer in svg", "3가지" not in t120)
        check("text 120: inline 보기 badge", await page.locator('.problem[data-no="73"] .p-stem .t-boki').count() == 1)
        await page.locator(".chip", has_text="98").click()
        await page.wait_for_timeout(120)
        check("text 98: □ rendered as sym boxes", await page.locator('.problem[data-no="2"] .sym.sq').count() >= 5)
        check("text 98: ㄱ~ㅂ choices box 2 cols", await page.locator('.problem[data-no="4"] .boki-box .p-choices.cols2 li').count() == 6)
        await page.locator(".chip", has_text="108").click()
        await page.wait_for_timeout(120)
        check("text 108: ○ and □ inline shapes", await page.locator('.problem[data-no="81"] .sym.cir').count() >= 3 and await page.locator('.problem[data-no="83"] .sym.sq').count() >= 4)
        await page.locator(".chip", has_text="117").click()
        await page.wait_for_timeout(120)
        check("text 117: number cards", [c.strip() for c in await page.locator('.problem[data-no="56"] .card').all_text_contents()] == ["3", "8", "2", "7"])
        await page.locator(".chip", has_text="119").click()
        await page.wait_for_timeout(120)
        check("text 119: circled labels as badges", await page.locator('.problem[data-no="67"] .ci').count() >= 4)
        await page.locator(".chip", has_text="120").click()
        await page.wait_for_timeout(150)
        await page.screenshot(path=os.path.join(SHOTS, "desktop_09_text_120_visual.png"))

        # back to image at page 98
        await page.locator("#modeImage").click()
        await page.locator(".chip", has_text="98").click()
        await page.wait_for_function("() => document.querySelector('.page-img') && document.querySelector('.page-img').complete && document.querySelector('.page-img').naturalWidth > 0")
        check("image: back to 98", (await page.locator(".sheet-label b").first.text_content()) == "98쪽")

        # pen mode draw
        await page.locator("#toolPen").click()
        check("pen: body.pen-on", await page.evaluate("() => document.body.classList.contains('pen-on')"))
        check("pen: toolPen active", "is-active" in (await page.locator("#toolPen").get_attribute("class")))
        await draw_stroke(page, ".sheet[data-page='98'] canvas.ink", [(0.2, 0.3), (0.3, 0.34), (0.4, 0.32), (0.5, 0.36)])
        await page.wait_for_timeout(150)
        stored = await page.evaluate("() => localStorage.getItem('ilpum_5_1_ink_p098')")
        d = json.loads(stored) if stored else None
        check("pen: localStorage key ilpum_5_1_ink_p098 saved", d is not None and len(d["strokes"]) == 1, stored[:80] if stored else None)
        check("pen: stroke has points", d and len(d["strokes"][0]["pts"]) >= 6, d and len(d["strokes"][0]["pts"]))
        px = await ink_pixels(page, ".sheet[data-page='98'] canvas.ink")
        check("pen: canvas has pixels", px > 50, px)
        check("pen: chip has-ink mark", "has-ink" in (await page.locator(".chip", has_text="98").get_attribute("class")))
        await page.screenshot(path=os.path.join(SHOTS, "desktop_02_pen.png"))

        # blue + thick + highlighter + green + red
        await page.locator(".swatch[data-color='#1d5bd8']").click()
        await page.locator(".wbtn[data-width='3']").click()
        await draw_stroke(page, ".sheet[data-page='98'] canvas.ink", [(0.2, 0.42), (0.45, 0.44), (0.6, 0.42)])
        await page.locator("#toolHl").click()
        await page.locator(".swatch[data-color='#168a4a']").click()
        await draw_stroke(page, ".sheet[data-page='98'] canvas.ink", [(0.15, 0.5), (0.7, 0.5)])
        await page.locator("#toolPen").click()
        await page.locator(".swatch[data-color='#de3b30']").click()
        await draw_stroke(page, ".sheet[data-page='98'] canvas.ink", [(0.2, 0.6), (0.4, 0.63)])
        await page.wait_for_timeout(150)
        d = json.loads(await page.evaluate("() => localStorage.getItem('ilpum_5_1_ink_p098')"))
        check("pen: 4 strokes saved", len(d["strokes"]) == 4, len(d["strokes"]))
        cols = [s["c"] for s in d["strokes"]]
        check("pen: colors black/blue/green/red", cols == ["#1b2430", "#1d5bd8", "#168a4a", "#de3b30"], cols)
        check("pen: highlighter flag", d["strokes"][2]["tool"] == "hl" and d["strokes"][2]["w"] >= 20, d["strokes"][2]["w"])
        check("pen: thick stroke wider", d["strokes"][1]["w"] > d["strokes"][0]["w"])

        # reload persistence
        await page.reload()
        await page.wait_for_function("() => document.querySelector('.page-img') && document.querySelector('.page-img').complete && document.querySelector('.page-img').naturalWidth > 0")
        check("reload: restores last page 98", (await page.locator(".sheet-label b").first.text_content()) == "98쪽")
        px2 = await ink_pixels(page, ".sheet[data-page='98'] canvas.ink")
        check("reload: ink pixels restored", px2 > 200, px2)
        await page.wait_for_timeout(100)

        # undo (history resets on reload, so undo no-op -> draw then undo)
        await page.locator("#toolPen").click()
        await draw_stroke(page, ".sheet[data-page='98'] canvas.ink", [(0.6, 0.2), (0.7, 0.25)])
        await page.wait_for_timeout(100)
        d = json.loads(await page.evaluate("() => localStorage.getItem('ilpum_5_1_ink_p098')"))
        check("undo prep: 5 strokes", len(d["strokes"]) == 5, len(d["strokes"]))
        await page.locator("#btnUndo").click()
        await page.wait_for_timeout(100)
        d = json.loads(await page.evaluate("() => localStorage.getItem('ilpum_5_1_ink_p098')"))
        check("undo: back to 4 strokes", len(d["strokes"]) == 4, len(d["strokes"]))

        # eraser
        await page.locator("#toolEr").click()
        await draw_stroke(page, ".sheet[data-page='98'] canvas.ink", [(0.1, 0.5), (0.7, 0.5)])
        await page.wait_for_timeout(100)
        d = json.loads(await page.evaluate("() => localStorage.getItem('ilpum_5_1_ink_p098')"))
        check("eraser: highlighter stroke removed", len(d["strokes"]) == 3 and all(s["c"] != "#168a4a" for s in d["strokes"]), [s["c"] for s in d["strokes"]])
        await page.locator("#btnUndo").click()
        await page.wait_for_timeout(100)
        d = json.loads(await page.evaluate("() => localStorage.getItem('ilpum_5_1_ink_p098')"))
        check("undo after erase: restored to 4", len(d["strokes"]) == 4, len(d["strokes"]))

        # hide/show ink
        await page.locator("#btnHideInk").click()
        check("hide ink: body.ink-hidden", await page.evaluate("() => document.body.classList.contains('ink-hidden')"))
        px_hidden = await page.evaluate("() => getComputedStyle(document.querySelector('.sheet[data-page=\"98\"] canvas.ink')).opacity")
        check("hide ink: canvas opacity 0", px_hidden == "0", px_hidden)
        await page.screenshot(path=os.path.join(SHOTS, "desktop_03_ink_hidden.png"))
        await page.locator("#btnHideInk").click()
        check("show ink: restored", not await page.evaluate("() => document.body.classList.contains('ink-hidden')"))

        # clear (double press)
        await page.locator("#btnClear").click()
        txt = await page.locator("#btnClear").text_content()
        check("clear: first press asks", "한 번 더" in txt, txt)
        await page.locator("#btnClear").click()
        await page.wait_for_timeout(100)
        stored = await page.evaluate("() => localStorage.getItem('ilpum_5_1_ink_p098')")
        check("clear: stroke storage cleared", stored is None, stored)
        check("clear: canvas empty", (await ink_pixels(page, ".sheet[data-page='98'] canvas.ink")) == 0)
        await page.locator("#btnUndo").click()
        await page.wait_for_timeout(100)
        stored = await page.evaluate("() => localStorage.getItem('ilpum_5_1_ink_p098')")
        check("undo after clear: restored 4", stored is not None and len(json.loads(stored)["strokes"]) == 4)

        # download composite
        async with page.expect_download() as dl_info:
            await page.locator("#btnSave").click()
        dl = await dl_info.value
        fname = dl.suggested_filename
        dlpath = os.path.join(SHOTS, fname)
        await dl.save_as(dlpath)
        check("download: filename", fname == "ilpum-5-1_p098_ink.png", fname)
        check("download: file size > 20KB", os.path.getsize(dlpath) > 20000, os.path.getsize(dlpath))
        await page.screenshot(path=os.path.join(SHOTS, "desktop_06_pen_toolbar.png"))

        # pen mode off -> swipe not tested on desktop; view button
        await page.locator("#toolView").click()
        check("view mode: pen-on removed", not await page.evaluate("() => document.body.classList.contains('pen-on')"))

        # spread
        await page.locator("#btnSpread").click()
        await page.wait_for_timeout(200)
        check("spread: 2 sheets", await page.locator(".sheet").count() == 2, await page.locator(".sheet").count())
        labels = await page.locator(".sheet-label b").all_text_contents()
        check("spread: shows 98 and 99", labels == ["98쪽", "99쪽"], labels)
        await page.locator("#nextBtn").click()
        labels = await page.locator(".sheet-label b").all_text_contents()
        check("spread: next -> 100,101", labels == ["100쪽", "101쪽"], labels)
        await page.wait_for_timeout(250)
        await page.screenshot(path=os.path.join(SHOTS, "desktop_07_spread.png"))

        # active page ink in spread: draw right page
        await page.locator("#toolPen").click()
        await page.wait_for_timeout(100)
        await draw_stroke(page, ".sheet[data-page='101'] canvas.ink", [(0.3, 0.3), (0.5, 0.35)])
        await page.wait_for_timeout(120)
        d101 = await page.evaluate("() => localStorage.getItem('ilpum_5_1_ink_p101')")
        check("spread: ink saved to touched right page 101", d101 is not None and len(json.loads(d101)["strokes"]) == 1)
        check("spread: pen target label 101", "101쪽" in (await page.locator("#penTarget").text_content()), await page.locator("#penTarget").text_content())
        await page.locator("#toolView").click()

        # drawer
        await page.locator("#btnGrid").click()
        await page.wait_for_selector("#drawer:not([hidden])")
        check("drawer: 18 thumbs", await page.locator("#grid .thumb").count() == 18)
        await page.wait_for_timeout(500)
        await page.screenshot(path=os.path.join(SHOTS, "desktop_08_drawer.png"))
        await page.locator("#grid .thumb", has_text="106쪽").click()
        await page.wait_for_timeout(150)
        check("drawer: click 106 navigates", "106쪽" in (await page.locator(".sheet-label b").first.text_content()) and await page.locator("#drawer").is_hidden())
        await page.wait_for_function("() => document.querySelector('.sheet[data-page=\"106\"] .page-img') && document.querySelector('.sheet[data-page=\"106\"] .page-img').complete")

        check("desktop: no console/page errors", len(errors) == 0, (errors[:5], bad[:5]))
        await ctx.close()

        # ───────── mobile 390 ─────────
        mctx = await browser.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True, has_touch=True,
                                         user_agent="Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1")
        mpage = await mctx.new_page()
        merrors = []
        mpage.on("console", lambda m: merrors.append("console:" + m.text) if m.type == "error" else None)
        mpage.on("pageerror", lambda e: merrors.append("pageerror:" + str(e)))
        await mpage.goto(URL)
        await mpage.wait_for_selector(".chip")
        await mpage.wait_for_function("() => document.querySelector('.page-img') && document.querySelector('.page-img').complete && document.querySelector('.page-img').naturalWidth > 0")
        sw = await mpage.evaluate("() => [document.documentElement.scrollWidth, window.innerWidth]")
        check("mobile: no horizontal overflow", sw[0] <= sw[1] + 1, sw)
        check("mobile: starts 98", (await mpage.locator(".sheet-label b").first.text_content()) == "98쪽")
        check("mobile: spread button hidden", await mpage.locator("#btnSpread").is_hidden())
        box = await mpage.locator(".toolbar").bounding_box()
        check("mobile: toolbar inside viewport", box["x"] >= 0 and box["x"] + box["width"] <= 391 and box["y"] + box["height"] <= 845, box)
        await mpage.screenshot(path=os.path.join(SHOTS, "mobile_01_image.png"))

        # chip next
        await mpage.locator("#nextBtn").click()
        check("mobile: next -> 99", (await mpage.locator(".sheet-label b").first.text_content()) == "99쪽")

        # touch swipe left -> next (100)
        await mpage.evaluate("""() => {
            const b = document.querySelector('#book');
            const mk = (type, x, y) => { const t = new Touch({identifier: 1, target: b, clientX: x, clientY: y});
              b.dispatchEvent(new TouchEvent(type, {bubbles:true, cancelable:true, touches: type==='touchend'?[]:[t], targetTouches: type==='touchend'?[]:[t], changedTouches:[t]})); };
            mk('touchstart', 320, 420); mk('touchmove', 200, 422); mk('touchend', 120, 424);
        }""")
        await mpage.wait_for_timeout(200)
        check("mobile: swipe left -> 100", (await mpage.locator(".sheet-label b").first.text_content()) == "100쪽")

        # pen + touch draw via touchscreen? use mouse for drawing
        await mpage.locator("#toolPen").click()
        check("mobile: pen on", await mpage.evaluate("() => document.body.classList.contains('pen-on')"))
        await draw_stroke(mpage, ".sheet[data-page='100'] canvas.ink", [(0.3, 0.3), (0.5, 0.4), (0.6, 0.35)])
        await mpage.wait_for_timeout(150)
        st = await mpage.evaluate("() => localStorage.getItem('ilpum_5_1_ink_p100')")
        check("mobile: ink saved p100", st is not None and len(json.loads(st)["strokes"]) == 1)
        sw2 = await mpage.evaluate("() => [document.documentElement.scrollWidth, window.innerWidth]")
        check("mobile pen: still no overflow", sw2[0] <= sw2[1] + 1, sw2)
        await mpage.screenshot(path=os.path.join(SHOTS, "mobile_02_pen.png"))

        # text mode mobile
        await mpage.locator("#modeText").click()
        await mpage.wait_for_selector(".text-sheet")
        check("mobile text: 8 problems on 100", await mpage.locator(".text-sheet .problem").count() == 8)
        await mpage.locator(".text-sheet .ans-toggle").first.click()
        sw3 = await mpage.evaluate("() => [document.documentElement.scrollWidth, window.innerWidth]")
        check("mobile text: no overflow", sw3[0] <= sw3[1] + 1, sw3)
        await mpage.screenshot(path=os.path.join(SHOTS, "mobile_03_text.png"))
        await mpage.locator(".chip", has_text="120").click()
        await mpage.wait_for_timeout(200)
        check("mobile text 120: square pattern svg", await mpage.locator(".text-sheet .boki-box .vis-svg").count() == 1)
        sw4 = await mpage.evaluate("() => [document.documentElement.scrollWidth, window.innerWidth]")
        check("mobile text 120: no overflow with svg", sw4[0] <= sw4[1] + 1, sw4)
        await mpage.screenshot(path=os.path.join(SHOTS, "mobile_03b_text_120.png"))

        # drawer mobile
        await mpage.locator("#btnGrid").click()
        await mpage.wait_for_selector("#drawer:not([hidden])")
        await mpage.wait_for_timeout(500)
        await mpage.screenshot(path=os.path.join(SHOTS, "mobile_04_drawer.png"))
        await mpage.locator("#drawer header [data-close]").click()
        check("mobile: drawer closes", await mpage.locator("#drawer").is_hidden())

        # 텍스트 보기에서는 도구 막대가 한 줄로 접혀 필기 도구를 숨긴다
        tbox = await mpage.locator("#toolbar").bounding_box()
        check("mobile text: toolbar collapses in text mode", tbox["height"] < 95, tbox["height"])
        # 이미지 보기로 돌아와 펜 모드
        await mpage.locator("#modeImage").click()
        await mpage.wait_for_selector(".page-img")
        await mpage.locator("#toolPen").click()
        check("mobile: pen works after returning to image", await mpage.evaluate("() => document.body.classList.contains('pen-on') && document.querySelectorAll('.page-img').length === 1"))

        check("mobile: no console/page errors", len(merrors) == 0, merrors[:5])
        await mctx.close()
        await browser.close()

    fails = [r for r in results if not r[1]]
    print("\n==== %d/%d passed ====" % (len(results) - len(fails), len(results)))
    if fails:
        print("FAILED:", [f[0] for f in fails])
        sys.exit(1)

asyncio.run(main())
