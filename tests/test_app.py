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
        await page.add_init_script("window.__printCalls = 0; window.print = function(){ window.__printCalls++; };")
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

        # ── 텍스트 보기: 🧠 유형·난이도·쌍둥이·응용 (analysis.json) ──
        aresp = await page.evaluate("async () => { const r = await fetch('./analysis.json', {cache:'no-store'}); const j = await r.json(); return { status: r.status, n: Object.keys(j).length, k: !!j['120-73'] }; }")
        check("analysis: analysis.json loaded (HTTP 200 · 133 entries · key 120-73)", aresp["status"] == 200 and aresp["n"] == 133 and aresp["k"], aresp)
        check("analysis: page 120 has 8 🧠 toggles", await page.locator(".text-sheet .analysis-toggle").count() == 8 and await page.locator(".text-sheet .problem[data-has-analysis='1']").count() == 8)
        p73 = page.locator('.text-sheet .problem[data-key="120-73"]')
        check("analysis: panel hidden by default", await p73.locator(".analysis-box").is_hidden())
        check("analysis: 🧠 유형·쌍둥이·응용 toggle sits beside 정답 · 풀이 보기 in .ans-row", (await p73.locator(".ans-row .analysis-toggle").text_content()).strip() == "🧠 유형·쌍둥이·응용" and await p73.locator(".ans-row .ans-toggle").count() == 1 and await p73.locator(".ans-row .analysis-toggle").count() == 1)
        await p73.locator(".analysis-toggle").click()
        check("analysis: toggle opens .analysis-box", await p73.locator(".analysis-box").is_visible() and await p73.locator(".analysis-toggle").get_attribute("aria-expanded") == "true")
        badges = [b.strip() for b in await p73.locator(".ab-badges .ab-badge").all_text_contents()]
        check("analysis: badge row = 초5-1 · 2단원 약수와 배수 / 유형 / 중상 ★★★☆☆", len(badges) == 3 and badges[0] == "초5-1 · 2단원 약수와 배수" and badges[1] == "직사각형 만들기와 약수 쌍의 개수" and badges[2].startswith("중상") and "★★★☆☆" in badges[2] and await p73.locator(".ab-level").get_attribute("data-level") == "3", badges)
        tq = await p73.locator(".ab-twin .ab-q").text_content()
        aq = await p73.locator(".ab-applied .ab-q").text_content()
        check("analysis: 쌍둥이/응용 headings + twin.q/applied.q bodies", "쌍둥이 문제" in (await p73.locator(".ab-twin .ab-part-title").text_content()) and "응용 문제" in (await p73.locator(".ab-applied .ab-part-title").text_content()) and "정사각형 60개" in tq and "정사각형 72개" in aq, (tq[:24], aq[:24]))
        tbtn = p73.locator(".ab-twin .ab-ans-toggle")
        abtn = p73.locator(".ab-applied .ab-ans-toggle")
        check("analysis: 쌍둥이/응용 정답 toggles labeled and collapsed", (await tbtn.text_content()).strip() == "쌍둥이 정답 · 풀이" and (await abtn.text_content()).strip() == "응용 정답 · 풀이" and await p73.locator(".ab-twin .ab-ans").is_hidden() and await p73.locator(".ab-applied .ab-ans").is_hidden())
        await tbtn.click()
        ta = await p73.locator(".ab-twin .ab-ans").text_content()
        check("analysis: 쌍둥이 정답·풀이 opens (answer + solution)", await p73.locator(".ab-twin .ab-ans").is_visible() and "6가지" in ta and "60의 약수" in ta and "쌍둥이 정답 숨기기" in (await tbtn.text_content()) and await p73.locator(".ab-applied .ab-ans").is_hidden(), ta[:70])
        await abtn.click()
        aa = await p73.locator(".ab-applied .ab-ans").text_content()
        check("analysis: 응용 정답·풀이 opens (answer + solution)", await p73.locator(".ab-applied .ab-ans").is_visible() and "6가지" in aa and "72의 약수" in aa and "응용 정답 숨기기" in (await abtn.text_content()), aa[:70])
        await p73.evaluate("el => window.scrollTo(0, el.getBoundingClientRect().top + window.scrollY - 130)")
        await page.wait_for_timeout(120)
        await page.screenshot(path=os.path.join(SHOTS, "desktop_09b_analysis_120_73.png"))
        await tbtn.click(); await abtn.click(); await p73.locator(".analysis-toggle").click()
        check("analysis: toggles close again", await p73.locator(".analysis-box").is_hidden() and await p73.locator(".ab-twin .ab-ans").is_hidden() and (await tbtn.text_content()).strip() == "쌍둥이 정답 · 풀이")
        # rich() 렌더링: 98-2 이중부등호 □ · 99-5 ㉠~㉣
        await page.locator(".chip[data-page='98']").click(); await page.wait_for_timeout(120)
        p2 = page.locator('.text-sheet .problem[data-key="98-2"]')
        await p2.locator(".analysis-toggle").click()
        check("analysis 98-2: □ rendered as .sym.sq in twin", await p2.locator(".ab-twin .ab-q .sym.sq").count() >= 5, await p2.locator(".ab-twin .ab-q .sym.sq").count())
        await page.locator(".chip[data-page='99']").click(); await page.wait_for_timeout(120)
        p5 = page.locator('.text-sheet .problem[data-key="99-5"]')
        await p5.locator(".analysis-toggle").click()
        check("analysis 99-5: ㉠~㉣ rendered as .ci badges in twin/applied", await p5.locator(".ab-q .ci").count() >= 8, await p5.locator(".ab-q .ci").count())
        # 133문제 전부 ${page}-${no} 키로 🧠 토글이 붙는지
        total_trig = 0; total_prob = 0; keys_ok = True; miss_pages = []
        for pgno in [98,99,100,101,102,103,104,105,106,107,108,109,110,116,117,118,119,120]:
            await page.locator(f".chip[data-page='{pgno}']").click(); await page.wait_for_timeout(40)
            r = await page.evaluate("""() => { const s = document.querySelector('.text-sheet'); const ps = [...s.querySelectorAll('.problem')]; return { page: s.dataset.page, probs: ps.length, trig: ps.filter(p => p.querySelector('.analysis-toggle') && p.dataset.key === s.dataset.page + '-' + p.dataset.no).length, box: ps.filter(p => p.querySelector('.analysis-box')).length }; }""")
            total_prob += r["probs"]; total_trig += r["trig"]
            if r["trig"] != r["probs"] or r["box"] != r["probs"]: miss_pages.append(r)
        check("analysis: all 133 problems mapped to 133 🧠 toggles with ${page}-${no} keys", total_prob == 133 and total_trig == 133 and not miss_pages, (total_prob, total_trig, miss_pages[:3]))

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

        # ── 하단 필기 도구 접기 / 펼치기 ──
        check("dock: toggle visible", await page.locator("#btnDockToggle").is_visible())
        check("dock: pill hidden while expanded", await page.locator("#dockPill").is_hidden())
        await page.locator("#btnDockToggle").click()
        await page.wait_for_timeout(120)
        check("dock: collapse hides toolbar", await page.locator("#toolbar").is_hidden())
        check("dock: collapse shows pill with 보기 mode", await page.locator("#dockPill").is_visible() and "보기" in (await page.locator("#dockPill").text_content()), (await page.locator("#dockPill").text_content()).strip())
        check("dock: collapsed saved to localStorage", await page.evaluate("localStorage.getItem('ilpum_5_1_dock_collapsed')") == "1")
        check("dock: body leaves room for pill", await page.evaluate("parseFloat(getComputedStyle(document.body).paddingBottom)") >= 60)
        await page.screenshot(path=os.path.join(SHOTS, "desktop_10_dock_collapsed.png"))
        await page.locator("#dockPill").click()
        await page.wait_for_timeout(120)
        check("dock: pill tap expands toolbar", await page.locator("#toolbar").is_visible() and await page.locator("#dockPill").is_hidden())
        check("dock: expanded saved", await page.evaluate("localStorage.getItem('ilpum_5_1_dock_collapsed')") == "0")
        await page.locator("#toolPen").click()
        await page.locator("#btnDockToggle").click()
        await page.wait_for_timeout(100)
        check("dock: pill shows pen mode", "펜" in (await page.locator("#dockPill").text_content()), (await page.locator("#dockPill").text_content()).strip())
        check("dock: pen mode stays on while collapsed", await page.evaluate("document.body.classList.contains('pen-on')"))
        await page.locator("#dockPill").click()
        await page.locator("#toolView").click()
        await page.wait_for_timeout(100)

        # ── 인쇄 / PDF 문제지 ──
        if await page.evaluate("() => document.querySelector('#book').classList.contains('spread')"):
            await page.locator("#btnSpread").click()
        await page.locator(".chip", has_text="120").click()
        await page.wait_for_timeout(150)
        check("print: button visible", await page.locator("#btnPrint").is_visible())
        check("print: menu hidden initially", await page.locator("#printMenu").is_hidden())
        check("print: printRoot hidden on screen", await page.locator("#printRoot").is_hidden())
        await page.locator("#btnPrint").click()
        check("print: menu opens", await page.locator("#printMenu").is_visible())
        desc = await page.locator("#pmCurrentDesc").text_content()
        check("print: current desc page 120 problems 73~80", "120쪽" in desc and "73~80" in desc, desc)
        all_label = await page.locator("#pmAll strong").text_content()
        check("print: all option 18쪽 133문제", "18쪽" in all_label and "133문제" in all_label, all_label)
        await page.screenshot(path=os.path.join(SHOTS, "desktop_11_print_menu.png"))
        await page.keyboard.press("Escape")
        check("print: Esc closes menu", await page.locator("#printMenu").is_hidden())

        # 1) 현재 쪽
        await page.locator("#btnPrint").click()
        await page.locator("#pmCurrent").click()
        await page.wait_for_timeout(150)
        check("print current: window.print called once", await page.evaluate("window.__printCalls") == 1, await page.evaluate("window.__printCalls"))
        check("print current: menu closed", await page.locator("#printMenu").is_hidden())
        cur = await page.evaluate("""() => {
            const r = document.querySelector('#printRoot');
            return { sheets: r.querySelectorAll('.pp-sheet').length,
                     pages: [...r.querySelectorAll('.pp-sheet')].map(s => s.dataset.page),
                     probs: [...r.querySelectorAll('.pp-problem')].map(e => e.dataset.no),
                     answers: r.querySelectorAll('.answer, .ans-toggle, .ans-row, .explain, .ans-main').length,
                     ansWord: r.textContent.includes('정답'),
                     unit: r.querySelector('.pp-unit .u-title') && r.querySelector('.pp-unit .u-title').textContent,
                     label: r.querySelector('.pp-meta .pp-page') && r.querySelector('.pp-meta .pp-page').textContent,
                     range: r.querySelector('.pp-meta .pp-range') && r.querySelector('.pp-meta .pp-range').textContent,
                     cols: r.querySelectorAll('.pp-sheet .pp-col').length };
        }""")
        check("print current: 1 sheet page 120", cur["sheets"] == 1 and cur["pages"] == ["120"], cur["pages"])
        check("print current: problems 73~80", cur["probs"] == [str(n) for n in range(73, 81)], cur["probs"])
        check("print current: unit/section/page header", cur["unit"] == "2. 약수와 배수" and cur["label"] == "120쪽" and cur["range"] == "문제 73~80", (cur["unit"], cur["label"], cur["range"]))
        check("print current: 2 columns", cur["cols"] == 2, cur["cols"])
        check("print current: no answers / no 정답 text", cur["answers"] == 0 and not cur["ansWord"])
        pcur_a = await page.evaluate("""() => { const r = document.querySelector('#printRoot'); return { boxes: r.querySelectorAll('.analysis-box, .analysis-toggle, .ab-ans-toggle, .ab-part, .ab-badges').length, words: ['쌍둥이 문제', '응용 문제', '유형·쌍둥이'].filter(w => r.textContent.includes(w)) }; }""")
        check("print current: no analysis box / 🧠 toggle in printRoot", pcur_a["boxes"] == 0 and not pcur_a["words"], pcur_a)

        # 2) 전체 문제지 (18쪽 · 133문제)
        await page.locator("#btnPrint").click()
        await page.locator("#pmAll").click()
        await page.wait_for_timeout(200)
        check("print all: window.print called again", await page.evaluate("window.__printCalls") == 2, await page.evaluate("window.__printCalls"))
        allinfo = await page.evaluate("""async () => {
            const r = document.querySelector('#printRoot');
            const data = await (await fetch('pages.json')).json();
            const sheets = [...r.querySelectorAll('.pp-sheet')];
            const probs = [...r.querySelectorAll('.pp-problem')];
            const leaks = [];
            const order = [];
            for (const sh of sheets) {
                const pg = data.pages.find(p => String(p.page) === sh.dataset.page);
                const map = {};
                sh.querySelectorAll('.pp-problem').forEach(e => map[String(e.dataset.no)] = e);
                order.push(pg ? pg.problems.map(p => String(p.no)).join(',') : '?');
                const got = [...sh.querySelectorAll('.pp-problem')].map(e => String(e.dataset.no)).join(',');
                if (pg && got !== pg.problems.map(p => String(p.no)).join(',')) leaks.push('order ' + pg.page + ': ' + got);
                for (const pr of (pg ? pg.problems : [])) {
                    const el = map[String(pr.no)];
                    let t = '';
                    if (el) { const c = el.cloneNode(true); c.querySelectorAll('.p-no').forEach(n => n.remove()); t = c.textContent; }
                    const own = [pr.stem, pr.expr, (pr.lines || []).join(' '), (pr.choices || []).join(' '), (pr.items || []).map(i => i.text || '').join(' '), (pr.cards || []).join(' '), (pr.boxLines || []).join(' '), JSON.stringify(pr.visual || {})].join(' ');
                    if (pr.answer && String(pr.answer).trim().length >= 2 && !own.includes(String(pr.answer).trim()) && t.includes(String(pr.answer).trim())) leaks.push('ans ' + pg.page + '-' + pr.no + ':' + pr.answer);
                    if (pr.explain && pr.explain.length >= 8 && t.includes(pr.explain.slice(0, 14))) leaks.push('explain ' + pg.page + '-' + pr.no);
                }
            }
            // 인쇄 매체에서 화면 요소 숨김 + 장 나눔
            return { sheets: sheets.length, problems: probs.length, leaks: leaks.slice(0, 5),
                     answers: r.querySelectorAll('.answer, .ans-toggle, .ans-row, .explain, .ans-main').length,
                     ansWord: r.textContent.includes('정답'),
                     units: sheets.every(s => s.querySelector('.pp-unit .u-title') && s.querySelector('.pp-unit .u-title').textContent.length > 0),
                     labels: sheets.map(s => s.querySelector('.pp-meta .pp-page').textContent).join(','),
                     colN: sheets.every(s => s.querySelectorAll('.pp-col').length === 2),
                     workAll: probs.every(e => e.querySelector('.pp-work')),
                     svgCount: r.querySelectorAll('svg.vis-svg').length,
                     svgNoAns: ![...r.querySelectorAll('svg.vis-svg text')].some(t => ['3가지', '146', '114'].includes(t.textContent)) };
        }""")
        check("print all: 18 sheets", allinfo["sheets"] == 18, allinfo["sheets"])
        check("print all: 133 problems", allinfo["problems"] == 133, allinfo["problems"])
        check("print all: sheet order matches pages", allinfo["labels"] == ",".join(str(n) + "쪽" for n in [98,99,100,101,102,103,104,105,106,107,108,109,110,116,117,118,119,120]), allinfo["labels"])
        check("print all: every sheet has unit header", allinfo["units"])
        check("print all: 2 columns each", allinfo["colN"])
        check("print all: every problem has work space", allinfo["workAll"])
        check("print all: no answers / no 정답 text", allinfo["answers"] == 0 and not allinfo["ansWord"])
        check("print all: no answer/explain leak per problem", len(allinfo["leaks"]) == 0, allinfo["leaks"])
        pall_a = await page.evaluate("""() => { const r = document.querySelector('#printRoot'); return { boxes: r.querySelectorAll('.analysis-box, .analysis-toggle, .ab-ans-toggle, .ab-part, .ab-badges').length, words: ['쌍둥이 문제', '응용 문제', '유형·쌍둥이'].filter(w => r.textContent.includes(w)) }; }""")
        check("print all: no analysis box / 🧠 toggle in printRoot", pall_a["boxes"] == 0 and not pall_a["words"], pall_a)
        check("print all: inline SVG visuals included, no answers in svg", allinfo["svgCount"] >= 7 and allinfo["svgNoAns"], allinfo["svgCount"])
        # 내용이 한 장 밖으로 넘치지 않는지 (인쇄 폭 182mm로 재서 확인)
        over = await page.evaluate("""() => {
            document.body.classList.add('print-measure');
            const colOver = [...document.querySelectorAll('#printRoot .pp-col')].filter(c => c.scrollHeight > c.clientHeight + 2).length;
            const sheetOver = [...document.querySelectorAll('#printRoot .pp-sheet')].filter(s => s.scrollHeight > s.clientHeight + 2).length;
            const mm = v => Math.round(v * 25.4 / 96 * 10) / 10;
            const sheetH = document.querySelector('#printRoot .pp-sheet').getBoundingClientRect().height;
            document.body.classList.remove('print-measure');
            return { colOver, sheetOver, sheetH: mm(sheetH) };
        }""")
        check("print all: no column/sheet overflow", over["colOver"] == 0 and over["sheetOver"] == 0, over)
        check("print all: sheet height is A4 page area (272mm)", abs(over["sheetH"] - 272) < 1, over["sheetH"])

        # 인쇄 매체(@media print): 화면 UI 숨김, 문제지만 표시
        await page.emulate_media(media="print")
        pr = await page.evaluate("""() => {
            const shown = sel => { const el = document.querySelector(sel); return !!el && getComputedStyle(el).display !== 'none' && el.getBoundingClientRect().height > 0; };
            const sheet = document.querySelector('#printRoot .pp-sheet');
            return { root: shown('#printRoot'), topbar: shown('.topbar'), toolbar: shown('#toolbar'), stage: shown('#stage'), menu: shown('#printMenu'),
                     breakAfter: getComputedStyle(sheet).breakAfter, cols: getComputedStyle(sheet.querySelector('.pp-cols')).display,
                     divider: getComputedStyle(sheet.querySelector('.pp-body'), '::before').content,
                     colorAdj: getComputedStyle(sheet).printColorAdjust || getComputedStyle(sheet).webkitPrintColorAdjust };
        }""")
        check("print media: printRoot shown", pr["root"])
        check("print media: toolbar/topbar/stage/menu hidden", not pr["topbar"] and not pr["toolbar"] and not pr["stage"] and not pr["menu"], pr)
        check("print media: sheet break-after page", pr["breakAfter"] == "page", pr["breakAfter"])
        check("print media: 2-column flex with center divider", pr["cols"] == "flex" and pr["divider"] not in ("none", "normal", ""), (pr["cols"], pr["divider"]))
        check("print media: print-color-adjust exact", pr["colorAdj"] == "exact", pr["colorAdj"])
        await page.screenshot(path=os.path.join(SHOTS, "desktop_12_print_all.png"))
        await page.emulate_media(media="screen")
        await page.wait_for_timeout(50)

        # 3) 정답·풀이표 (채점용)
        await page.locator("#btnPrint").click()
        await page.locator("#pmAnswers").click()
        await page.wait_for_timeout(150)
        check("print answers: window.print called third time", await page.evaluate("window.__printCalls") == 3, await page.evaluate("window.__printCalls"))
        ans = await page.evaluate("""() => {
            const r = document.querySelector('#printRoot');
            return { cls: r.className, items: r.querySelectorAll('.ans-item').length, problems: r.querySelectorAll('.pp-problem').length,
                     hasAns: r.textContent.includes('3가지') && r.textContent.includes('146cm'), head: r.querySelector('.ans-doc-head strong').textContent };
        }""")
        check("print answers: separate answer sheet with 133 items", "is-answers" in ans["cls"] and ans["items"] == 133 and ans["problems"] == 0, (ans["cls"], ans["items"], ans["problems"]))
        check("print answers: contains answers (3가지, 146cm)", ans["hasAns"])
        pans_a = await page.evaluate("""() => { const r = document.querySelector('#printRoot'); return { boxes: r.querySelectorAll('.analysis-box, .analysis-toggle, .ab-ans-toggle, .ab-part, .ab-badges').length, words: ['쌍둥이 문제', '응용 문제', '유형·쌍둥이'].filter(w => r.textContent.includes(w)) }; }""")
        check("print answers: no analysis box / 🧠 toggle in printRoot", pans_a["boxes"] == 0 and not pans_a["words"], pans_a)

        # 4) 브라우저에서 바로 인쇄(Ctrl+P)해도 지금 보는 쪽 문제지로 준비
        await page.evaluate("window.dispatchEvent(new Event('afterprint'))")
        await page.locator(".chip", has_text="99").click()
        await page.wait_for_timeout(120)
        await page.evaluate("window.dispatchEvent(new Event('beforeprint'))")
        fb = await page.evaluate("""() => { const r = document.querySelector('#printRoot'); const s = [...r.querySelectorAll('.pp-sheet')]; return { cls: r.className, pages: s.map(x => x.dataset.page), probs: [...r.querySelectorAll('.pp-problem')].map(e => e.dataset.no), answers: r.querySelectorAll('.answer, .ans-toggle, .ans-row').length }; }""")
        check("print fallback: beforeprint builds current page 99 worksheet", "is-worksheet" in fb["cls"] and fb["pages"] == ["99"] and fb["probs"] == [str(n) for n in range(5, 12)] and fb["answers"] == 0, fb)
        fba = await page.evaluate("() => document.querySelector('#printRoot').querySelectorAll('.analysis-box, .analysis-toggle, .ab-ans-toggle').length")
        check("print fallback: beforeprint worksheet has no analysis DOM", fba == 0, fba)
        await page.evaluate("window.dispatchEvent(new Event('afterprint'))")

        # ── 지정 쪽수 프린트: 시작~끝 범위 · 칩 복수 선택 · 실시간 요약 · 선택 쪽만 출력 ──
        await page.locator(".chip", has_text="120").click()
        await page.wait_for_timeout(150)
        await page.locator("#btnPrint").click()
        await page.wait_for_timeout(150)
        check("pick: section visible in print modal", await page.locator("#pmPick").is_visible())
        expect_chips = [str(n) for n in list(range(98, 111)) + list(range(116, 121))]
        pick_chips = [t.strip() for t in await page.locator("#pmChips .pm-chip").all_text_contents()]
        check("pick: 18 chips for existing pages only (no 111~115)", pick_chips == expect_chips, pick_chips)
        s_opts = await page.locator("#pmStart option").all_text_contents()
        e_opts = await page.locator("#pmEnd option").all_text_contents()
        check("pick: start/end selects list the same 18 pages", s_opts == [n + "쪽" for n in expect_chips] and e_opts == s_opts, (len(s_opts), s_opts[:2], e_opts[:2]))
        check("pick: default = current page 120 only (1쪽 · 8문제 선택됨)",
              (await page.locator("#pmSelCount").text_content()).strip() == "1쪽 · 8문제 선택됨"
              and await page.locator("#pmStart").input_value() == "120" and await page.locator("#pmEnd").input_value() == "120"
              and [t.strip() for t in await page.locator("#pmChips .pm-chip.is-on").all_text_contents()] == ["120"],
              (await page.locator("#pmSelCount").text_content()).strip())
        # 시작/끝 드롭다운 → 해당 범위 칩 자동 선택 + 실시간 요약
        await page.select_option("#pmStart", "98")
        check("pick: start 98 with end 120 -> all 18 chips on", await page.locator("#pmChips .pm-chip.is-on").count() == 18, await page.locator("#pmChips .pm-chip.is-on").count())
        await page.select_option("#pmEnd", "100")
        on_pages = [t.strip() for t in await page.locator("#pmChips .pm-chip.is-on").all_text_contents()]
        check("pick: end 100 -> chips 98,99,100 auto-selected", on_pages == ["98", "99", "100"], on_pages)
        check("pick: live summary 3쪽 · 19문제 선택됨", (await page.locator("#pmSelCount").text_content()).strip() == "3쪽 · 19문제 선택됨", await page.locator("#pmSelCount").text_content())
        check("pick: aria-pressed follows selection", await page.locator('#pmChips .pm-chip[data-page="98"]').get_attribute("aria-pressed") == "true"
              and await page.locator('#pmChips .pm-chip[data-page="101"]').get_attribute("aria-pressed") == "false")
        # 시작이 끝보다 뒤면 반대쪽이 따라온다
        await page.select_option("#pmStart", "105")
        check("pick: start past end -> end follows to 105 (1쪽 · 8문제 선택됨)",
              await page.locator("#pmEnd").input_value() == "105"
              and (await page.locator("#pmSelCount").text_content()).strip() == "1쪽 · 8문제 선택됨",
              (await page.locator("#pmEnd").input_value(), (await page.locator("#pmSelCount").text_content()).strip()))
        await page.select_option("#pmEnd", "110")
        check("pick: range 105~110 -> 6쪽 · 42문제 선택됨", (await page.locator("#pmSelCount").text_content()).strip() == "6쪽 · 42문제 선택됨", await page.locator("#pmSelCount").text_content())
        # 칩 직접 탭: 98 더하고, 120 더하고, 107 빼기 → 띄엄띄엄 복수 선택
        await page.locator('#pmChips .pm-chip[data-page="98"]').click()
        await page.locator('#pmChips .pm-chip[data-page="120"]').click()
        await page.locator('#pmChips .pm-chip[data-page="107"]').click()
        on_pages = [t.strip() for t in await page.locator("#pmChips .pm-chip.is-on").all_text_contents()]
        check("pick: chip add/remove -> 98,105,106,108,109,110,120", on_pages == ["98", "105", "106", "108", "109", "110", "120"], on_pages)
        check("pick: summary 7쪽 · 46문제 선택됨 + page list 98, 105~106, 108~110, 120쪽",
              (await page.locator("#pmSelCount").text_content()).strip() == "7쪽 · 46문제 선택됨"
              and (await page.locator("#pmSelPages").text_content()).strip() == "98, 105~106, 108~110, 120쪽",
              ((await page.locator("#pmSelCount").text_content()).strip(), (await page.locator("#pmSelPages").text_content()).strip()))
        check("pick: selects follow min/max of chips (98, 120)",
              await page.locator("#pmStart").input_value() == "98" and await page.locator("#pmEnd").input_value() == "120")
        lay = await page.evaluate("""() => {
            const panel = document.querySelector('.pm-panel');
            const pr = panel.getBoundingClientRect();
            const clip = s => { const e = document.querySelector(s); return e ? e.scrollWidth > e.clientWidth + 1 : true; };
            const card = document.querySelector('#pmPick').getBoundingClientRect();
            const chips = [...document.querySelectorAll('#pmChips .pm-chip')].map(c => c.getBoundingClientRect());
            const vis = s => { const b = document.querySelector(s).getBoundingClientRect(); return b.left >= 0 && b.top >= 0 && b.right <= innerWidth + 1 && b.bottom <= innerHeight + 1; };
            return { panelIn: pr.left >= 0 && pr.top >= 0 && pr.right <= innerWidth + 1 && pr.bottom <= innerHeight + 1,
                     pOverX: panel.scrollWidth - panel.clientWidth, docOverX: document.documentElement.scrollWidth - innerWidth,
                     clipped: ['#pmSelPrint', '#pmSelAnswers', '#pmSelCount', '#pmStart', '#pmEnd'].filter(clip),
                     chipsIn: chips.length === 18 && chips.every(c => c.left >= card.left - 1 && c.right <= card.right + 1 && c.height >= 36 && c.width >= 36),
                     btnsVis: vis('#pmSelPrint') && vis('#pmSelAnswers'),
                     sideBySide: Math.abs(document.querySelector('#pmSelPrint').getBoundingClientRect().top - document.querySelector('#pmSelAnswers').getBoundingClientRect().top) < 3 };
        }""")
        check("pick desktop layout: modal in viewport, no clip/h-overflow, 18 chips >=36px, buttons visible side by side",
              lay["panelIn"] and lay["pOverX"] <= 1 and lay["docOverX"] <= 1 and not lay["clipped"] and lay["chipsIn"] and lay["btnsVis"] and lay["sideBySide"], lay)
        await page.screenshot(path=os.path.join(SHOTS, "desktop_13_print_pick.png"))

        # 지정 쪽 문제지 출력 (띄엄띄엄 7쪽 · 답 제외)
        c_before = await page.evaluate("window.__printCalls")
        await page.locator("#pmSelPrint").click()
        await page.wait_for_timeout(250)
        check("pick print: window.print called once, menu closed", await page.evaluate("window.__printCalls") == c_before + 1 and await page.locator("#printMenu").is_hidden(),
              await page.evaluate("window.__printCalls"))
        selinfo = await page.evaluate("""async () => {
            const r = document.querySelector('#printRoot');
            const data = await (await fetch('pages.json')).json();
            const sheets = [...r.querySelectorAll('.pp-sheet')];
            const probs = [...r.querySelectorAll('.pp-problem')];
            const leaks = [];
            for (const sh of sheets) {
                const pg = data.pages.find(p => String(p.page) === sh.dataset.page);
                const got = [...sh.querySelectorAll('.pp-problem')].map(e => String(e.dataset.no)).join(',');
                if (pg && got !== pg.problems.map(p => String(p.no)).join(',')) leaks.push('order ' + pg.page);
                sh.querySelectorAll('.pp-problem').forEach(e => {
                    const pr = pg.problems.find(p => String(p.no) === e.dataset.no);
                    const c = e.cloneNode(true); c.querySelectorAll('.p-no').forEach(n => n.remove()); const t = c.textContent;
                    if (pr && pr.explain && pr.explain.length >= 8 && t.includes(pr.explain.slice(0, 14))) leaks.push('explain ' + pg.page + '-' + pr.no);
                });
            }
            return { cls: r.className, sheets: sheets.length, pages: sheets.map(s => s.dataset.page), problems: probs.length,
                     labels: sheets.map(s => s.querySelector('.pp-meta .pp-page').textContent).join(','),
                     docHeads: r.querySelectorAll('.pp-doc-head').length, docHead: (r.querySelector('.pp-doc-head') || { textContent: '' }).textContent,
                     answers: r.querySelectorAll('.answer, .ans-toggle, .ans-row, .explain, .ans-main').length,
                     ansWord: r.textContent.includes('정답'),
                     cols: sheets.every(s => s.querySelectorAll('.pp-col').length === 2),
                     work: probs.every(e => e.querySelector('.pp-work')), leaks: leaks.slice(0, 5) };
        }""")
        check("pick print: 7 sheets only for chosen pages", selinfo["pages"] == ["98", "105", "106", "108", "109", "110", "120"], selinfo["pages"])
        check("pick print: 46 problems, order within each page kept", selinfo["problems"] == 46 and not selinfo["leaks"], (selinfo["problems"], selinfo["leaks"]))
        check("pick print: doc head only on first sheet, for the selection (98, 105~106, 108~110, 120쪽 · 7쪽 · 46문제)",
              selinfo["docHeads"] == 1 and "98, 105~106, 108~110, 120쪽 · 7쪽 · 46문제" in selinfo["docHead"] and "답·풀이 없음" in selinfo["docHead"],
              selinfo["docHead"])
        check("pick print: no answers / no 정답 text / 2 cols / work space",
              selinfo["answers"] == 0 and not selinfo["ansWord"] and selinfo["cols"] and selinfo["work"],
              (selinfo["answers"], selinfo["ansWord"], selinfo["cols"], selinfo["work"]))
        checker = await page.evaluate("""() => {
            document.body.classList.add('print-measure');
            const colOver = [...document.querySelectorAll('#printRoot .pp-col')].filter(c => c.scrollHeight > c.clientHeight + 2).length;
            const sheetOver = [...document.querySelectorAll('#printRoot .pp-sheet')].filter(s => s.scrollHeight > s.clientHeight + 2).length;
            document.body.classList.remove('print-measure');
            return { colOver, sheetOver };
        }""")
        check("pick print: no column/sheet overflow", checker["colOver"] == 0 and checker["sheetOver"] == 0, checker)

        # 같은 쪽에서 다시 열면 선택 유지 → 선택한 쪽 정답·풀이 출력
        await page.locator("#btnPrint").click()
        await page.wait_for_timeout(120)
        check("pick: reopening on same page keeps the chosen 7 pages", (await page.locator("#pmSelCount").text_content()).strip() == "7쪽 · 46문제 선택됨",
              (await page.locator("#pmSelCount").text_content()).strip())
        c_before = await page.evaluate("window.__printCalls")
        await page.locator("#pmSelAnswers").click()
        await page.wait_for_timeout(250)
        ans7 = await page.evaluate("""() => {
            const r = document.querySelector('#printRoot');
            return { cls: r.className, items: r.querySelectorAll('.ans-item').length,
                     blocks: [...r.querySelectorAll('.ans-page-block')].map(b => b.dataset.page),
                     head: (r.querySelector('.ans-doc-head') || { textContent: '' }).textContent,
                     hasAns: r.textContent.includes('146cm') && r.textContent.includes('3가지'),
                     no99: r.querySelectorAll('.ans-item[data-no="5"]').length };
        }""")
        check("pick answers: answer sheet for chosen pages only (7 blocks, 46 items, problem 5 of p99 absent)",
              "is-answers" in ans7["cls"] and ans7["blocks"] == ["98", "105", "106", "108", "109", "110", "120"] and ans7["items"] == 46 and ans7["no99"] == 0,
              (ans7["blocks"], ans7["items"], ans7["no99"]))
        check("pick answers: head for selection, answers included, print called",
              "98, 105~106, 108~110, 120쪽 · 7쪽 · 46문제" in ans7["head"] and ans7["hasAns"] and await page.evaluate("window.__printCalls") == c_before + 1,
              ans7["head"])

        # 다른 쪽으로 넘어가면 그 쪽으로 초기화
        await page.locator(".chip", has_text="104").click()
        await page.wait_for_timeout(120)
        await page.locator("#btnPrint").click()
        await page.wait_for_timeout(120)
        check("pick: after moving to 104 the menu starts from 104 (1쪽 · 8문제 선택됨)",
              (await page.locator("#pmSelCount").text_content()).strip() == "1쪽 · 8문제 선택됨" and await page.locator("#pmStart").input_value() == "104",
              ((await page.locator("#pmSelCount").text_content()).strip(), await page.locator("#pmStart").input_value()))
        # 모두 해제 → 안내 + 버튼 비활성 → 다시 탭하면 복구
        await page.locator('#pmChips .pm-chip[data-page="104"]').click()
        check("pick: empty selection shows hint and disables both print buttons",
              (await page.locator("#pmSelCount").text_content()).strip() == "쪽을 선택하지 않았어요"
              and await page.locator("#pmSelPrint").is_disabled() and await page.locator("#pmSelAnswers").is_disabled(),
              (await page.locator("#pmSelCount").text_content()).strip())
        await page.locator('#pmChips .pm-chip[data-page="104"]').click()
        check("pick: tapping a chip again re-enables printing", await page.locator("#pmSelPrint").is_enabled() and (await page.locator("#pmSelCount").text_content()).strip() == "1쪽 · 8문제 선택됨")
        # 단일 쪽 지정 출력: 1장 · 문서 머리글 없음 · 정답 없음
        await page.locator("#pmSelPrint").click()
        await page.wait_for_timeout(250)
        one = await page.evaluate("""() => { const r = document.querySelector('#printRoot'); return { sheets: r.querySelectorAll('.pp-sheet').length, pages: [...r.querySelectorAll('.pp-sheet')].map(s => s.dataset.page), probs: [...r.querySelectorAll('.pp-problem')].map(e => e.dataset.no), docHeads: r.querySelectorAll('.pp-doc-head').length, answers: r.querySelectorAll('.answer, .ans-toggle, .ans-row, .explain, .ans-main').length, ansWord: r.textContent.includes('정답') }; }""")
        check("pick print single (104): 1 sheet, problems 44~51, no doc head, no answers",
              one["sheets"] == 1 and one["pages"] == ["104"] and one["probs"] == [str(n) for n in range(44, 52)] and one["docHeads"] == 0 and one["answers"] == 0 and not one["ansWord"], one)

        # 98, 105, 120 세 쪽 띄엄띄엄 고르기 → 문제지 + 정답·풀이 연속 출력
        await page.locator("#btnPrint").click()
        await page.wait_for_timeout(120)
        await page.locator('#pmChips .pm-chip[data-page="104"]').click()   # 현재 쪽 해제
        for pg in ("98", "105", "120"):
            await page.locator(f'#pmChips .pm-chip[data-page="{pg}"]').click()
        check("pick: 98,105,120 -> 3쪽 · 20문제 선택됨, selects 98~120",
              (await page.locator("#pmSelCount").text_content()).strip() == "3쪽 · 20문제 선택됨"
              and (await page.locator("#pmSelPages").text_content()).strip() == "98, 105, 120쪽"
              and await page.locator("#pmStart").input_value() == "98" and await page.locator("#pmEnd").input_value() == "120",
              ((await page.locator("#pmSelCount").text_content()).strip(), (await page.locator("#pmSelPages").text_content()).strip()))
        await page.screenshot(path=os.path.join(SHOTS, "desktop_13_print_pick.png"))
        await page.locator("#pmSelPrint").click()
        await page.wait_for_timeout(250)
        expect3 = [str(n) for n in range(1, 5)] + [str(n) for n in range(52, 60)] + [str(n) for n in range(73, 81)]
        three = await page.evaluate("""() => { const r = document.querySelector('#printRoot'); const s = [...r.querySelectorAll('.pp-sheet')]; return { sheets: s.length, pages: s.map(x => x.dataset.page), probs: [...r.querySelectorAll('.pp-problem')].map(e => e.dataset.no), docHead: (r.querySelector('.pp-doc-head') || { textContent: '' }).textContent, answers: r.querySelectorAll('.answer, .ans-toggle, .ans-row, .explain, .ans-main').length, ansWord: r.textContent.includes('정답'), cols: s.every(x => x.querySelectorAll('.pp-col').length === 2), work: [...r.querySelectorAll('.pp-problem')].every(e => e.querySelector('.pp-work')) }; }""")
        check("pick print 3: sheets 98,105,120 with 20 problems (1~4, 52~59, 73~80)", three["sheets"] == 3 and three["pages"] == ["98", "105", "120"] and three["probs"] == expect3, (three["pages"], len(three["probs"])))
        check("pick print 3: doc head 98, 105, 120쪽 · 3쪽 · 20문제, no answers, 2 cols, work space",
              "98, 105, 120쪽 · 3쪽 · 20문제" in three["docHead"] and three["answers"] == 0 and not three["ansWord"] and three["cols"] and three["work"], three["docHead"])
        await page.locator("#btnPrint").click()
        await page.wait_for_timeout(120)
        await page.locator("#pmSelAnswers").click()
        await page.wait_for_timeout(250)
        an3 = await page.evaluate("""() => { const r = document.querySelector('#printRoot'); return { cls: r.className, items: [...r.querySelectorAll('.ans-item')].map(e => e.dataset.no), blocks: [...r.querySelectorAll('.ans-page-block')].map(b => b.dataset.page), head: (r.querySelector('.ans-doc-head') || { textContent: '' }).textContent, hasAns: r.textContent.includes('146cm') && r.textContent.includes('3가지'), no5: r.querySelectorAll('.ans-item[data-no="5"]').length }; }""")
        check("pick answers 3: only 98,105,120 blocks with 20 items (no p99 problem 5)",
              "is-answers" in an3["cls"] and an3["blocks"] == ["98", "105", "120"] and an3["items"] == expect3 and an3["no5"] == 0,
              (an3["blocks"], len(an3["items"]), an3["no5"]))
        check("pick answers 3: head for selection and answers present", "98, 105, 120쪽 · 3쪽 · 20문제" in an3["head"] and an3["hasAns"], an3["head"])

        check("desktop: no console/page errors", len(errors) == 0, (errors[:5], bad[:5]))
        await ctx.close()

        # ───────── mobile 390 ─────────
        mctx = await browser.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True, has_touch=True,
                                         user_agent="Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1")
        mpage = await mctx.new_page()
        await mpage.add_init_script("window.__printCalls = 0; window.print = function(){ window.__printCalls++; };")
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

        # ── 모바일 390: 🧠 유형·쌍둥이·응용 패널 ──
        mp73 = mpage.locator('.text-sheet .problem[data-key="120-73"]')
        await mp73.locator(".analysis-toggle").tap()
        await mpage.wait_for_timeout(120)
        check("mobile analysis: panel opens (8 toggles on page 120)", await mp73.locator(".analysis-box").is_visible() and await mpage.locator(".text-sheet .analysis-toggle").count() == 8)
        await mp73.locator(".ab-twin .ab-ans-toggle").tap()
        await mp73.locator(".ab-applied .ab-ans-toggle").tap()
        await mpage.wait_for_timeout(120)
        check("mobile analysis: twin/applied answers open", await mp73.locator(".ab-twin .ab-ans").is_visible() and await mp73.locator(".ab-applied .ab-ans").is_visible())
        malay = await mpage.evaluate("""() => { const b = document.querySelector('.problem[data-key="120-73"] .analysis-box'); const r = b.getBoundingClientRect(); const btn = document.querySelector('.problem[data-key="120-73"] .analysis-toggle').getBoundingClientRect(); return { sw: document.documentElement.scrollWidth, iw: innerWidth, overX: b.scrollWidth - b.clientWidth, left: r.left, right: r.right, btnH: btn.height, badgeOver: [...b.querySelectorAll('.ab-badge')].filter(e => e.scrollWidth > e.clientWidth + 1 || e.getBoundingClientRect().right > innerWidth + 1).length, qOver: [...b.querySelectorAll('.ab-q, .ab-a, .ab-sol')].filter(e => e.scrollWidth > e.clientWidth + 1).length }; }""")
        check("mobile analysis: no horizontal overflow / clipped badge or text at 390px", malay["sw"] <= malay["iw"] + 1 and malay["overX"] <= 1 and malay["left"] >= 0 and malay["right"] <= malay["iw"] + 1 and malay["badgeOver"] == 0 and malay["qOver"] == 0 and malay["btnH"] >= 36, malay)
        await mp73.scroll_into_view_if_needed()
        await mpage.wait_for_timeout(120)
        await mpage.screenshot(path=os.path.join(SHOTS, "mobile_03c_analysis_120_73.png"))
        await mp73.locator(".analysis-toggle").tap()
        await mpage.wait_for_timeout(80)
        check("mobile analysis: panel closes again", await mp73.locator(".analysis-box").is_hidden())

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

        # ── 모바일: 하단 필기 도구 접기 / 펼치기 + 인쇄 메뉴 ──
        check("mobile dock: toggle visible", await mpage.locator("#btnDockToggle").is_visible())
        await mpage.locator("#btnDockToggle").click()
        await mpage.wait_for_timeout(150)
        check("mobile dock: collapsed -> toolbar hidden, pill shown", await mpage.locator("#toolbar").is_hidden() and await mpage.locator("#dockPill").is_visible())
        check("mobile dock: pill shows pen mode", "펜" in (await mpage.locator("#dockPill").text_content()), (await mpage.locator("#dockPill").text_content()).strip())
        await mpage.screenshot(path=os.path.join(SHOTS, "mobile_04b_collapsed_pen.png"))
        # 텍스트 보기에서 맨 아래 문제(120쪽 80번)가 알약에 가리지 않는지
        await mpage.locator("#modeText").click()
        await mpage.wait_for_selector(".text-sheet")
        await mpage.wait_for_timeout(200)
        await mpage.evaluate("window.scrollTo(0, document.body.scrollHeight)")
        await mpage.wait_for_timeout(150)
        cov = await mpage.evaluate("""() => {
            const pill = document.querySelector('#dockPill').getBoundingClientRect();
            const probs = [...document.querySelectorAll('.text-sheet .problem')];
            const last = probs[probs.length - 1].getBoundingClientRect();
            return { lastBottom: Math.round(last.bottom), pillTop: Math.round(pill.top), pillH: Math.round(pill.height),
                     sw: document.documentElement.scrollWidth, iw: innerWidth, pillText: document.querySelector('#dockPill').textContent.replace(/\\s+/g, ' ').trim() };
        }""")
        check("mobile dock: pill shows 텍스트 mode", "텍스트" in cov["pillText"], cov["pillText"])
        check("mobile collapsed: last problem not covered by pill", cov["lastBottom"] <= cov["pillTop"], cov)
        check("mobile collapsed: no horizontal overflow", cov["sw"] <= cov["iw"] + 1, (cov["sw"], cov["iw"]))
        await mpage.screenshot(path=os.path.join(SHOTS, "mobile_05_text_collapsed.png"))
        # 한 번 탭하면 다시 펼쳐지고, 접힘 상태는 새로고침 후에도 유지
        await mpage.locator("#dockPill").click()
        await mpage.wait_for_timeout(150)
        check("mobile dock: pill tap expands", await mpage.locator("#toolbar").is_visible() and await mpage.locator("#dockPill").is_hidden())
        tbox2 = await mpage.locator("#toolbar").bounding_box()
        check("mobile text: toolbar still compact row", tbox2["height"] < 95, tbox2["height"])
        await mpage.locator("#btnDockToggle").click()
        await mpage.wait_for_timeout(100)
        await mpage.reload()
        await mpage.wait_for_selector(".chip")
        await mpage.wait_for_timeout(300)
        check("mobile dock: collapsed state remembered after reload", await mpage.locator("#toolbar").is_hidden() and await mpage.locator("#dockPill").is_visible())
        await mpage.locator("#dockPill").click()
        await mpage.wait_for_timeout(150)
        check("mobile dock: reloaded page expands again", await mpage.locator("#toolbar").is_visible())
        # 모바일 인쇄 메뉴: 현재 쪽 문제지 1장 + window.print 호출
        await mpage.locator("#btnPrint").click()
        check("mobile print: menu opens", await mpage.locator("#printMenu").is_visible())
        pm = await mpage.locator(".pm-panel").bounding_box()
        check("mobile print: panel inside viewport", pm["x"] >= 0 and pm["x"] + pm["width"] <= 391 and pm["y"] >= 0 and pm["y"] + pm["height"] <= 845, pm)
        await mpage.wait_for_timeout(250)
        await mpage.screenshot(path=os.path.join(SHOTS, "mobile_06_print_menu.png"))
        await mpage.locator("#pmCurrent").click()
        await mpage.wait_for_timeout(150)
        mob = await mpage.evaluate("""() => { const r = document.querySelector('#printRoot'); return { sheets: r.querySelectorAll('.pp-sheet').length, pages: [...r.querySelectorAll('.pp-sheet')].map(s => s.dataset.page), calls: window.__printCalls, answers: r.querySelectorAll('.answer, .ans-toggle, .ans-row').length }; }""")
        check("mobile print: current page 120 worksheet, print called", mob["sheets"] == 1 and mob["pages"] == ["120"] and mob["calls"] == 1 and mob["answers"] == 0, mob)
        sw5 = await mpage.evaluate("() => [document.documentElement.scrollWidth, innerWidth]")
        check("mobile print: no horizontal overflow after print build", sw5[0] <= sw5[1] + 1, sw5)

        # ── 모바일 390: 지정 쪽수 선택(칩·드롭다운) · 요약 · 선택 쪽 출력 ──
        await mpage.locator("#btnPrint").click()
        await mpage.wait_for_timeout(200)
        check("mobile pick: section visible", await mpage.locator("#pmPick").is_visible())
        check("mobile pick: default = current page 120 (1쪽 · 8문제 선택됨)", (await mpage.locator("#pmSelCount").text_content()).strip() == "1쪽 · 8문제 선택됨", await mpage.locator("#pmSelCount").text_content())
        await mpage.locator('#pmChips .pm-chip[data-page="98"]').tap()
        await mpage.locator('#pmChips .pm-chip[data-page="105"]').tap()
        await mpage.wait_for_timeout(150)
        check("mobile pick: tap chips 98,105 -> 3쪽 · 20문제 선택됨, 98, 105, 120쪽",
              (await mpage.locator("#pmSelCount").text_content()).strip() == "3쪽 · 20문제 선택됨"
              and (await mpage.locator("#pmSelPages").text_content()).strip() == "98, 105, 120쪽"
              and await mpage.locator("#pmStart").input_value() == "98" and await mpage.locator("#pmEnd").input_value() == "120",
              ((await mpage.locator("#pmSelCount").text_content()).strip(), await mpage.locator("#pmStart").input_value(), await mpage.locator("#pmEnd").input_value()))
        mlay = await mpage.evaluate("""() => {
            const panel = document.querySelector('.pm-panel');
            const pr = panel.getBoundingClientRect();
            const card = document.querySelector('#pmPick').getBoundingClientRect();
            const chips = [...document.querySelectorAll('#pmChips .pm-chip')].map(c => c.getBoundingClientRect());
            const clip = s => { const e = document.querySelector(s); return e ? e.scrollWidth > e.clientWidth + 1 : true; };
            const vis = s => { const b = document.querySelector(s).getBoundingClientRect(); return b.left >= 0 && b.top >= 0 && b.right <= innerWidth + 1 && b.bottom <= innerHeight + 1; };
            return { panelIn: pr.left >= 0 && pr.top >= 0 && pr.right <= innerWidth + 1 && pr.bottom <= innerHeight + 1,
                     pOverX: panel.scrollWidth - panel.clientWidth, docOverX: document.documentElement.scrollWidth - innerWidth,
                     clipped: ['#pmSelPrint', '#pmSelAnswers', '#pmSelCount', '#pmStart', '#pmEnd'].filter(clip),
                     chipsIn: chips.length === 18 && chips.every(c => c.left >= card.left - 1 && c.right <= card.right + 1 && c.height >= 36 && c.width >= 36),
                     minH: Math.min(...chips.map(c => Math.round(c.height))), minW: Math.min(...chips.map(c => Math.round(c.width))),
                     btnsVis: vis('#pmSelPrint') && vis('#pmSelAnswers'),
                     stacked: document.querySelector('#pmSelAnswers').getBoundingClientRect().top >= document.querySelector('#pmSelPrint').getBoundingClientRect().bottom - 1 };
        }""")
        check("mobile pick layout: panel inside 390x844, no clip/h-overflow, 18 chips >=36px, both buttons visible (stacked)",
              mlay["panelIn"] and mlay["pOverX"] <= 1 and mlay["docOverX"] <= 1 and not mlay["clipped"] and mlay["chipsIn"] and mlay["btnsVis"] and mlay["stacked"], mlay)
        await mpage.screenshot(path=os.path.join(SHOTS, "mobile_07_print_pick.png"))
        await mpage.locator("#pmSelPrint").scroll_into_view_if_needed()
        await mpage.wait_for_timeout(100)
        abox = await mpage.locator("#pmSelAnswers").bounding_box()
        check("mobile pick: selected-answers button reachable inside viewport", abox["y"] >= 0 and abox["y"] + abox["height"] <= 845, abox)
        await mpage.screenshot(path=os.path.join(SHOTS, "mobile_08_print_pick_bottom.png"))
        c0 = await mpage.evaluate("window.__printCalls")
        await mpage.locator("#pmSelPrint").click()
        await mpage.wait_for_timeout(250)
        mobsel = await mpage.evaluate("""() => { const r = document.querySelector('#printRoot'); return { sheets: r.querySelectorAll('.pp-sheet').length, pages: [...r.querySelectorAll('.pp-sheet')].map(s => s.dataset.page), problems: r.querySelectorAll('.pp-problem').length, answers: r.querySelectorAll('.answer, .ans-toggle, .ans-row, .explain, .ans-main').length, ansWord: r.textContent.includes('정답'), docHead: (r.querySelector('.pp-doc-head') || { textContent: '' }).textContent, printCalls: window.__printCalls }; }""")
        check("mobile pick print: 3 sheets 98,105,120 · 20 problems · no answers · print called",
              mobsel["sheets"] == 3 and mobsel["pages"] == ["98", "105", "120"] and mobsel["problems"] == 20 and mobsel["answers"] == 0 and not mobsel["ansWord"] and mobsel["printCalls"] == c0 + 1, mobsel)
        sw6 = await mpage.evaluate("() => [document.documentElement.scrollWidth, innerWidth]")
        check("mobile pick print: no horizontal overflow after build", sw6[0] <= sw6[1] + 1, sw6)
        # 같은 쪽에서 다시 열면 선택 유지 → 정답·풀이 출력
        await mpage.locator("#btnPrint").click()
        await mpage.wait_for_timeout(150)
        check("mobile pick: reopening keeps selection", (await mpage.locator("#pmSelCount").text_content()).strip() == "3쪽 · 20문제 선택됨", await mpage.locator("#pmSelCount").text_content())
        await mpage.locator("#pmSelAnswers").click()
        await mpage.wait_for_timeout(250)
        mobans = await mpage.evaluate("""() => { const r = document.querySelector('#printRoot'); return { cls: r.className, blocks: [...r.querySelectorAll('.ans-page-block')].map(b => b.dataset.page), items: r.querySelectorAll('.ans-item').length, head: (r.querySelector('.ans-doc-head') || { textContent: '' }).textContent, hasAns: r.textContent.includes('146cm') && r.textContent.includes('3가지') }; }""")
        check("mobile pick answers: 98,105,120 blocks · 20 answer items · answers present",
              "is-answers" in mobans["cls"] and mobans["blocks"] == ["98", "105", "120"] and mobans["items"] == 20 and mobans["hasAns"] and "98, 105, 120쪽 · 3쪽 · 20문제" in mobans["head"], (mobans["blocks"], mobans["items"]))
        # 드롭다운으로 범위(116~118) → 칩 자동 선택, 다시 칩으로 117 빼고 120 더하기
        await mpage.locator("#btnPrint").click()
        await mpage.wait_for_timeout(150)
        await mpage.select_option("#pmStart", "116")
        await mpage.select_option("#pmEnd", "118")
        await mpage.wait_for_timeout(100)
        check("mobile pick: selects 116~118 -> 3쪽 · 24문제 선택됨, chips 116,117,118",
              (await mpage.locator("#pmSelCount").text_content()).strip() == "3쪽 · 24문제 선택됨"
              and [t.strip() for t in await mpage.locator("#pmChips .pm-chip.is-on").all_text_contents()] == ["116", "117", "118"],
              (await mpage.locator("#pmSelCount").text_content()).strip())
        await mpage.locator('#pmChips .pm-chip[data-page="117"]').tap()
        await mpage.locator('#pmChips .pm-chip[data-page="120"]').tap()
        check("mobile pick: chip remove 117 + add 120 -> 3쪽 · 24문제 선택됨, chips 116,118,120",
              (await mpage.locator("#pmSelCount").text_content()).strip() == "3쪽 · 24문제 선택됨"
              and [t.strip() for t in await mpage.locator("#pmChips .pm-chip.is-on").all_text_contents()] == ["116", "118", "120"],
              [t.strip() for t in await mpage.locator("#pmChips .pm-chip.is-on").all_text_contents()])
        for pg in ("116", "118", "120"):
            await mpage.locator(f'#pmChips .pm-chip[data-page="{pg}"]').tap()
        await mpage.wait_for_timeout(100)
        check("mobile pick: deselect all -> hint + disabled print buttons",
              (await mpage.locator("#pmSelCount").text_content()).strip() == "쪽을 선택하지 않았어요"
              and await mpage.locator("#pmSelPrint").is_disabled() and await mpage.locator("#pmSelAnswers").is_disabled(),
              (await mpage.locator("#pmSelCount").text_content()).strip())
        await mpage.locator("#printMenu .pm-close").click()
        check("mobile pick: close button closes menu", await mpage.locator("#printMenu").is_hidden())
        sw7 = await mpage.evaluate("() => [document.documentElement.scrollWidth, innerWidth]")
        check("mobile pick: no horizontal overflow after closing", sw7[0] <= sw7[1] + 1, sw7)

        check("mobile: no console/page errors", len(merrors) == 0, merrors[:5])
        await mctx.close()

        # ── analysis.json이 실패해도 기본 앱은 그대로 동작 ──
        fctx = await browser.new_context(viewport={"width": 1280, "height": 900})
        fpage = await fctx.new_page()
        ferrs = []
        fpage.on("pageerror", lambda e: ferrs.append(str(e)))
        await fpage.route("**/analysis.json", lambda route: route.abort())
        await fpage.goto(URL)
        await fpage.wait_for_selector(".chip")
        await fpage.locator(".chip[data-page='120']").click()
        await fpage.locator("#modeText").click()
        await fpage.wait_for_selector(".text-sheet")
        await fpage.wait_for_timeout(150)
        check("fallback: analysis.json blocked -> 8 problems render, 0 🧠 toggles, no page error", await fpage.locator(".text-sheet .problem").count() == 8 and await fpage.locator(".analysis-toggle").count() == 0 and await fpage.locator(".analysis-box").count() == 0 and len(ferrs) == 0, ferrs[:3])
        await fpage.locator(".text-sheet .ans-toggle").first.click()
        check("fallback: answer toggle still works without analysis.json", await fpage.locator(".text-sheet .answer").first.is_visible())
        await fctx.close()
        await browser.close()

    fails = [r for r in results if not r[1]]
    print("\n==== %d/%d passed ====" % (len(results) - len(fails), len(results)))
    if fails:
        print("FAILED:", [f[0] for f in fails])
        sys.exit(1)

asyncio.run(main())
