"""Small out-of-range screen. Keep it separate from selection and budget timing."""
from pathlib import Path
import tempfile

from lab import CONFIG, OUT, Experiment, save
from study import ANCHORS, load_row


def bounds():
    for i in ANCHORS:
        row = load_row(i)
        geo = dict(n=2,length=.5)
        with tempfile.TemporaryDirectory(dir=OUT) as directory:
            x = Experiment(row,Path(directory))
            extract = x.extract(geo)
            for enc in CONFIG:
                profile = CONFIG[enc][-1]
                for q in (8,5,2):
                    path = OUT/'screen'/f"{i:02}-{enc}-{profile.replace('/','_')}-{q}-4.json"
                    if path.exists():
                        continue
                    r = dict(id=i,sha256=row['sha256'],enc=enc,profile=profile,gop=4,q=q,geometry=geo,
                             detect=x.detect,extract=extract,sample_s=x.window[1]*geo['n']/row['fps'],extension=True)
                    try:
                        r.update(x.trial(enc,profile,q,4))
                    except Exception as e:
                        r['error'] = str(e)
                    save(path,r)
                    print(path.stem,r.get('score',r.get('error')),flush=True)


if __name__ == '__main__':
    bounds()
