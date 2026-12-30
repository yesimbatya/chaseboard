"""Browser smoke tests (run with Playwright installed; no AI inference invoked)."""
import os, subprocess, sys, time, urllib.request
from pathlib import Path

ROOT=Path(__file__).resolve().parent

def main():
    from playwright.sync_api import sync_playwright
    port=8767
    url=f'http://127.0.0.1:{port}'
    proc=subprocess.Popen([sys.executable,str(ROOT/'server.py'),'--port',str(port)],cwd=ROOT)
    try:
        for _ in range(30):
            try:
                urllib.request.urlopen(url+'/api/state',timeout=.5).close()
                break
            except OSError: time.sleep(.1)
        else: raise RuntimeError('Server failed to start')
        with sync_playwright() as p:
            opts={'headless':True,'args':['--no-sandbox']}
            if os.environ.get('PATRY_CHROMIUM'):opts['executable_path']=os.environ['PATRY_CHROMIUM']
            b=p.chromium.launch(**opts)
            page=b.new_page(viewport={'width':1280,'height':900})
            errors=[]; page.on('pageerror',lambda e:errors.append(str(e)))
            page.goto(url,wait_until='domcontentloaded')
            page.get_by_role('button',name='Load supplied workbook').click()
            page.get_by_text('Supplied workbook loaded.').wait_for()
            values=page.locator('.metric-value').all_text_contents()
            assert values[0]=='42' and values[1]=='24', values
            page.get_by_role('tab',name='Draft inbox').click()
            page.locator('#draftList .draft-row').filter(has_text='Omar Haddad').click()
            assert page.get_by_text('Review hold',exact=True).is_visible()
            assert not page.get_by_role('button',name='Generate AI draft').is_enabled()
            page.locator('#draftList .draft-row').filter(has_text='Avery Stone').click()
            assert page.locator('#sender').input_value()==''
            assert page.locator('#sender option').count()==3
            page.get_by_role('button',name='Generate AI draft').click()
            assert 'Choose a recorded sender' in page.locator('#toast').inner_text()
            page.get_by_role('tab',name='Item register').click()
            page.locator('#search').fill('OI-001')
            assert 'Open' not in page.locator('#rows').inner_text() or 'OI-001' in page.locator('#rows').inner_text()
            page.get_by_role('button',name='Received',exact=True).click()
            page.get_by_text('Item OI-001 marked received.').wait_for()
            assert 'Received' in page.locator('#rows').inner_text()
            assert "23 overdue" in page.locator(".title").inner_text()
            page.set_viewport_size({'width':390,'height':844})
            page.locator('.mobileNav [data-value="0"]').click()
            assert page.evaluate('document.documentElement.scrollWidth')<=390
            assert not errors, errors
            b.close()
        print('PASS: workbook load, 42/24 totals, held approval lock, mixed requester guard, received/recalc, mobile layout, JS errors zero')
    finally:
        proc.terminate();proc.wait(timeout=5)

if __name__=='__main__':main()
