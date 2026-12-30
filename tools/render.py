"""Turn the live frame sequence into a silent, captioned screencast. Requires FFmpeg with libass."""
from pathlib import Path
import sys, json, subprocess, textwrap
folder=Path(sys.argv[1]).resolve()
dest=Path(sys.argv[2]).resolve()
meta=json.loads((folder/'timing.json').read_text())
frames,marks,duration=meta['frames'],meta['marks'],meta['duration']
assert not meta['errors'] and frames and marks[-1][1]=='LIMITS'
# Only compress measured waits for the draft editor following generation.
cuts=[(a,b) for a,b in meta['waits'] if b-a>3.8]
def screen_time(t):
    return t-sum(max(0,min(t,b)-a)*(1-2.8/(b-a)) for a,b in cuts)
frames=[[screen_time(t),name] for t,name in frames]
marks=[[screen_time(t),label,caption] for t,label,caption in marks]
duration=screen_time(duration)
(folder/"chapters.json").write_text(json.dumps(dict(duration=duration,marks=marks),indent=2))
print("Screen time",duration,"s. Shortened waits",cuts,flush=True)
assert duration<179 and duration>60
def clock(t):
    n=round(t*100)
    return f'{n//360000}:{n//6000%60:02}:{n//100%60:02}.{n%100:02}'
def line(f,a,b,kind,text):
    f.write(f'Dialogue: 0,{clock(a)},{clock(b)},{kind},,0,0,0,,{text}\n')
with (folder/'captions.ass').open('w') as f:
    f.write("""[Script Info]
ScriptType: v4.00+
PlayResX: 1440
PlayResY: 1000
WrapStyle: 2
ScaledBorderAndShadow: yes
[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Label,Inter,22,&H00FFCAAC,&H00FFFFFF,&H00000000,&H00000000,-1,0,0,0,100,100,1,0,1,0,0,4,0,0,0,1
Style: Body,Inter,27,&H00FFFFFF,&H00FFFFFF,&H00000000,&H00000000,0,0,0,0,100,100,0,0,1,0,0,4,0,0,0,1
[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
""")
    for idx,(start,label,caption) in enumerate(marks):
        end=marks[idx+1][0] if idx+1<len(marks) else duration
        shortened=any(start<screen_time(a)<end for a,b in cuts)
        line(f,start,end,'Label',(r'{\pos(48,938)}' if shortened else r'{\pos(48,950)}')+label)
        if shortened: line(f,start,end,'Body',r'{\pos(48,965)\fs17}AI wait shortened')
        body=caption if len(caption)<=84 else r'\N'.join(textwrap.wrap(caption,width=64))
        line(f,start,end,'Body',r'{\pos(251,950)}'+body)
with (folder/'frames.ffconcat').open('w') as f:
    f.write('ffconcat version 1.0\n')
    frames[0][0]=0
    # Keep one source image per output tick. This prevents the encoder
    # from spacing simultaneous frames apart and drifting from the captions.
    ticks={round(t*25):name for t,name in frames if round(t*25)<round(duration*25)}
    frames=[(k/25,ticks[k]) for k in sorted(ticks)]
    duration=round(duration*25)/25
    for i,(t,filename) in enumerate(frames):
        stop=frames[i+1][0] if i+1<len(frames) else duration
        f.write(f'file {filename}\nduration {stop-t:.6f}\n')
    f.write('file '+frames[-1][1]+'\n')
subprocess.run(['ffmpeg','-nostdin','-v','error','-y','-f','concat','-i','frames.ffconcat','-an','-vf',
                'fps=25,scale=1440:900:out_range=tv,format=yuv420p,pad=1440:1000:0:0:color=0x17203B,ass=captions.ass',
                '-t',str(duration),'-c:v','libx264','-threads','5','-crf','16','-preset','veryfast','-movflags','+faststart',str(dest)],check=True,cwd=folder)
