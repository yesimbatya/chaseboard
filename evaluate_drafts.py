"""Run the selected writer on every routable group, including mixed-stage groups."""
import json
from pathlib import Path
import ai,engine
def evaluate():
    state=engine.load_workbook((Path(__file__).parent/'data'/'sample.xlsx').read_bytes())
    for group in state['groups']:
        if group['held']:continue
        try:
            # Explicit reviewer choice for a repeatable test, not an auto-approval.
            draft=ai.generate(state,group,group['requesters'][0])
            yield {k:draft[k] for k in ('subject','body','model','focus','retry_count','rejected_attempts')} | dict(recipient=group['person'],checks_ok=draft['validation']['ok'])
        except Exception as e:yield dict(recipient=group['person'],checks_ok=False,error=str(e))
if __name__=='__main__':
    for result in evaluate(): print(json.dumps(result,ensure_ascii=False),flush=True)
