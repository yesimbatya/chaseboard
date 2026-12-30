"""Reproduce the two independent guided browser trials. No test doubles."""
from pathlib import Path
import os, subprocess, sys, tempfile, time, urllib.request
here=Path(__file__).resolve().parent
root=here.parents[1]
work=Path(tempfile.mkdtemp(prefix='chaseboard-browser-'))
(work/'qa-blind').mkdir()
env=dict(os.environ,WORKBOOK=str(root/'data'/'sample.xlsx'),PATRY_AI_BACKEND='guided')
for script,port in [('check',8794),('edge',8795)]:
    with (work/(script+'.log')).open('w') as log:
        p=subprocess.Popen([sys.executable,'server.py','--port',str(port)],cwd=root,env=env,stdout=log,stderr=log)
        try:
            for _ in range(60):
                try:urllib.request.urlopen(f'http://127.0.0.1:{port}/api/state',timeout=.4).close();break
                except OSError:time.sleep(.12)
            subprocess.run([sys.executable,str(here/(script+'.py'))],check=True,cwd=work,env=env)
        finally:p.terminate();p.wait()
print('Evidence:',work)
