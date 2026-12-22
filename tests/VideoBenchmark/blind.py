"""Optional single-observer ABX test. Never include a filename in the player window."""
import argparse
import json
from pathlib import Path
import random
import subprocess
import tempfile

from bench import load_row
from lab import Experiment, OUT, run, save


def clips(r,directory):
    row = load_row(r['id'])
    x = Experiment(row,directory)
    x.final(r['enc'],r['profile'],r['best']['q'],r['gop'])
    start = int(row['fps']*(row['duration']/2-2))
    stop = start + 4*row['fps']
    paths = []
    for j,path in enumerate((x.src,directory/'final.mkv')):
        clip = directory/f'view-{j}.mkv'
        run('-i',path,'-map','0:v','-an','-vf',f'trim=start_frame={start}:end_frame={stop},setpts=PTS-STARTPTS',
            '-map_metadata','-1','-c:v','ffv1','-level','3',clip)
        paths.append(clip)
    return paths


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--count',type=int,default=10)
    parser.add_argument('--test',action='store_true',help='check preparation without opening the player')
    args = parser.parse_args()
    rng = random.SystemRandom()
    cases = [json.loads(p.read_bytes()) for p in sorted((OUT/'selected').glob('*.json'))]
    cases = [r for r in cases if r['id']%4==0 and r['saved']>0]
    if not cases:
        raise SystemExit('Aucune sortie disponible')
    if not args.test:
        rng.shuffle(cases)
    answers = []
    for r in cases[:args.count]:
        with tempfile.TemporaryDirectory(dir=OUT) as d:
            paths = clips(r,Path(d))
            if args.test:
                for path in paths:
                    run('-i',path,'-f','null','-')
                print('Deux extraits décodables')
                return
            a = rng.randrange(2)
            x = rng.randrange(2)
            while True:
                for label,index in [('A',a),('B',1-a),('X',x)]:
                    subprocess.run(['ffplay','-loglevel','error','-autoexit','-an','-fs',
                                    '-window_title',label,paths[index]],check=True)
                reply = input('X correspond à A ou B ? R pour revoir. ').strip().upper()
                if reply in ('A','B'):
                    break
            rating = input('Dégradation perçue entre A et B de 0 (invisible) à 3 (gênante) ? ').strip()
            while rating not in ('0','1','2','3'):
                rating = input('Choisir 0, 1, 2 ou 3. ').strip()
            answers.append(dict(id=r['id'],enc=r['enc'],mode=r['mode'],q=r['best']['q'],
                                reply=reply,correct=reply==('A' if a==x else 'B'),rating=int(rating)))
    path = OUT/f'blind-{rng.getrandbits(48):012x}.json'
    save(path,answers)
    print(f"{sum(a['correct'] for a in answers)}/{len(answers)} réponses correctes. Journal {path}")


if __name__ == '__main__':
    main()
