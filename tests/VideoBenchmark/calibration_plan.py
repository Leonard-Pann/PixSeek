"""Factor levels for the 91/86/82 experiment. No encoding at import time."""
from dataclasses import dataclass

from lab import CONFIG
from search import optimize
from targets import score

TARGETS = (91, 86, 82)
NAMES = ('PL', 'Quality', 'Best')
Q0 = {
    'av1_nvenc': (26, 33, 38),
    'hevc_nvenc': (22, 28, 32),
    'libx265': (15, 18, 23),
    'libvpx-vp9': (23, 30, 37),
}
# Only bins present in HyperparametreCalibration are estimated.
BANDS = ('20–60 s', '1–5 min', '5–15 min')
LABELS = {
    'q0': 'Qualité initiale q₀ (PL / Quality / Best)', 'step': 'Pas p',
    'min': 'Borne minimale de q', 'max': 'Borne maximale de q',
    'limit': 'Nombre maximal d’essais', 'C': 'Budget fixe C (s)',
    'S': 'Pente S (s par 62 208 000 pixels)', 'n': 'Nombre d’extraits N',
    'length': 'Durée utile L (s)', 'preset': 'Preset', 'pools': 'Pools x265',
    'speed': 'Effort VP9 (cpu-used)', 'deadline': 'Deadline VP9',
    'row': 'VP9 row-mt', 'tiles': 'VP9 tile-columns', 'lag': 'VP9 lag-in-frames',
}


def band(duration):
    if not 20 < duration <= 900:
        raise ValueError(f'Durée hors des tranches de ce corpus ({duration} s)')
    return int(duration > 60) + int(duration > 300)


def levels(enc, group):
    # First value of every axis is the common reference.
    _, low, high, step, _ = CONFIG[enc]
    hw = enc.endswith('nvenc')
    q = Q0[enc]
    levels = dict(
        q0=(q, tuple(v-step for v in q), tuple(v+step for v in q)),
        step=(step, (step+1)//2, (3*step+1)//2),
        min=(low, low-4, low+4),
        max=(high, high-6, high+4),
        limit=(4, 2, 3, 5, 6), C=(10, 5, 15, 20),
        S=(1, .5, 1.5, 2) if hw else (2, 1, 1.5, 3),
        n=((4,2,6,8), (6,4,8,10), (8,6,10,12))[group],
        length=(1, .5, 1.5) if group<2 else (1.5, 1, 2),
    )
    if hw:
        levels.update(preset=('p4','p2','p5','p6'))
    elif enc == 'libx265':
        levels.update(preset=('ultrafast','superfast','veryfast'), pools=(6,4,8))
    else:
        levels.update(deadline=('realtime','good'), speed=(6,5,7,8),
                      row=(1,0), tiles=(1,0,2), lag=(16,0,8,25))
    return levels


def profile(enc, p):
    if enc.endswith('nvenc'):
        return p['preset']+'/0/0/0/0'
    if enc == 'libx265':
        return f"{p['preset']}/{p['pools']}"
    return '/'.join(map(str, (p['deadline'],p['speed'],8,p['row'],p['tiles'],p['lag'])))


@dataclass
class Case:
    enc: str
    factor: str
    value: object
    p: dict
    mode: int

    @property
    def profile(self):
        return profile(self.enc,self.p)

    @property
    def geometry(self):
        return self.p['n'],self.p['length']

    @property
    def start(self):
        return self.p['q0'][self.mode]


def cases(enc, group, factors=None):
    axes = levels(enc,group)
    default = {k:v[0] for k,v in axes.items()}
    for mode in range(3):
        yield Case(enc,'reference',None,default,mode)
    for k,values in axes.items():
        if factors and k not in factors:
            continue
        for v in values[1:]:
            p = dict(default,**{k:v})
            for mode in range(3):
                yield Case(enc,k,v,p,mode)


def budget(row, p):
    pixels = row['w'] * row['h'] * row['fps'] * row['duration']
    return p['C'] + p['S'] * pixels / (1920 * 1080 * 30)


def estimate_bytes(row, hit):
    video_rate = hit['bytes'] * row['fps'] / hit['frames']
    return (video_rate + row['audio'] * 96000 / 8) * row['duration']


def evaluate(trial, p):
    frames = [v for seq in trial['scores'] for v in seq]
    metrics = score(frames)
    s = metrics['S']
    return dict(q=trial['q'],score=s,margin=s-p['target'],bytes=trial['bytes'],
                seconds=trial['seconds']-trial['scoring'],encode=trial['encode'],
                scoring=trial['scoring'],frames=len(frames),M=metrics['M'],P10=metrics['P10'])


def search(row, case, initial, sample_seconds, lookup):
    p = case.p
    params = dict(q0=case.start, step=p['step'], limit=p['limit'],
                  target=TARGETS[case.mode], tol=.5, marginal=.01, reserve=.15, fixed_step=True)
    return optimize(row,case.enc,params,initial,sample_seconds,lookup,
                    bounds=(p['min'],p['max']),evaluator=evaluate,
                    budget=budget(row,p))
