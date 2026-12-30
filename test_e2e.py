"""Full actual browser test with installed local model; no mocked generation. Optional PATRY_CHROMIUM executable. Requires playwright and Chromium. All data synthetic."""
import asyncio, pathlib, time, json, os, subprocess, sys, urllib.request
from openpyxl import load_workbook
ROOT=pathlib.Path(__file__).resolve().parent
import tempfile
URL='http://127.0.0.1:8768'
results=[]
def check(name,passed,detail=''):
    results.append({'test':name,'passed':bool(passed),'detail':detail}); print(name,passed,detail,flush=True)
    assert passed,name

async def main():
  from playwright.async_api import async_playwright
  async with async_playwright() as p:
    browser=await p.chromium.launch(executable_path=os.environ.get('PATRY_CHROMIUM') or None,headless=True,args=['--no-sandbox','--disable-dev-shm-usage'])
    page=await browser.new_page(viewport={'width':1440,'height':960},accept_downloads=True)
    errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
    await page.goto(URL,wait_until='domcontentloaded')
    async def hold(n=2): await asyncio.sleep(.1)
    async def group(name):
        await page.get_by_role('tab',name='Draft inbox').click()
        await page.locator('#draftList .draft-row').filter(has_text=name).click()
    async def state(): return await (await page.request.get(URL+'/api/state')).json()
    async def generate(name):
        await group(name); await hold(1.3)
        if name=='Avery Stone': await page.locator('#sender').select_option('Dana Kessler')
        async with page.expect_response(lambda r: r.url.endswith('/api/generate'),timeout=240000) as response:
            await page.get_by_role('button',name='Generate AI draft').click()
        r=await response.value
        if not r.ok: raise RuntimeError(str(await r.json()))
        await page.locator('#draftBody').wait_for()
        await page.get_by_role('button',name='Regenerate AI draft').wait_for(timeout=5000)
        await page.locator('#draftBody').scroll_into_view_if_needed(); await hold(3)
        s=await state(); g=next(g for g in s['groups'] if g['person']==name)
        check('real AI '+name,g['draft']['validation']['ok'],f"{g['stage']}; {g['draft']['model']}; {g['draft'].get('retry_count')} retries")
        await page.screenshot(path=str(out/(name.split()[0]+'.png')),full_page=False)
        return g
    try:
        await hold(2)
        await page.locator('#upload').set_input_files(str(ROOT/'data/sample.xlsx'))
        await page.get_by_text('sample.xlsx loaded. 42 rows checked.').wait_for();await hold(3)
        s=await state(); check('actual Excel upload totals',s['counts']['total']==42 and s['counts']['overdue']==24,str(s['counts']))
        await page.screenshot(path=str(out/'overview.png'),full_page=False)
        d=await generate('Daniel Cho');check('friendly source', 'OI-009' in d['draft']['body'] and d['stage']=='friendly')
        f=await generate('Sofia Marchetti');check('firm source and ask','OI-007' in f['draft']['body'] and 'delivery date' in f['draft']['body'].lower())
        await page.get_by_role("button",name="Compare drafts").click(); await page.locator("#comparePanel").scroll_into_view_if_needed();await hold(3);await page.screenshot(path=str(out/'comparison.png'),full_page=False)
        await page.get_by_role("button",name="Close",exact=True).click()
        await page.get_by_role('button',name='Approve draft').scroll_into_view_if_needed(); await page.get_by_role('button',name='Approve draft').click();await page.get_by_text('Draft approved locally. Nothing was sent.').wait_for();await hold(2)
        s=await state(); sof=next(g for g in s['groups'] if g['person']=='Sofia Marchetti');check('approval recorded, no count change',bool(sof['approval']) and next(i for i in s['items'] if i['id']=='OI-007')['reminders']==1)
        await page.get_by_role('button',name='Mark received',exact=True).click();await page.get_by_text('Item OI-007 marked received. Overdue list refreshed.').wait_for();await hold(2)
        s=await state();check('received removes from overdue and draft', s['counts']['overdue']==23 and not any(g['person']=='Sofia Marchetti' for g in s['groups']) and next(i for i in s['items'] if i['id']=='OI-007')['status']=='Received')
        a=await generate('Avery Stone');check('mixed escalation one draft with 4 IDs and contact',a['stage']=='escalate' and len(a['items'])==4 and a['cc']=='renee.okafor@corvane.example' and all(i in a['draft']['body'] for i in a['items']))
        await page.locator('#draftList .draft-row').filter(has_text='Omar Haddad').click();await page.get_by_text('Review hold',exact=True).wait_for(); check('missing CC holds',not await page.get_by_role('button',name='Generate AI draft').is_enabled());await hold(3)
        await page.get_by_role('tab',name='Overview').click();await hold(2)
        async with page.expect_download() as dl:
            await page.get_by_role('button',name='Export register').click()
        download=await dl.value; await download.save_as(str(out/'export.xlsx'))
        w=load_workbook(out/'export.xlsx',data_only=True); r=next(row for row in w['Register'].values if row[0]=='OI-007'); check('actual exported received workbook',r[11]=='Received' and str(r[12]).startswith('2026-12-29'));w.close()
        check('browser JS errors zero',not errors,str(errors))
        await hold(3)
    finally:
        (out/'results.json').write_text(json.dumps({'tests':results,'javascript_errors':errors},indent=2)); print('Evidence:',out,flush=True)
        await browser.close()
if __name__=="__main__":
    out=pathlib.Path(tempfile.mkdtemp(prefix="chaseboard-e2e-"))
    env=os.environ.copy()
    with open(out/'server.log','w') as log:
        proc=subprocess.Popen([sys.executable,str(ROOT/'server.py'),'--port','8768'],env=env,cwd=ROOT,stdout=log,stderr=log)
        try:
            for _ in range(50):
                try: urllib.request.urlopen(URL+'/api/state',timeout=.5).close();break
                except OSError:time.sleep(.1)
            else:raise RuntimeError('Server unavailable')
            asyncio.run(main())
        finally:proc.terminate();proc.wait(timeout=5)
