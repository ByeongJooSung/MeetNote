#!/usr/bin/env python3
"""회의 내용 표: 칸 안 그림·셀 블록(F5/F2)·키보드 크기 조절 점검 (Playwright). 실행: python tests/table_cells.py
① 칸 안에서 Ctrl+V 그림 → 그 칸에 들어감, HWPX·DOCX·PDF 내보내기에도 칸 안에
② F5: 지금 칸 → F5 다시 + 방향키로 넓히기 → Esc, F2도 같음, 칸 끝 Shift+방향키로 시작
③ Ctrl+방향키 열 너비·행 높이(표 크기 바뀜), Alt+방향키 열 너비(표 너비 유지) ④ 셀 블록 Ctrl+C·Delete·글자 입력
"""
import asyncio, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import smoke
from minutes_coop import PASTE

CELL = "#docEditor table tr:nth-child({r}) > :nth-child({c})"

async def run():
    from playwright.async_api import async_playwright
    ok = True
    def expect(c, m):
        nonlocal ok; print(('PASS ' if c else 'FAIL ') + m); ok = ok and bool(c)
    srv, url = smoke.serve()
    async with async_playwright() as p:
        b = await p.chromium.launch()
        ctx = await b.new_context(viewport={'width': 1400, 'height': 900}, service_workers='block')
        await ctx.add_init_script(smoke.NO_LOGIN)
        pg = await ctx.new_page(); errs = []; pg.on('pageerror', lambda e: errs.append(str(e)))
        await pg.goto(url); await pg.wait_for_timeout(1800)
        if await pg.locator('#gateSkip').is_visible(): await pg.click('#gateSkip')
        await pg.wait_for_timeout(700); await pg.click('#dashNew'); await pg.wait_for_timeout(400)
        await pg.click('#docEditor'); await pg.evaluate('__meetnote.insertTable(3, 3)'); await pg.wait_for_timeout(200)
        sel_n = lambda: pg.evaluate('__meetnote.selCells.length')

        # ① 칸 안 그림
        await pg.click(CELL.format(r=2, c=2))
        await pg.evaluate(PASTE, ['#docEditor', 'img', ''])
        await pg.wait_for_timeout(700)
        expect(await pg.evaluate(f"!!document.querySelector('{CELL.format(r=2, c=2)} img')"), '① Ctrl+V 그림이 커서가 있던 칸 안에 들어감')
        expect(await pg.evaluate("document.querySelectorAll('#docEditor > p > img').length") == 0, '① 표 밖(아래)에 따로 생기지 않음')
        opts = "{ attCompact: true, chips: false, notes: false, minutes: false, transcript: false, photos: false }"
        sec = await pg.evaluate(f"async () => {{ const z = await JSZip.loadAsync(await __meetnote.buildHwpx({opts})); return z.file('Contents/section0.xml').async('string'); }}")
        import re
        expect(bool(re.search(r'<hp:tc [^>]*>(?:(?!</hp:tc>).)*<hp:pic ', sec, re.S)), '① HWPX: 그림이 표 칸(tc) 안에')
        dx = await pg.evaluate(f"async () => {{ const z = await JSZip.loadAsync(await __meetnote.buildDocx({opts})); const d = await z.file('word/document.xml').async('string'); return /<w:tc>(?:(?!<\\/w:tc>).)*<w:drawing>/s.test(d); }}")
        expect(dx, '① DOCX: 그림이 표 칸 안에')
        html = await pg.evaluate(f"__meetnote.buildExportInto(__meetnote.htmlBuilder('t'), {opts}).build()")
        expect(bool(re.search(r'<td[^>]*>(?:(?!</td>).)*<img ', html, re.S)), '① PDF(HTML): 그림이 칸 안에')

        # ② 셀 블록
        await pg.click(CELL.format(r=1, c=1)); await pg.keyboard.press('F5')
        expect(await sel_n() == 1 and await pg.evaluate("document.querySelector('#docEditor table').classList.contains('cblock')"), '② F5: 지금 칸이 셀 블록')
        await pg.keyboard.press('ArrowRight')
        expect(await sel_n() == 1 and await pg.evaluate(f"document.querySelector('{CELL.format(r=1, c=2)}').classList.contains('sel')"), '② F5 한 번 + 방향키: 블록이 옆 칸으로 옮겨 감')
        await pg.keyboard.press('F5'); await pg.keyboard.press('ArrowDown'); await pg.keyboard.press('ArrowRight')
        expect(await sel_n() == 4, f'② F5 두 번 + 방향키: 2×2로 넓힘 ({await sel_n()})')
        await pg.keyboard.press('Shift+ArrowLeft')
        expect(await sel_n() == 2, '② Shift+방향키: 좁히기')
        await pg.keyboard.press('F5')
        expect(await sel_n() == 9, '② F5 세 번: 표 전체')
        await pg.keyboard.press('Escape')
        expect(await sel_n() == 0 and not await pg.evaluate("document.querySelector('#docEditor table').classList.contains('cblock')"), '② Esc: 셀 블록 끝')
        await pg.click(CELL.format(r=1, c=1)); await pg.keyboard.press('F2'); await pg.keyboard.press('Shift+ArrowDown')
        expect(await sel_n() == 2, '② F2도 셀 블록 + Shift+방향키')
        await pg.keyboard.press('Escape')
        await pg.click(CELL.format(r=1, c=1)); await pg.keyboard.type('가'); await pg.keyboard.press('Shift+ArrowRight')
        expect(await sel_n() == 2, '② 글 끝에서 Shift+→: 옆 칸까지 셀 블록')

        # ③ 키보드 크기 조절
        widths = "Array.from(document.querySelectorAll('#docEditor table > colgroup > col')).map(c => Math.round(c.getBoundingClientRect().width))"
        tw = "Math.round(document.querySelector('#docEditor table').getBoundingClientRect().width)"
        w0, t0 = await pg.evaluate(widths), await pg.evaluate(tw)
        await pg.keyboard.press('Escape'); await pg.click(CELL.format(r=1, c=1)); await pg.keyboard.press('F5')
        await pg.keyboard.press('Control+ArrowRight'); await pg.keyboard.press('Control+ArrowRight')
        w1, t1 = await pg.evaluate(widths), await pg.evaluate(tw)
        expect(w1[0] - w0[0] in (15, 16, 17) and t1 > t0, f'③ Ctrl+→: 열 너비 넓힘, 표도 넓어짐 {w0}→{w1}')
        await pg.keyboard.press('Alt+ArrowLeft')
        w2, t2 = await pg.evaluate(widths), await pg.evaluate(tw)
        expect(w2[0] < w1[0] and w2[1] > w1[1] and abs(t2 - t1) <= 1, f'③ Alt+←: 옆 열과 나눠 좁힘, 표 너비 유지 {w1}→{w2}')
        h = "Math.round(document.querySelector('#docEditor table tr').getBoundingClientRect().height)"
        h0 = await pg.evaluate(h); await pg.keyboard.press('Control+ArrowDown'); await pg.keyboard.press('Control+ArrowDown'); h1 = await pg.evaluate(h)
        expect(h1 - h0 >= 10, f'③ Ctrl+↓: 행 높이 높임 {h0}→{h1}')
        expect(await pg.evaluate("__meetnote.S.docBlocks.some(b => !b.dead)"), '③ 바꾼 크기가 문서에 기록됨')

        # ④ 복사·지우기·입력
        await pg.keyboard.press('F5'); await pg.keyboard.press('ArrowRight')
        copied = await pg.evaluate("() => { const dt = new DataTransfer(); document.activeElement.dispatchEvent(new ClipboardEvent('copy', { clipboardData: dt, bubbles: true, cancelable: true })); return dt.getData('text/plain'); }")
        expect(copied == '가\t', f'④ 셀 블록 Ctrl+C: 탭으로 나눈 글 {copied!r}')
        await pg.keyboard.press('Delete')
        expect(await pg.evaluate(f"document.querySelector('{CELL.format(r=1, c=1)}').textContent.trim()") == '', '④ Delete: 고른 칸 내용 지움')
        await pg.keyboard.press('x')
        expect(await sel_n() == 0 and await pg.evaluate(f"document.querySelector('{CELL.format(r=1, c=2)}').textContent.includes('x')"), '④ 글자 입력: 셀 블록 끝나고 칸에 써짐')

        expect(not errs, f'JS 오류 없음 {errs[:1]}')
        await b.close()
    srv.shutdown()
    print('RESULT:', 'OK' if ok else 'FAIL')

if __name__ == '__main__': asyncio.run(run())
