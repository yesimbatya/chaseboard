"""Private local review console. All emails are drafts; no SMTP or send endpoints."""
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from pathlib import Path
from urllib.parse import urlparse
from collections import deque
from copy import deepcopy
from io import BytesIO
import json, os, argparse, threading, hashlib, textwrap
import engine

ROOT=Path(__file__).resolve().parent
SAMPLE=ROOT/'data'/'sample.xlsx'
MAX_UPLOAD=8*1024*1024
STATE_LOCK=threading.RLock()
AI_LOCK=threading.Lock()
STATE=None
WORKBOOK=None
DRAFTS={}
SOURCE=''
REVISION=0
# The workbook keeps a complete session audit. Only the latest 100 short
# summaries are sent to the UI, and only one decision can be rolled back.
REVIEW_EVENTS=[]
HISTORY=deque(maxlen=100)
UNDO=None
UNDO_LABELS={
    '/api/correct':'Undo correction',
    '/api/receive':'Undo receipt', '/api/approve':'Undo approval',
    '/api/skip':'Undo skip', '/api/restore':'Undo restore',
    '/api/escalation':'Undo contact change', '/api/settings':'Undo interval change',
}
STATIC_FILES={
    '/':('index.html','text/html; charset=utf-8'),
    '/index.html':('index.html','text/html; charset=utf-8'),
    '/app.js':('app.js','text/javascript; charset=utf-8'),
    '/styles.css':('styles.css','text/css; charset=utf-8'),
    '/inter.woff2':('inter.woff2','font/woff2'),
}
for filename in ('buildings.svg', 'identity.svg', *(f'mini{i}.svg' for i in range(5))):
    STATIC_FILES['/'+filename]=(filename,'image/svg+xml')



def group_for(state,key):
    g=next((x for x in state.get('groups',[]) if x['key']==key),None)
    if g is None: raise ValueError('This draft group no longer exists. Refresh the queue.')
    return g

def fingerprint(state,group):
    rows=[i for i in state['items'] if i['id'] in group['items']]
    obj={k:group.get(k) for k in ('key','items','stage','email','cc','requesters','held','issues')}
    obj['source_rows']=rows; obj['today']=state['today']; obj['settings']=state['settings']
    return hashlib.sha256(json.dumps(obj,sort_keys=True,default=str).encode()).hexdigest()

def public_state():
    if STATE is None:
        return {'items':[],'groups':[],'today':None,'settings':{},'counts':{},'source':None,'loaded':False,'undo':None,'history':[],'model_status':model_status(),'revision':REVISION}
    out=deepcopy(STATE)
    out['revision']=REVISION
    out['undo']={'label':UNDO[0]} if UNDO else None
    out['history']=deepcopy(list(HISTORY))
    out['source']=SOURCE; out['loaded']=True; out['model_status']=model_status()
    for g in out['groups']:
        d=DRAFTS.get(g['key'])
        if d and d.get('fingerprint')==fingerprint(STATE,g):
            g['draft']={k:v for k,v in d.items() if k not in ('fingerprint','raw')}
            g['draft']['approved']=bool(g.get('approval'))
        else:
            g['draft']=None
    return out

def model_status():
    import ai
    backend=ai.selected_backend()
    if backend=='guided':
        return {'backend':'guided','model':'Guided AI','message':'Local text classification selects wording for each request.'}
    model_path=Path(os.getenv('PATRY_MODEL_PATH',str(ROOT.parent/'runtime'/'qwen.gguf')))
    if backend=='ollama' or (backend=='auto' and not model_path.exists()):
        return {'backend':'ollama','model':os.getenv('PATRY_OLLAMA_MODEL','qwen2.5:1.5b'),'message':'Local Ollama model is used on demand; no cloud calls.'}
    return {'backend':'local GGUF','model':'Qwen2.5-1.5B-Instruct','message':'Local model; no external AI calls.'}

def clear_stale():
    valid={g['key']:fingerprint(STATE,g) for g in STATE['groups']}
    for k in list(DRAFTS):
        if DRAFTS[k].get('fingerprint')!=valid.get(k): DRAFTS.pop(k,None)

def load_bytes(data,source):
    global STATE,WORKBOOK,SOURCE,DRAFTS,REVISION,UNDO
    if len(data)>MAX_UPLOAD: raise ValueError('Workbook exceeds 8 MiB. Use the provided spreadsheet or a small synthetic workbook.')
    new=engine.load_workbook(data)
    STATE=new; WORKBOOK=data; SOURCE=source; DRAFTS={}
    REVIEW_EVENTS.clear()
    HISTORY.clear()
    UNDO=None
    REVISION+=1
    return public_state()

def _review_row(group,decision=None):
    approval=group.get('approval')
    draft=DRAFTS.get(group['key']) or {}
    if draft.get('fingerprint')!=fingerprint(STATE,group): draft={}
    if not decision:
        decision=('Approved locally' if approval else 'Skipped' if group['skipped'] else
                  'Held' if group['held'] else 'Drafted' if draft else 'Ready to draft')
    reminders={i['id']:i['reminders'] for i in STATE['items']}
    review=draft.get("validation",{}).get("review") or {}
    changed=", ".join("sign-off" if k=="signoff" else k for k in review.get("changed",[]))
    origin=review.get("opening_source")
    if origin=="Generated":
        origin="Guided wording" if draft.get("draft_mode")=="guided" else "AI opening"
    return (decision,group['person'],group['stage'].title(),
            ', '.join(map(str,group['items'])),
            ', '.join(f"{item}: {reminders[item]}" for item in group['items']),
            (approval or draft).get('sender'),group['email'],group['cc'],
            ' · '.join(group['issues']) or ('Register matched · wording constrained' if review else ''),
            draft.get('subject'),(approval or {}).get('draft') or draft.get('body'),draft.get('model'),
            origin, (changed or 'None') if draft else None, draft.get('original_opening'))

def _remember(row, ids, detail):
    """Keep a lightweight activity feed alongside the Excel audit record."""
    event={'label':row[0], 'person':str(row[1] or ''),
           'ids':[str(item_id) for item_id in ids], 'detail':str(detail)}
    REVIEW_EVENTS.append(row)
    HISTORY.append(event)
    return event


def _review_input(params):
    """Share preconditions and text verification between preview and approval."""
    import ai
    key=params.get('key')
    group=group_for(STATE,key)
    draft=DRAFTS.get(key)
    if group.get('approval'):
        raise ValueError('This draft has already been approved.')
    if group.get('held') or group.get('skipped'):
        raise ValueError('Resolve this hold or restore the draft before reviewing it.')
    if not draft or draft.get('fingerprint')!=fingerprint(STATE,group):
        raise ValueError('Generate a fresh AI draft before approving.')
    if group.get('needs_sender_confirmation') and not params.get('sender'):
        raise ValueError('Select a requester before approval.')
    sender=params.get('sender') or group.get('suggested_sender')
    if sender!=draft.get('sender') or sender not in group.get('requesters',[]):
        raise ValueError('Requester changed. Regenerate the draft with your selected sender.')
    if draft.get('validation',{}).get('ok') is not True:
        raise ValueError('Original draft did not pass AI checks. Regenerate it.')
    body=params.get('body',draft['body'])
    if not isinstance(body,str) or len(body)>32767 or any(ord(ch)<32 and ch not in '\n\r\t' for ch in body):
        raise ValueError('Use plain draft text up to 32,767 characters.')
    # The browser can submit proposed text, never its own reference generation,
    # recipients, model output or verification result.
    if set(params) - {"key","sender","body","revision"}:
        raise ValueError("Only the sender and draft text can be submitted for review.")
    if not draft.get("raw"):
        raise ValueError("Missing original wording. Generate a fresh draft.")
    validation=ai.verify_draft(STATE,group,body,sender=sender,subject=draft["subject"],issued=draft["raw"])
    return sender,body,validation


def _with_interval(val):
    """Compute the actual policy change on an isolated state, including stale decisions."""
    if isinstance(val,bool) or not isinstance(val,int) or not 1<=val<=365:
        raise ValueError('Enter 1–365 reminder interval days.')
    if STATE['settings']['days_between_reminders']==val:
        return STATE
    return engine.recalculate({
        **STATE,
        'settings':{**STATE['settings'],'days_between_reminders':val},
        'approvals':{},'skips':{},
    })


def _preview_interval(val):
    candidate=_with_interval(val)
    changes=[{'id':old['id'],'person':old['person'],'before':old['stage'],'after':new['stage']}
             for old,new in zip(STATE['items'],candidate['items']) if old['stage']!=new['stage']]
    return {'counts':candidate['counts'],'changes':changes}


def _undo():
    """Keep the revision monotone and the audit trail intact across rollbacks."""
    global STATE,DRAFTS,REVISION,UNDO
    if UNDO is None:
        raise ValueError('There is no recent decision to undo.')
    label,STATE,DRAFTS,event=UNDO
    details={
        'Undo correction':'Restored the previous workbook fields and the affected review decisions.',
        'Undo receipt':'Item reopened. The previous review state was restored.',
        'Undo approval':'Approval removed. The previous draft was restored.',
        'Undo skip':'The group was returned to its previous review state.',
        'Undo restore':'The group was skipped again.',
        'Undo contact change':'The previous escalation contact and hold were restored.',
        'Undo interval change':f"Restored a {STATE['settings']['days_between_reminders']}-day interval and prior decisions.",
    }
    detail=details[label]
    _remember((label,event['person'],None,', '.join(map(str,event['ids'])),None,None,None,None,detail),
              event['ids'],detail)
    UNDO=None
    REVISION+=1


def _decision(path,params):
    """Commit exactly one decision under STATE_LOCK, after all checks pass.

    The engine returns new states. Preserve the prior state by reference and
    copy only the draft map. Updated draft values are replaced, not mutated.
    """
    global STATE,DRAFTS,REVISION,UNDO
    previous=STATE
    prior_drafts=DRAFTS
    drafts=dict(DRAFTS)
    key=params.get('key')
    row=None
    decision=None
    if path=='/api/approve':
        sender,body,validation=_review_input(params)
        if not validation.get('ok'):
            raise ValueError('Draft review stopped: '+'; '.join(validation.get('errors',[])[:5]))
        candidate=engine.approve_group(STATE,key,sender,draft=body)
        drafts[key]=dict(drafts[key],body=body,validation=validation,approved=True)
        fields=", ".join("sign-off" if k=="signoff" else k for k in validation["review"]["changed"])
        detail=f'From {sender}. ' + (f'Manager edited {fields}. ' if fields else '') + 'No email sent.' 
    elif path=='/api/skip':
        group=group_for(STATE,key)
        if group.get('approval'): raise ValueError('This draft has already been approved.')
        if group.get('skipped'): return
        candidate=engine.skip_group(STATE,key)
        drafts.pop(key,None)
        detail='Set aside for this review session.'
    elif path=='/api/restore':
        if not group_for(STATE,key)['skipped']:
            raise ValueError('This group is not skipped.')
        candidate=engine.recalculate({**STATE,'skips':{k:v for k,v in STATE['skips'].items() if k!=key}})
        decision='Restored'
        detail='Returned to the review queue.'
    elif path=='/api/receive':
        via_reply = params.get("via") == "reply"
        if params.get("via", "manual") not in ("manual", "reply"):
            raise ValueError("Unknown receipt source.")
        if via_reply and (params.get("attested") is not True or type(params.get("revision")) is not int):
            raise ValueError("Confirm your own file check against the current register.")
        method = "Reply · operator attested" if via_reply else "Manual entry"
        candidate=engine.mark_received(STATE,params.get('id'))
        i=next(i for i in candidate['items'] if engine.norm(i['id'])==engine.norm(params.get('id')))
        row=('Received',i['person'],'Received',str(i['id']),i['reminders'],i['requester'],
             i['email'],None,str(i['received']) + " · " + method,i['project'],i['item'])
        ids=[i['id']]
        detail=f"{method} · {i['project']} · {i['item']}"
    elif path=='/api/correct':
        fields={k:v for k,v in params.items() if k not in ('id','revision')}
        candidate,person,ids,detail=engine.correct_source(STATE,params.get('id'),fields)
        row=('Corrected',person,None,', '.join(map(str,ids)),None,None,
             engine.clean(fields.get('email')),None,detail)
    elif path=='/api/settings':
        val=params.get('days_between')
        candidate=_with_interval(val)
        if candidate is STATE: return
        old=STATE['settings']['days_between_reminders']
        drafts.clear()
        detail=f'{old} to {val} days. Review decisions cleared.'
        row=('Interval changed',None,None,None,None,None,None,None,detail)
        ids=[]
    elif path=='/api/escalation':
        candidate=engine.set_escalation_contact(STATE,key,params.get('name'),params.get('email'))
        decision='CC updated'
        detail=f"{params['name'].strip()} · {params['email']}"
    else:
        raise ValueError('Unknown decision.')
    STATE,DRAFTS=candidate,drafts
    clear_stale()
    if row is None:
        group=group_for(STATE,key)
        ids=group['items']
        row=_review_row(group,decision)
    event=_remember(row,ids,detail)
    UNDO=(UNDO_LABELS[path],previous,prior_drafts,event)
    REVISION+=1


def _write_cell(ws,row,column,value):
    # A literal beginning with "=" must never become an Excel formula.
    cell=ws.cell(row,column)
    cell.value=value
    if isinstance(value,str): cell.data_type='s'
    return cell

def _review_sheet(w):
    """A point-in-time PM handoff. Reimport never revives a past approval."""
    from openpyxl.styles import Alignment,Font,PatternFill
    from openpyxl.utils import get_column_letter
    for old in list(w):
        if old.title.startswith('Chaseboard review') and str(old['A1'].value).startswith('Chaseboard review   |'):
            old.title='Previous review'
            old['A3']='Historical queue · see Chaseboard review for the current session'
    ws=w.create_sheet('Chaseboard review')
    ws.sheet_view.showGridLines=False
    ws.freeze_panes='C5'
    widths=(23,24,16,26,29,23,38,38,36,34,84,31,24,24,55)
    for col,width in enumerate(widths,1): ws.column_dimensions[get_column_letter(col)].width=width
    def heading(row,text,dark=True):
        ws.merge_cells(start_row=row,start_column=1,end_row=row,end_column=len(widths))
        cell=_write_cell(ws,row,1,text)
        cell.font=Font(name='Calibri',size=14 if dark else 11,bold=dark,color='FFFFFF' if dark else '163947')
        cell.fill=PatternFill('solid',fgColor='164653' if dark else 'E2F2EE')
        cell.alignment=Alignment(vertical='center',indent=1)
        ws.row_dimensions[row].height=30 if dark else 24
    def record(row,values,header=False):
        height=1
        for col,value in enumerate(values,1):
            cell=_write_cell(ws,row,col,value)
            cell.font=Font(name='Calibri',size=11,bold=header or col==1,color='FFFFFF' if header else '163947')
            cell.fill=PatternFill('solid',fgColor='246B70' if header else 'EFF6F6' if row%2 else 'FFFFFF')
            cell.alignment=Alignment(vertical='top',wrap_text=True)
            height=max(height,sum(max(1,len(textwrap.wrap(part,width=widths[col-1]-4))) for part in str(value).splitlines()))
        ws.row_dimensions[row].height=min(400,max(25,16*height+6))
    headers=('Decision','Person','Stage','Item IDs','Reminders sent by item','Sender','To','CC',
             'Checks or issues','Subject','Draft text','Drafting model','Opening source','Manager edits','Original opening')
    heading(1,f"Chaseboard review   |   {STATE['today']}   |   Drafts only. No email sent.")
    heading(2,"Snapshot only. Approval does not change reminder counts. Reimport starts a fresh review.",False)
    heading(3,"Current queue")
    record(4,headers,True)
    row=5
    for group in STATE['groups']:
        record(row,_review_row(group))
        row+=1
    if row>5: ws.auto_filter.ref=f'A4:O{row-1}'
    if REVIEW_EVENTS:
        heading(row+1,"Session history   |   Earlier decisions may have been superseded")
        record(row+2,headers,True)
        for number,values in enumerate(REVIEW_EVENTS,row+3):
            record(number,values)

def export():
    from openpyxl import load_workbook
    from datetime import date
    from settings_export import write_settings
    if not WORKBOOK: raise ValueError('Load a workbook first.')
    w=load_workbook(BytesIO(WORKBOOK),keep_links=False); ws=w['Register']
    headers={str(c.value).strip():c.column for c in ws[1]}
    for i in STATE['items']:
        row=i.get('row')
        if not row: continue
        for key,heading in [('status','Status'),('received','Date received')]:
            value=i.get(key)
            if key=='received' and value:
                try: value=date.fromisoformat(value)
                except ValueError: continue
            if heading in headers and value is not None and ws.cell(row,headers[heading]).value!=value:
                _write_cell(ws,row,headers[heading],value)
    contacts=w['Contacts']
    contact_cols={str(c.value).strip():c.column for c in contacts[1]}
    for sheet,changes in STATE.get('source_edits',{}).items():
        columns=headers if sheet=='Register' else contact_cols
        for row,fields in changes.items():
            for field,value in fields.items():
                heading={'email':'Email','due':'Date due','requested':'Date requested'}[field]
                if field in ('due','requested'):
                    value=date.fromisoformat(value)
                cell=_write_cell(w[sheet],int(row),columns[heading],value)
                if field in ('due','requested'):
                    cell.number_format='yyyy-mm-dd'
    override_keys={engine.norm(k) for k in STATE['escalation_overrides']}
    for c in STATE['contacts']:
        if engine.norm(c['person']) not in override_keys: continue
        _write_cell(contacts,c['row'],contact_cols['Escalation contact'],c['escalation_contact'])
        _write_cell(contacts,c['row'],contact_cols['Escalation email'],c['escalation_email'])
    write_settings(w['Settings'], STATE['settings'])
    _review_sheet(w)
    out=BytesIO(); w.save(out); return out.getvalue()

class Handler(BaseHTTPRequestHandler):
    server_version='ChaserLocal/1.0'
    def log_message(self,fmt,*args):
        # No names or draft payloads are written to access logs.
        print('[local]',self.command,urlparse(self.path).path,flush=True)
    def reply(self,data,status=200,typ='application/json; charset=utf-8',headers=None):
        if isinstance(data,dict): data=json.dumps(data,ensure_ascii=False).encode('utf-8')
        elif isinstance(data,str): data=data.encode('utf-8')
        self.send_response(status); self.send_header('Content-Type',typ); self.send_header('Content-Length',str(len(data)))
        self.send_header('Cache-Control','no-store'); self.send_header('X-Content-Type-Options','nosniff'); self.send_header('Referrer-Policy','no-referrer')
        self.send_header('Content-Security-Policy',"default-src 'self'; script-src 'self'; font-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'")
        for k,v in (headers or {}).items(): self.send_header(k,v)
        self.end_headers(); self.wfile.write(data)
    def error(self,e,status=400): self.reply({'error':str(e)},status)
    def check_revision(self,params):
        if 'revision' in params and params['revision']!=REVISION:
            raise ValueError('This view is stale. Refresh the page and review the current register.')
    def do_GET(self):
        path=urlparse(self.path).path
        if path in STATIC_FILES:
            filename,mime=STATIC_FILES[path]
            try: self.reply((ROOT/'static'/filename).read_bytes(),typ=mime)
            except FileNotFoundError: self.error('Frontend not available',404)
        elif path=='/api/state':
            with STATE_LOCK: self.reply(public_state())
        elif path=='/api/evaluate':
            import benchmark, replay_holdout
            try:
                self.reply(dict(benchmark.evaluate(), comments=replay_holdout.evaluate(), floor_plan=replay_holdout.evaluate(prior=True)))
            except (ValueError, OSError) as error:
                self.error("Benchmark unavailable. " + str(error))
        elif path=='/api/export':
            try:
                with STATE_LOCK: data=export()
                self.reply(data,typ='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',headers={'Content-Disposition':'attachment; filename="reviewed-register.xlsx"'})
            except Exception as e: self.error(e)
        else: self.error('Not found',404)
    def do_POST(self):
        global REVISION,UNDO
        try:
            # Restrict cross-origin browser writes to this local server.
            origin=self.headers.get('Origin')
            if origin and urlparse(origin).netloc!=self.headers.get('Host'): return self.error('Cross-origin request blocked',403)
            path=urlparse(self.path).path
            n=int(self.headers.get('Content-Length','0'))
            if n<0 or n>MAX_UPLOAD: return self.error('Payload too large',413)
            raw=self.rfile.read(n)
            content=self.headers.get('Content-Type','')
            params=json.loads(raw or b'{}') if 'json' in content else {}
            if not isinstance(params,dict): raise ValueError('Expected an object with request fields.')
            if path=='/api/load':
                if self.headers.get('X-Register-Revision'):
                    params['revision']=int(self.headers['X-Register-Revision'])
                with STATE_LOCK:
                    self.check_revision(params)
                    data=SAMPLE.read_bytes() if params.get('sample') else raw
                    return self.reply(load_bytes(data,'Official example workbook' if params.get('sample') else 'Imported synthetic workbook'))
            if STATE is None: return self.error('Load the workbook first')
            if path=='/api/generate':
                # Snapshot while reading then release state lock during CPU inference.
                import ai
                key=params.get('key')
                with STATE_LOCK:
                    self.check_revision(params)
                    version=REVISION
                    g=deepcopy(group_for(STATE,key)); snapshot=deepcopy(STATE); fp=fingerprint(STATE,g)
                    if g['held']: raise ValueError('Draft held: '+'; '.join(g['issues']))
                    if g.get('skipped'): raise ValueError('Group skipped; restore it first.')
                    if g.get('approval'): raise ValueError('This draft has already been approved.')
                    if g.get('needs_sender_confirmation') and not params.get('sender'):
                        raise ValueError('Select a requester before generating this combined draft.')
                    sender=params.get('sender') or g.get('suggested_sender')
                    if sender not in g.get('requesters',[]): raise ValueError('Choose a recorded requester.')
                with AI_LOCK:
                    with STATE_LOCK:
                        if REVISION!=version: raise ValueError('Register changed while waiting. Review the current queue.')
                    draft=ai.generate(snapshot,g,sender)
                with STATE_LOCK:
                    latest=group_for(STATE,key)
                    if REVISION!=version or fingerprint(STATE,latest)!=fp:
                        raise ValueError('Register changed while generating. Review the current queue.')
                    # Generating replaces draft text. Never silently discard that text on undo.
                    UNDO=None
                    DRAFTS[key]=dict(draft,fingerprint=fp,sender=sender)
                    _remember(_review_row(latest,'Drafted'),latest['items'],
                              f"{latest['stage'].title()} draft prepared for {sender}.")
                    REVISION+=1
                    return self.reply({'state':public_state(),'draft':{k:v for k,v in draft.items() if k!='raw'}})
            with STATE_LOCK:
                # Never substitute a stored draft for text a caller did not submit.
                if path in ('/api/check', '/api/approve'):
                    if type(params.get('revision')) is not int or not isinstance(params.get('body'), str) or not all(
                        isinstance(params.get(k), str) and params[k].strip()
                        for k in ('key', 'sender')
                    ):
                        raise ValueError("Review requires the current revision, recipient, requester and exact draft text.")
                self.check_revision(params)
                if path=='/api/reply':
                    import replies
                    g=group_for(STATE,params.get('key'))
                    rows=[i for i in STATE['items'] if engine.norm(i.get('person'))==engine.norm(g['person']) and engine.norm(i.get('status'))=='open']
                    text = params.get("text")
                    if not isinstance(text, str):
                        raise ValueError("Paste a text reply.")
                    result = replies.triage(text, rows, {i.get('project') for i in STATE['items']})
                    only = result['parts'][0] if len(result['parts']) == 1 else None
                    return self.reply(dict(result, evidence=text, model=replies.MODEL,
                        status=only['intent'] if only else 'review', item_id=only['id'] if only else None,
                        reason=only['reason'] if only else 'Read the individual statements.'))
                if path=='/api/check':
                    _,_,validation=_review_input(params)
                    return self.reply({'validation':validation})
                if path=='/api/preview-interval':
                    return self.reply(_preview_interval(params.get('days_between')))
                if path=='/api/undo':
                    _undo()
                elif path in UNDO_LABELS:
                    _decision(path,params)
                else:
                    return self.error('Not found',404)
                return self.reply({'state':public_state()})
        except (ValueError,KeyError,TypeError,OSError,RuntimeError) as e: self.error(e)
        except Exception as e: self.error(f'Operation failed: {type(e).__name__}: {str(e)[:300]}',500)

def main():
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('--port',type=int,default=8765); p.add_argument('--host',default='127.0.0.1',choices=['127.0.0.1','localhost']); p.add_argument('--open',action='store_true'); args=p.parse_args()
    s=ThreadingHTTPServer((args.host,args.port),Handler)
    print(f'Open http://{args.host}:{args.port} — local prototype, no real email.',flush=True)
    if args.open and os.getenv("PATRY_NO_BROWSER")!="1":
        import webbrowser
        threading.Timer(.3,lambda:webbrowser.open(f"http://{args.host}:{args.port}")).start()
    try: s.serve_forever()
    except KeyboardInterrupt: s.server_close()
if __name__=='__main__': main()
