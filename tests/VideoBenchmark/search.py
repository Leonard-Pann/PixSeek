"""Policy shared between live measurements and exact, cache-only replays."""
import math
from lab import CONFIG, TARGET, FLOOR, quality


def policy(row, enc, mode, **changes):
    qs, lo, hi, step, profile = CONFIG[enc]
    p = dict(q0=qs[mode],step=step,base=10,speed=2 if enc.endswith('nvenc') else .5,
             reserve=.15,limit=(4,4,5)[mode],tol=.5,marginal=.01,weight=.7,
             percentile=10,stride=1,target=TARGET[mode],floor=FLOOR[mode])
    p.update(changes)
    return p


def geometry(row, mode, scale=1, extra=None):
    k = sum(row['duration']>t*scale for t in (60,300))
    n = (4,6,8)[k]
    if mode==0:
        n += (1,2,2)[k] if extra is None else extra
    return dict(n=n,length=(1,1,1.5)[k])


def evaluate(t,p):
    score, low = quality(t['scores'],p['weight'],p['percentile'],p['stride'])
    return dict(q=t['q'],score=score,low=low,margin=min(score-p['target'],low-p['floor']),
                bytes=t['bytes'],seconds=t['seconds'],encode=t['encode'])


def optimize(row, enc, p, initial, sample_duration, get_trial, *,
             evaluator=evaluate, bounds=None, budget=None):
    lo,hi = bounds if bounds is not None else CONFIG[enc][1:3]
    if budget is None:
        budget = p['base'] + row['duration']/p['speed']
    trials = []
    elapsed = initial
    q = p['q0']
    while True:
        t = get_trial(q)
        if t is None:
            return None
        current = evaluator(t,p)
        elapsed += current['seconds']
        trials.append(current)
        hits = [v for v in trials if v['margin']>=0]
        if 0<=current['margin']<=p['tol']:
            stop = 'cible'
            break
        if len(trials)>1:
            prev = trials[-2]
            if (prev['margin']>=0 and current['margin']>=0 and q>prev['q']
                    and current['bytes'] > prev['bytes']*(1-p['marginal'])):
                stop = 'gain'
                break
        if not hits:
            nxt = max(lo,q-p['step'])
        else:
            a = max(v['q'] for v in hits)
            b = min((v['q'] for v in trials if v['q']>a and v['margin']<0),default=None)
            if b is not None and (p.get('fixed_step') or b-a<=1):
                stop = 'encadré'
                break
            nxt = min(hi,a+p['step']) if b is None else math.ceil((a+b)/2)
        if nxt in [v['q'] for v in trials]:
            stop = 'borne'
            break
        if len(trials)>=p['limit']:
            stop = 'limite'
            break
        # The measured short encode includes FFmpeg start-up. Conservative extrapolation.
        video = sum(v['encode'] for v in trials)/(sample_duration*len(trials))
        final = (1+p['reserve'])*row['duration']*video + 1 + .02*row['duration']*row['audio']
        if elapsed+(elapsed-initial)/len(trials)+final>budget:
            stop = 'budget'
            break
        q = nxt
    best = min(hits,key=lambda v:(v['bytes'],-v['margin']),default=None)
    return dict(trials=trials,best=best,stop=stop,search=elapsed,budget=budget)
