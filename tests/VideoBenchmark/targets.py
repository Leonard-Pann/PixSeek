"""AV1 NVENC calibration ladder. Inputs are never changed. Run from repository root."""
import csv
import json
import math
import shutil
import sys
import traceback
from statistics import mean

from lab import DATA, OUT, aligned, measure, packets, probe, run, save
from prepare import digest

WORK = OUT.parent / 'VideoTargets'
DEST = DATA / 'result'
TARGETS = list(range(76,100,2))


def score(seq):
    m = mean(seq)
    p = sorted(seq)[math.ceil(len(seq)/10)-1]
    return dict(M=m,P10=p,S=.75*m+.25*p)


def choose(samples):
    # Ordered one-to-one matching, prioritising the number of valid targets.
    dp = [(0,0,[])] + [(j,0,[None]*j) for j in range(1,13)]
    for r in sorted(samples,key=lambda r:r['S']):
        for j in range(12,0,-1):
            delta = abs(TARGETS[j-1]-r['S'])
            if delta>1.5:
                continue
            missing,cost,items = dp[j-1]
            if (missing,cost+delta**2)<dp[j][:2]:
                dp[j] = missing,cost+delta**2,items+[r]
        for j in range(1,13):
            missing,cost,items = dp[j-1]
            if (missing+1,cost)<dp[j][:2]:
                dp[j] = missing+1,cost,items+[None]
    return dp[-1][-1]


def predict(samples,target):
    # Local interpolation using measured scores. Never estimate the delivered score.
    if not samples:
        return 80
    available = set(range(1,256))-{r['qp'] for r in samples}
    above = [r for r in samples if r['S']>=target]
    below = [r for r in samples if r['S']<target]
    if above and below:
        a = min(above,key=lambda r:r['S'])
        b = max(below,key=lambda r:r['S'])
        estimate = a['qp']+(target-a['S'])*(b['qp']-a['qp'])/(b['S']-a['S'])
    else:
        a = min(samples,key=lambda r:abs(r['S']-target))
        others = [r for r in samples if abs(r['S']-a['S'])>.5]
        slope = 4
        if others:
            b = min(others,key=lambda r:abs(r['qp']-a['qp']))
            slope = max(1,min(9,(b['qp']-a['qp'])/(a['S']-b['S'])))
        estimate = a['qp']+(a['S']-target)*slope
    return min(available,key=lambda q:abs(q-estimate))


def encode(src,row,scratch,q,ten,extra=()):
    fps = row['fps']
    path = scratch/f'qp{q}.mkv'
    pix = 'p010le' if ten else 'yuv420p'
    args = ['-fflags','+genpts','-i',src,'-map','0:v:0','-map','0:a?','-fps_mode:v','passthrough',
            '-c:v','av1_nvenc','-gpu','0','-preset','p4','-tune','hq','-rc','constqp','-qp',q,
            '-pix_fmt',pix,'-g',4*fps,*extra,'-c:a','copy',path]
    elapsed,_ = run(*args)
    v = probe(path)
    streams = v['streams']
    video = streams[0]
    got = packets(path)
    if (video['codec_name']!='av1' or video['width']!=row['w'] or video['height']!=row['h']
            or len(got)!=row['frames'] or len(streams)!=1+row['audio']
            or abs(float(v['format']['duration'])-row['duration'])>.25):
        raise ValueError(f'format or duration mismatch {path.name} {len(got)} {v["format"]["duration"]}')
    aligned(got,fps,row['gap'])
    seconds,seq = measure(row,path,src,scratch,len(got))
    result = dict(source=src.name,sha256_source=row['sha256'],qp=q,**score(seq),
                  frames=len(seq),pix=video['pix_fmt'],fps=fps,bytes=path.stat().st_size,
                  encode_s=elapsed,vmaf_s=seconds,sha256=digest(path),extra=list(extra))
    save(scratch/f'qp{q}.json',dict(result,scores=seq))
    return result


def ladder(i,refine=False):
    row = json.loads((OUT/f'input-{i:02}.json').read_bytes())
    src = DATA/row['file']
    if digest(src)!=row['sha256']:
        raise ValueError(f'Unexpected source {src}')
    work = WORK/src.stem
    work.mkdir(parents=True,exist_ok=True)
    pk = packets(src)
    row['gap'] = int((pk[1][0]-pk[0][0])*row['fps']>1.5)
    row['frames'] = len(pk)
    aligned(pk,row['fps'],row['gap'])
    samples = []
    for path in [*work.glob('qp*.json'),*(WORK/'ceiling'/src.stem).glob('qp*.json')]:
        if path.with_suffix('.mkv').exists():
            r = json.loads(path.read_bytes())
            r.pop('scores')
            if not any(s['qp']==r['qp'] for s in samples):
                samples.append(r)
    attempted = {}
    for _ in range(34):
        match = choose(samples)
        missing = [t for t,r in zip(TARGETS,match) if not r]
        if refine and (not missing or (missing==[98] and min(s['qp'] for s in samples)==1)):
            eligible = [(abs(t-r['S']),t) for t,r in zip(TARGETS,match)
                        if r and abs(t-r['S'])>.45 and attempted.get(t,0)<2
                        and not (t>max(s['S'] for s in samples) and min(s['qp'] for s in samples)==1)]
            if not eligible:
                break
            _,t = max(eligible)
            attempted[t] = attempted.get(t,0)+1
            q = predict(samples,t)
            r = encode(src,row,work,q,True)
            samples.append(r)
            print('refine',src.name,t,q,round(r['S'],3),flush=True)
            continue
        if not missing:
            break
        # Probe both ends first, then fill the largest remaining holes.
        if len(samples)==0:
            t = 88
        elif len(samples)==1:
            t = 76 if samples[0]['S']>88 else 98
        else:
            t = max(missing,key=lambda x:min(abs(x-r['S']) for r in samples))
        q = predict(samples,t)
        if samples and min(abs(r['S']-t) for r in samples)>1.5 and (
                (min(r['qp'] for r in samples)==1 and max(r['S'] for r in samples)<t) or
                (max(r['qp'] for r in samples)==255 and min(r['S'] for r in samples)>t)):
            rest = [x for x in missing if x!=t and not (
                min(r['qp'] for r in samples)==1 and max(r['S'] for r in samples)<x-1.5)]
            if not rest:
                break
            q = predict(samples,max(rest,key=lambda x:min(abs(x-r['S']) for r in samples)))
        r = encode(src,row,work,q,True)
        samples.append(r)
        print(src.name,len(samples),'qp',q,'S',round(r['S'],3),flush=True)
    match = choose(samples)
    if not match[-1] and all(match[:-1]):
        best = max(samples,key=lambda r:r['S'])
        rest = choose([r for r in samples if r['S']<best['S']])
        if all(rest[:-1]):
            match = rest[:-1]+[best]
    folder = DEST/src.stem
    folder.mkdir(parents=True,exist_ok=True)
    old = work/'results.json'
    previous = {r['target']:r['sha256'] for r in json.loads(old.read_bytes())} if old.exists() else {}
    rows = []
    for t,r in zip(TARGETS,match):
        if not r:
            print('MISSING',i,t,flush=True)
            continue
        suffix = '_HORS_CIBLE' if abs(r['S']-t)>1.5 else ''
        path = folder/f'{src.stem}_S{t}{suffix}.mkv'
        candidate = work/f"qp{r['qp']}.mkv"
        if not candidate.exists():
            candidate = WORK/'ceiling'/src.stem/candidate.name
        if path.exists():
            current = digest(path)
            if current!=r['sha256'] and current!=previous.get(t):
                raise FileExistsError(path)
            if current!=r['sha256']:
                tmp = path.with_suffix('.partial')
                shutil.copyfile(candidate,tmp)
                tmp.replace(path)
        else:
            shutil.copyfile(candidate,path)
        rows.append(dict(file=path.relative_to(DEST).as_posix(),target=t,error=r['S']-t,**r))
    save(work/'results.json',rows)
    print('DONE',i,len(rows),flush=True)


def report():
    rows = [r for p in sorted(WORK.glob('??/results.json')) for r in json.loads(p.read_bytes())]
    if rows:
        with (DEST/'scores.csv').open('w',encoding='utf-8-sig',newline='') as f:
            writer = csv.DictWriter(f,fieldnames=rows[0],delimiter=';')
            writer.writeheader()
            writer.writerows(rows)
    print('TOTAL',len(rows),flush=True)


if __name__=='__main__':
    for i in ([int(a) for a in sys.argv[1:] if a!='--refine'] or range(1,16)):
        try:
            ladder(i,'--refine' in sys.argv)
            report()
        except Exception:
            traceback.print_exc()
