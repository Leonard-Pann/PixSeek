"""Progressive, resumable benchmark. Do not start two writers to the same series."""
import argparse
import json
import subprocess
import sys
import tempfile
import traceback
import time
from datetime import datetime
from pathlib import Path

from lab import CONFIG, GAIN, MODES, OUT, Experiment, save
from search import policy, optimize, geometry


def load_row(i):
    return json.loads((OUT/f'input-{i:02}.json').read_bytes())


def execute(i, enc, mode, series='reference', profile=None, gop=4, geo=None, params=None, audit=False):
    row = load_row(i)
    profile = profile or CONFIG[enc][-1]
    geo = geo or geometry(row,mode)
    params = params or policy(row,enc,mode)
    folder = OUT/series
    folder.mkdir(exist_ok=True,parents=True)
    tag = f'{i:02}-{enc}-{mode}'
    result = folder/(tag+'.json')
    if result.exists():
        previous = json.loads(result.read_bytes())
        if (previous['sha256'],previous['profile'],previous['gop'],previous['geometry'],previous['params']) != (
                row['sha256'],profile,gop,geo,params):
            raise ValueError(f'configuration modifiée {tag}')
        return previous
    r = dict(id=i,enc=enc,mode=mode,series=series,sha256=row['sha256'],profile=profile,gop=gop,
             params=params,geometry=geo,start=datetime.now().isoformat(),raw=[],saved=0)
    try:
        try:
            r['gpu'] = subprocess.check_output(['nvidia-smi','--query-gpu=utilization.gpu,temperature.gpu',
                                                '--format=csv,noheader,nounits'],timeout=5,text=True).strip()
        except (OSError,subprocess.SubprocessError):
            pass
        with tempfile.TemporaryDirectory(dir=OUT) as directory:
            x = Experiment(row,Path(directory))
            r['detect'] = x.detect
            r['extract'] = x.extract(geo)
            def get(q):
                trial = x.trial(enc,profile,q,gop)
                r['raw'].append(trial)
                save(folder/(tag+'.partial'),r)
                return trial
            r['sample_s'] = x.window[1]*geo['n']/row['fps']
            r.update(optimize(row,enc,params,x.detect+r['extract'],r['sample_s'],get))
            if r['best']:
                r['final'] = x.final(enc,profile,r['best']['q'],gop,audit)
                diff = row['size']-r['final']['bytes']
                if diff>=row['size']*GAIN[mode]:
                    r['saved'] = diff
    except Exception as e:
        r.update(error=str(e),trace=traceback.format_exc(),saved=0)
        print(tag,r['trace'],flush=True)
    save(result,r)
    (folder/(tag+'.partial')).unlink(missing_ok=True)
    print(series,tag,r.get('stop','error'),round(r.get('search',0),2),r['saved'],flush=True)
    return r


_last_report = 0


def refresh(force=False):
    global _last_report
    if not force and time.monotonic()-_last_report<180:
        return
    report = Path(__file__).with_name('report.py')
    if report.exists():
        subprocess.run([sys.executable,report],check=False)
        _last_report = time.monotonic()


def reference(ids, encoders, only=False):
    for j in range(len(encoders)*3):
        for k,i in enumerate(ids):
            if not (OUT/f'input-{i:02}.json').exists():
                continue
            enc = encoders[(j+k)%len(encoders)]
            mode = (1+j//len(encoders)+k)%3
            if (OUT/'reference'/f'{i:02}-{enc}-{mode}.json').exists():
                continue
            execute(i,enc,mode,audit=i in (2,4,8,16))
            refresh()
        if only:
            break


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--ids',nargs='+',type=int,default=list(range(1,61)))
    parser.add_argument('--encoders',nargs='+',choices=list(CONFIG),default=list(CONFIG))
    parser.add_argument('--round',action='store_true')
    args = parser.parse_args()
    reference(args.ids,args.encoders,args.round)
    refresh(force=True)
