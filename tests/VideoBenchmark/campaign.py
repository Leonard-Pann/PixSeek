"""Single, restartable Windows worker. No scheduler, network or elevated runtime required."""
import json
import msvcrt
import os
import subprocess
import sys
import traceback
from datetime import datetime

from lab import CONFIG, OUT, ROOT, save
from prepare import DATA, digest
from bench import load_row, refresh, reference, execute
from study import screen, sampling, tune


def state(stage, **info):
    stamp = dict(stage=stage, date=datetime.now().isoformat(), pid=os.getpid(), **info)
    print(stamp,flush=True)
    save(OUT/'state.json',stamp)


def main():
    state('verification')
    rows = [load_row(i) for i in range(1,61)]
    if len(set(r['sha256'] for r in rows))!=60 or len(set(r['source'] for r in rows))!=60:
        raise ValueError('sources dupliquées')
    for row in rows:
        if digest(DATA/'inputs'/row['file'])!=row['sha256']:
            raise ValueError(row['file'])
    encoders = list(CONFIG)
    state('controle MPEG')
    execute(7,'libx265',1)
    refresh(force=True)
    state('balayage des profils')
    screen()
    refresh(force=True)
    state('reference')
    reference(range(1,61),encoders)
    refresh(force=True)
    state('selection et validation')
    tune()
    refresh(force=True)
    state('echantillonnage')
    sampling()
    state('comparaison GOP')
    for enc in CONFIG:
        for i in (2,6,9):
            for gop in (2,4,8):
                execute(i,enc,2,f'gop-{gop}',gop=gop,audit=i==6)
                refresh()
    for series in ('reference','selected'):
        if len(list((OUT/series).glob('*.json')))!=720:
            raise RuntimeError(f'{series} incomplet')
    save(OUT/'complete.json',dict(date=datetime.now().isoformat()))
    subprocess.run([sys.executable,'tests/VideoBenchmark/report.py'],cwd=ROOT,check=True)
    state('termine')


if __name__ == '__main__':
    with (OUT/'worker.lock').open('a+b') as lock:
        lock.seek(0)
        msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1)
        try:
            main()
        except BaseException:
            state('interrompu',error=traceback.format_exc())
            raise
