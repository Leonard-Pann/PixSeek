"""Independent full-file holdout checks. All policy decisions have already been fixed."""
from collections import defaultdict
from datetime import datetime
import json
import tempfile
from pathlib import Path

from lab import OUT, Experiment, save
from bench import load_row, refresh


def key(r):
    return (r['id'],r['enc'],r['profile'],r['gop'],r['best']['q'])


def decisions():
    cases = defaultdict(list)
    for series in ('reference','selected'):
        paths = sorted((OUT/series).glob('*.json'))
        if len(paths)!=720:
            raise ValueError(f'{series} incomplet')
        for path in paths:
            r = json.loads(path.read_bytes())
            if r.get('saved') and load_row(r['id'])['split']=='validation':
                cases[key(r)].append((series,path.name,r))
    return cases


def main():
    out = OUT/'holdout'
    out.mkdir(exist_ok=True)
    cases = decisions()
    for j,(k,items) in enumerate(cases.items()):
        i,enc,profile,gop,q = k
        path = out/f"{i:02}-{enc}-{profile.replace('/','_')}-{gop}-{q}.json"
        if path.exists() and 'error' not in json.loads(path.read_bytes()):
            continue
        row = load_row(i)
        result = dict(id=i,enc=enc,profile=profile,gop=gop,q=q,sha256=row['sha256'],
                      decisions=[(s,f,r['final']['bytes']) for s,f,r in items])
        existing = next((r['final'] for _,_,r in items if 'full_score' in r['final']),None)
        try:
            if existing is not None:
                result.update(final=existing,reused=True)
            else:
                with tempfile.TemporaryDirectory(dir=OUT) as directory:
                    x = Experiment(row,Path(directory))
                    result.update(final=x.final(enc,profile,q,gop,True),reused=False)
        except Exception as e:
            result.update(error=str(e))
        save(path,result)
        print(datetime.now().isoformat(),j+1,len(cases),path.name,result.get('error','OK'),flush=True)
        refresh()
    errors = [p.name for p in out.glob('*.json') if 'error' in json.loads(p.read_bytes())]
    if errors:
        raise RuntimeError(f'Audits à reprendre {errors}')
    save(OUT/'holdout-complete.json',dict(cases=len(cases),date=datetime.now().isoformat()))
    refresh(force=True)


if __name__ == '__main__':
    main()
