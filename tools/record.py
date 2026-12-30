"""Record an actual loopback browser session with a visible pointer. No test doubles.
Run in --demo environment with Playwright, Chromium and PATRY_MODEL_PATH set.
The capture consists of Chromium screencast frames plus caption timestamps.
"""
from pathlib import Path
import base64, json, os, sys, subprocess, time, urllib.request
from playwright.sync_api import sync_playwright
from openpyxl import load_workbook
ROOT=Path(__file__).resolve().parents[1]
out=Path(sys.argv[1]).resolve()
out.mkdir(exist_ok=True,parents=True)
workbook=Path(sys.argv[2]).resolve() if len(sys.argv)>2 else ROOT/'data'/'sample.xlsx'
port=str(int(os.getenv('PATRY_RECORD_PORT', '8790')))
url='http://127.0.0.1:'+port+'/'
# Only a presentation cursor. Element text and app data come from the actual UI.
POINTER="""document.addEventListener('DOMContentLoaded',()=>{
const pointer=document.createElement('div');
pointer.setAttribute('aria-hidden','true');
pointer.style.cssText='position:fixed;left:0;top:0;width:26px;height:32px;pointer-events:none;z-index:99999;filter:drop-shadow(0px 1px 2px #0004)';
pointer.innerHTML='<svg width="25" height="32" viewBox="0 0 25 32"><path d="M2 2L2 26L9 20L14 30L19 27L14 18L23 17Z" fill="#142d31" stroke="#fff" stroke-width="2" stroke-linejoin="round"/></svg>';
function move(e){
const target=document.querySelector('dialog[open]')||document.body;
if(pointer.parentNode!==target)target.append(pointer);
pointer.style.transform='translate('+(e.clientX-2)+'px,'+(e.clientY-2)+'px)';
}
document.addEventListener('mousemove',move,true);
document.addEventListener('mousedown',e=>{
move(e);
const ring=document.createElement('div');
ring.style.cssText='position:fixed;width:30px;height:30px;border:3px solid #f88e3e;border-radius:50%;pointer-events:none;z-index:99998;left:'+(e.clientX-15)+'px;top:'+(e.clientY-15)+'px';
document.body.append(ring);
ring.animate([{transform:'scale(.3)',opacity:1},{transform:'scale(2.1)',opacity:0}],{duration:480}).onfinish=()=>ring.remove();
},true);
})"""
def record(p):
    browser=p.chromium.launch(executable_path=os.environ.get('PATRY_CHROMIUM') or None,headless=True,args=['--disable-dev-shm-usage'])
    page=browser.new_page(viewport={'width':1440,'height':900},device_scale_factor=1,accept_downloads=True)
    page.set_default_timeout(16000)
    page.on("dialog",lambda d:d.accept())
    errors=[]
    page.on('pageerror',lambda e:errors.append(str(e)))
    page.add_init_script(POINTER)
    page.goto(url)
    page.locator('#sample').wait_for()
    page.mouse.move(1210,717)
    session=page.context.new_cdp_session(page)
    frames=[]; marks=[]; waits=[]
    def frame(event):
        t=time.monotonic()
        path=out/f'{len(frames):06}.jpg'
        path.write_bytes(base64.b64decode(event["data"]))
        frames.append([t-start,path.name])
        session.send('Page.screencastFrameAck',{'sessionId':event['sessionId']})
    session.on('Page.screencastFrame',frame)
    start=time.monotonic()
    session.send('Page.startScreencast',{'format':'jpeg','quality':96,'maxWidth':1440,'maxHeight':900,'everyNthFrame':1})
    def title(label,text):
        marks.append([time.monotonic()-start,label,text])
        print(round(marks[-1][0],2),label,text,flush=True)
    def wait(n):page.wait_for_timeout(n*1000)
    def elem(sel):
        return page.locator(sel).first if isinstance(sel,str) else sel
    def point(sel,xf=.5,yf=.5):
        loc=elem(sel)
        loc.scroll_into_view_if_needed()
        box=loc.bounding_box()
        page.mouse.move(box['x']+box['width']*xf,box['y']+box['height']*yf,steps=16)
        wait(.18)
    def click(sel,xf=.5,yf=.5):
        point(sel,xf,yf);page.mouse.down();wait(.09);page.mouse.up();wait(.35)
    def act(key):return '[data-action="'+key+'"]'
    def choose(name):
        click(page.locator('.draft-row',has_text=name),.38)
    def generate():
        click(act('generate'));a=time.monotonic()-start;page.locator('#draftBody').wait_for(timeout=120000);waits.append([a,time.monotonic()-start])
        page.mouse.move(1320,150,steps=15);wait(.45)
    def upload(file):
        with page.expect_file_chooser() as fc:click(act('open'))
        fc.value.set_files(str(file))
        page.locator('.metric-value').first.wait_for()
    def write(sel,text):
        click(sel);elem(sel).fill('');elem(sel).press_sequentially(text,delay=39)
    try:
        title('01   IMPORT','A project manager has five construction projects. Who needs a reminder today?')
        wait(2.3)
        upload(workbook)
        assert page.locator('.metric-value').all_text_contents()==['42','24','19','14','5']
        title('02   TRIAGE','24 of 42 fictional items are overdue. I can review them by project or by person.')
        point('.metric:nth-child(2)',.78);wait(1.35);point('.project',.52);wait(1.7);point('.person',.78);wait(1.35)
        title('02   TRIAGE','Four are still in the seven-day wait. One date conflict leaves 19 items for 14 people.')
        point('.metric:nth-child(3)',.87);wait(1.4);point('.metric:nth-child(4)',.84);wait(1.65)
        click(page.locator('.person',has_text='Daniel Cho'),.43)
        wait(1.35)
        title('03   DRAFT','Qwen writes a friendly opening for the first reminder on Daniel’s unit schedule.')
        click('#rows [data-action=jump]');wait(.75);generate();wait(2)
        title('03   DRAFT','Sofia’s plans have had one reminder. This time I need a delivery date.')
        choose('Sofia Marchetti');wait(.8);generate();wait(1.5)
        click(act('compare'))
        title('03   COMPARE','Compare a first reminder with a firmer follow-up. Names and dates come from Excel.')
        point('#comparePanel .letter',.81,.19);wait(2.25);point('#comparePanel .pair>div:nth-child(2) .letter',.83,.6);wait(3.4)
        title('04   REVIEW','I add an unsupported claim about client approval. The draft is blocked.')
        click(page.locator('#comparePanel button',has_text='Sofia'));wait(.45)
        box=page.locator('#draftBody')
        base=box.input_value()
        # Paste fictional manager prose into the live plain-text editor.
        box.fill(base.replace("Thanks,", "The client has signed off on the changes.\n\nThanks,"))
        page.locator('#editWarnings').wait_for()
        assert page.locator(act('approve')).is_disabled()
        point('#editWarnings');wait(3.1)
        click('#revert')
        assert box.input_value()==base
        title('04   APPROVE','I choose a new sign-off and approve. The export will keep my edit. No email is sent.')
        click(act("wording"))
        point('#variant-signoff')
        page.locator('#variant-signoff').select_option(label="Thank you,")
        wait(1.35);click(act('applyWording'))
        assert 'Thank you,' in box.input_value()
        page.locator('#originNote',has_text='Edited sign-off').wait_for()
        assert page.locator(act('approve')).is_enabled()
        wait(.6);click(act('approve'));page.locator('[data-action=copy]').wait_for();wait(2.1)
        title('04   RECEIVE','I simulate receipt of the plans. Mark received drops the overdue count to 23.')
        page.mouse.move(1030,760);page.mouse.wheel(0,355);wait(.5)
        point('#composer [data-action=receive]');wait(1.52)
        click('#composer [data-action=receive]');page.get_by_text('OI-007 received').wait_for()
        assert '24 → 23' in page.locator('#composer').inner_text()
        wait(2.7);click(act('next'));wait(.4)
        title('05   AI CHECK','Tomas owes a report. The foundation permit is what the report is holding up.')
        choose('Tomas Lindqvist');wait(.85);generate();wait(.65)
        click('#checks')
        page.get_by_text('Rejected AI opening').wait_for()
        title('05   AI CHECK','Qwen treated the permit as a second item. The checker caught it and retried.')
        point('#dialog .note.warn',.91,.42);wait(3.7);title('05   DRAFT TEST','Separate batch. All 11 drafts kept the Excel lines. Four openings needed a retry.');point('#dialog .note.success',.91,.42);wait(3.2)
        click('#dialog [data-action=close]')
        title('06   IMPACT','Four late items hold up one site plan. Three people owe them.')
        click('#nav [data-action=tab][data-value="0"]');wait(.8);click('.focusCard')
        page.locator('.branch').first.wait_for();wait(2.7)
        click(page.locator('.branch',has_text="Avery Stone").locator('.branchAction button'))
        title('06   SENDER','Two people requested Avery’s four items across three projects. I choose one sender.')
        point('#sender');wait(1.2)
        click('#sender');page.keyboard.press('ArrowDown');page.keyboard.press('Enter');wait(.35)
        if page.locator('#sender').input_value()!='Dana Kessler':page.locator('#sender').select_option('Dana Kessler')
        wait(.8)
        title('06   ESCALATE','One item needs escalation. All four go in one draft with Renee copied.')
        generate();point('.metadata',.91);wait(.8)
        click(act('preview'))
        preview=page.locator('.mailPreview')
        assert preview.inner_text().count('[OI-')==4 and 'renee.okafor@corvane.example' in preview.inner_text()
        point('.letterText',.82,.62);wait(3.45)
        click('#dialog [data-action=close]')
        title('07   REVIEW','This reply withdraws a delay. Chaseboard keeps the original for manual review.')
        click(act('reply'))
        msg='The revised grading plan is delayed no longer.'
        page.locator('#replyText').fill(msg)
        click(act('analyze'))
        page.locator('.matchRow.review').wait_for()
        assert page.locator('[data-action=verifyReport]').count()==0
        wait(1.1)
        click('#openReview')
        page.locator('.reviewSource').wait_for()
        assert page.locator('.reviewSource').text_content()==msg
        assert page.locator('#dialog [data-action=receive]').count()==0
        wait(2.45)
        click('#dialog [data-action=backReply]')
        assert page.locator('#replyText').input_value()==msg
        title('07   REPLY','Avery now names three documents. I paste the new reply without item IDs.')
        page.locator('#replyText').fill('I’ve attached the revised grading plan. The servicing brief is delayed. I’ll send the fee proposal on Friday.')
        wait(2.25);click(act('analyze'));page.locator('.matchRow.reported_received').wait_for()
        assert page.locator('.matchRow').count()==3
        title('07   MATCH','Three suggestions. A reported delivery, a delay and a promise. No rows changed.')
        point('.matchRow.delayed',.85);wait(4.1)
        click('#dialog [data-action=verifyReport]')
        title('07   VERIFY','I simulate checking the file myself. Only the grading plan leaves the list.')
        wait(2.45);click('#verifiedFile');wait(.95);click('#dialog [data-action=receive]')
        page.get_by_text('OI-002 received').wait_for()
        assert '23 → 22' in page.locator('#composer').inner_text()
        wait(2.35)
        title('07   IMPACT','Three items still block the site plan, one from each person.')
        click('.afterReceipt [data-action=impact]');wait(2.4)
        assert '3 overdue' in page.locator('.depLead').inner_text()
        click('#dialog [data-action=close]');wait(.32)
        title('08   HOLD','Omar has no escalation contact. Drafting stops until a person supplies one.')
        choose('Omar Haddad');wait(.45)
        assert page.locator('[data-action=generate]').is_disabled()
        point('.note.warn',.76);wait(2.3)
        title('08   HOLD','Here I add a fictional contact. The hold lifts and the CC is visible for review.')
        write('#ccName','Kai Chen');write('#ccEmail','kai.chen@demo.example');click(act('resolve'))
        page.locator('.metadata').get_by_text('kai.chen@demo.example',exact=False).wait_for();wait(2.4)
        title('08   REPLY TEST','80 new synthetic replies. Four correct suggestions. 56 of 60 updates missed.')
        click('#nav [data-action=tab][data-value="0"]');click('.footline [data-action=evidence]')
        page.locator('.quality').first.wait_for()
        assert '56 of 60' in page.locator('.studyLimit').inner_text()
        assert '4 / 4' in page.locator('.quality').nth(1).inner_text()
        assert '24 / 80' in page.locator('.quality').first.inner_text()
        wait(6.25)
        click('#dialog [data-action=close]')
        title('09   EXPORT','Excel saves receipts, the contact and approval history. The reply queue stays local.')
        with page.expect_download() as dl:click('.topbar [data-action=export]')
        dl.value.save_as(out/'reviewed-register.xlsx')
        w=load_workbook(out/'reviewed-register.xlsx')
        assert 'Chaseboard review' in w.sheetnames
        assert any(r[0]=='OI-007' and r[11]=='Received' for r in w['Register'].values)
        assert any(r[0]=='Approved locally' and 'Thank you,' in str(r[10]) and r[13]=='sign-off' for r in w['Chaseboard review'].values)
        assert any(r[0]=='OI-002' and r[11]=='Received' for r in w['Register'].values)
        history = [r for r in w['Chaseboard review'].values if r[0]=='Received']
        assert len(history)==2 and any(r[3]=='OI-002' and 'operator attested' in r[8] for r in history)
        assert not any(msg in str(v) for row in w['Chaseboard review'].values for v in row)
        w.close();wait(2.1)
        upload(out/'reviewed-register.xlsx');wait(1.2)
        assert page.locator('.metric-value').nth(1).inner_text()=='22'
        assert page.locator("#rail [data-manual-count]").inner_text()=="0"
        title('09   REOPEN','Reimport clears the review queue. 22 items remain overdue. OI-007 stays received.')
        click('[data-action=tab][data-value="2"]');write('#search','OI-007')
        assert 'Received' in page.locator('#rows').inner_text()
        wait(2.35)
        click('[data-action=tab][data-value="0"]')
        title('LIMITS','Fictional data. Local prototype. No inbox access, attachment checks or sending.')
        page.mouse.move(1340,835,steps=18);wait(4.25)
        assert not errors,errors
    finally:
        session.send('Page.stopScreencast')
        (out/'timing.json').write_text(json.dumps(dict(frames=frames,marks=marks,waits=waits,duration=time.monotonic()-start,errors=errors),ensure_ascii=False))
        print('frames',len(frames),'elapsed',round(time.monotonic()-start,2),flush=True)
        page.screenshot(path=str(out/'last.png'))
        browser.close()
if __name__=='__main__':
    with (out/'app.log').open('w') as log:
        env=dict(os.environ,PATRY_AI_BACKEND='llama')
        proc=subprocess.Popen([sys.executable,'server.py','--port',port],cwd=ROOT,env=env,stdout=log,stderr=log)
        try:
            for _ in range(80):
                try: urllib.request.urlopen(url+'api/state',timeout=.5).close();break
                except OSError: time.sleep(.15)
            with sync_playwright() as p:record(p)
        finally:proc.terminate();proc.wait()
