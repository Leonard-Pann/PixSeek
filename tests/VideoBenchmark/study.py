"""Targeted physical sweeps and cache-only policy replays. No score interpolation."""
import json
import math
import tempfile
from pathlib import Path
from statistics import mean

from bench import execute, load_row, refresh
from lab import CONFIG, OUT, Experiment, save
from search import policy, geometry, optimize

ANCHORS = (6, 2, 9)


def profiles(enc):
    base = CONFIG[enc][-1].split('/')
    if enc.endswith('nvenc'):
        choices = [('p2','p4','p5','p6'), (0,8,16), (0,1), (0,1), (0,1,2)]
    elif enc=='libx265':
        choices = [('ultrafast','superfast','veryfast','faster','fast'),(2,4,6,8)]
    else:
        choices = [('realtime',), (5,6,7,8), (2,4,6,8),(0,1),(0,1,2),(0,8,16,25)]
    yield '/'.join(base),4
    for j,values in enumerate(choices):
        for v in values:
            if str(v)!=base[j]:
                yield '/'.join(base[:j]+[str(v)]+base[j+1:]),4
    if enc=='libvpx-vp9':
        for speed in (3,4,5):
            yield '/'.join(['good',str(speed)]+base[2:]),4
    else:
        if enc.endswith('nvenc'):
            yield 'p5/16/1/1/2',4
    for gop in (2,8):
        yield '/'.join(base),gop


def qgrid(enc, mode):
    qs,lo,hi,step,_ = CONFIG[enc]
    return sorted({min(hi,max(lo,math.floor(qs[mode]+j*step/2+.5))) for j in range(-4,5)})


def screen(ids=ANCHORS):
    out = OUT/'screen'
    out.mkdir(exist_ok=True)
    for i in ids:
        row = load_row(i)
        geo = dict(n=2,length=.5)
        with tempfile.TemporaryDirectory(dir=OUT) as directory:
            x = Experiment(row,Path(directory))
            extract = x.extract(geo)
            tasks = []
            for enc,(qs,_,_,_,profile) in CONFIG.items():
                tasks.extend((enc,profile,q,4) for q in sorted(set().union(*(qgrid(enc,m) for m in range(3)))))
            for enc,(qs,_,_,_,profile) in CONFIG.items():
                tasks.extend((enc,p,qs[1],g) for p,g in profiles(enc) if (p,g)!=(profile,4))
            for j,(enc,p,q,g) in enumerate(tasks):
                path = out/f"{i:02}-{enc}-{p.replace('/','_')}-{q}-{g}.json"
                if path.exists():
                    continue
                r = dict(id=i,sha256=row['sha256'],enc=enc,profile=p,gop=g,q=q,geometry=geo,
                         detect=x.detect,extract=extract,sample_s=x.window[1]*geo['n']/row['fps'])
                try:
                    r.update(x.trial(enc,p,q,g))
                except Exception as e:
                    r['error'] = str(e)
                save(path,r)
                print('screen',path.stem,r.get('score',r.get('error')),flush=True)
                if j%15==0:
                    refresh()
        refresh()


def alternatives(row,enc,mode):
    p = policy(row,enc,mode)
    for key,values in dict(
            q0=qgrid(enc,mode),step=sorted({math.floor(p['step']*x+.5) for x in (.5,1,1.5)}),
            base=(5,10,15),speed=(.25,.5,1,1.5,2,3,4,6,8),reserve=(.05,.15,.25),
            limit=range(2,7),tol=(0,.25,.5,1),marginal=(0,.005,.01,.02),
            weight=(.5,.7,.9,1),percentile=(5,10,20),stride=(1,2,3),
            target=range(p['target']-2,p['target']+3),floor=range(p['floor']-2,p['floor']+3)
    ).items():
        for value in values:
            yield key,value,dict(p,**{key:value})


def replay(row, r, p):
    cache = {t['q']:t for t in r['raw']}
    return optimize(row,r['enc'],p,r['detect']+r['extract'],r['sample_s'],cache.get)


def sampling():
    designs = [('N'+str(n),dict(n=n,length=1)) for n in range(1,17)]
    designs += [('L'+str(l),dict(n=4,length=l)) for l in (.5,1.5,2,3)]
    designs += [('avant'+str(t),dict(n=4,length=1,before=t)) for t in (0,1,2)]
    designs += [('apres'+str(t),dict(n=4,length=1,after=t)) for t in (0,.5)]
    designs += [('difficile',dict(n=4,length=1,hard=True))]
    for enc in CONFIG:
        for i in (6,2):
            for name,geo in designs:
                execute(i,enc,1,'sample-'+name,geo=geo,audit=(i==6 and name in ('N1','N4','N8','difficile')))
                refresh()
        for i in (6,41,51):
            for extra in range(4):
                execute(i,enc,0,f'plus-{extra}',geo=geometry(load_row(i),0,extra=extra))
                refresh()
            for scale in (.75,1,1.5):
                execute(i,enc,1,f'scale-{scale}',geo=geometry(load_row(i),1,scale=scale))
                refresh()


def shortlist(enc, mode, screens):
    # Choose the closest admissible score on each anchor, otherwise highest margin.
    from lab import TARGET, FLOOR
    qs,lo,hi,step,profile = CONFIG[enc]
    picks = []
    for i in ANCHORS:
        matches = [t for t in screens if t['id']==i and t['enc']==enc and t['profile']==profile
                   and t['gop']==4 and t['q'] in qgrid(enc,mode) and 'score' in t]
        if not matches:
            continue
        def rank(t):
            m = min(t['score']-TARGET[mode],t['low']-FLOOR[mode])
            return (0,t['bytes'],-m) if m>=0 else (1,-m,t['bytes'])
        picks.append(min(matches,key=rank)['q'])
    if len(picks)<3:
        raise ValueError(f'not enough calibration data for {enc}')
    return sorted(picks)[1]


def candidates(row, enc, mode, q):
    p = policy(row,enc,mode)
    for j,mult in enumerate((.5,1,1.5)):
        yield 'step'+str(j),dict(p,q0=q,step=math.floor(p['step']*mult+.5))
    yield 'rapide',dict(p,q0=q,limit=3,tol=1,base=5,reserve=.05,speed=p['speed']*2)
    yield 'precis',dict(p,q0=q,limit=6,tol=.25,base=15,reserve=.25,speed=p['speed']/2)
    yield 'profil',dict(p,q0=q)


def challenger(enc,screens):
    """Nominate a non-default profile at common q. Full runs decide on saved bytes."""
    qs,_,_,_,default = CONFIG[enc]
    points = {(t['profile'],t['id']):t for t in screens
              if t['enc']==enc and t['gop']==4 and t['q']==qs[1] and 'score' in t}
    def rank(p):
        samples = [points[p,i] for i in ANCHORS]
        margins = [min(t['score']-94,t['low']-90) for t in samples]
        return (sum(m>=0 for m in margins),sum(min(0,m) for m in margins),
                -sum(t['bytes'] for t in samples))
    eligible = [p for p,g in profiles(enc) if g==4 and p!=default
                and all((p,i) in points for i in ANCHORS)
                and sum(points[p,i]['encode'] for i in ANCHORS)
                <=2*sum(points[default,i]['encode'] for i in ANCHORS)]
    return max(eligible,key=rank,default=default)


def tune():
    screens = [json.loads(p.read_bytes()) for p in (OUT/'screen').glob('*.json')]
    for enc in CONFIG:
        other = challenger(enc,screens)
        for mode in range(3):
            q = shortlist(enc,mode,screens)
            by_policy = {}
            for i in (1,6,9,11,41,51):
                row = load_row(i)
                for name,p in [('reference',policy(row,enc,mode)),*candidates(row,enc,mode,q)]:
                    result = execute(i,enc,mode,name,params=p,profile=other if name=='profil' else None)
                    by_policy.setdefault(name,[]).append((row,result))
                    refresh()
            def objective(name):
                items = by_policy[name]
                if any('error' in t for _,t in items):
                    return (-1,0,0)
                for lo,hi in [(0,60),(60,300),(300,600)]:
                    part = [t for row,t in items if lo<row['duration']<=hi]
                    if part and sum(t['search']+t.get('final',{}).get('seconds',0)-t['budget'] for t in part)>0:
                        return (-1,0,0)
                return (sum(t['saved'] for _,t in items),sum(t['best'] is not None for _,t in items),
                        -sum(t['search'] for _,t in items))
            winner = max(by_policy,key=objective)
            if objective(winner)[0]<0:
                winner = 'reference'
            save(OUT/f'choice-{enc}-{mode}.json',dict(name=winner,q=q,challenger=other,objectives={k:objective(k) for k in by_policy}))
            for i in range(1,61):
                row = load_row(i)
                params = dict(candidates(row,enc,mode,q)).get(winner,policy(row,enc,mode))
                chosen = other if winner=='profil' else CONFIG[enc][-1]
                if winner=='reference' or i in (1,6,9,11,41,51):
                    r = execute(i,enc,mode,winner,params=params,profile=chosen)
                    (OUT/'selected').mkdir(exist_ok=True)
                    save(OUT/'selected'/f'{i:02}-{enc}-{mode}.json',dict(r,series='selected',reused=winner))
                else:
                    execute(i,enc,mode,'selected',params=params,profile=chosen,audit=i in (4,8,16))
                refresh()


if __name__ == '__main__':
    screen()
    sampling()
    tune()
