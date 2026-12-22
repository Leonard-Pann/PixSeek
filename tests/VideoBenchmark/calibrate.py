"""Single-factor calibration. No encoding without --run. See README.md."""
import argparse
import json
import subprocess
import tempfile
import time
from collections import Counter
from contextlib import contextmanager
from pathlib import Path

from lab import CONFIG, GAIN, options, run, sample_version, save
from calibration_cache import (DATASET, RESULTS, Measurements, duration, environment,
                               inventory, legacy_index, token)
from calibration_plan import BANDS, LABELS, TARGETS, budget, cases, estimate_bytes, search
from calibration_report import export


def execute(row,case,bank):
    start=time.perf_counter()
    p=case.p
    result=dict(file=row['file'],size=row['size'],duration=row['duration'],band=row['band'],
                enc=case.enc,profile=case.profile,factor=case.factor,value=case.value,mode=case.mode,
                target=TARGETS[case.mode],q0=case.start,step=p['step'],qmin=p['min'],qmax=p['max'],
                limit=p['limit'],C=p['C'],S=p['S'],n=p['n'],length=p['length'],
                budget=budget(row,p),steps=0,q=None,score=None,stop='erreur',
                search=0,encode=0,controls=0,total=0,output=None,gain=0,error='',final_origin='',trials=[],
                estimate=None,decision='erreur',sample_version=sample_version(row['file']))
    try:
        origins=[]
        def lookup(q):
            t,origin=bank.get(case,q)
            origins.append(origin)
            return t
        initial=bank.initial(case.geometry)
        path=search(row,case,initial,duration(row,case.geometry),lookup)
        trials=path['trials']
        for t,origin in zip(trials,origins):
            t['origin']=origin
        result.update(steps=len(trials),search=path['search'],total=path['search'],
                      stop=path['stop'],trials=trials)
        if not path['best']:
            result['decision']='cible non atteinte'
        else:
            hit=path['best']
            estimate=estimate_bytes(row,hit)
            result.update(q=hit['q'],score=hit['score'],estimate=estimate)
            if estimate>=row['size']:
                result['decision']='taille estimée excessive'
                return result
            final,origin=bank.get(case,hit['q'],final=True)
            result.update(encode=final['encode'],controls=final['seconds']-final['encode'],
                          total=path['search']+final['seconds'],output=final['bytes'],final_origin=origin)
            delta=row['size']-final['bytes']
            result['decision']='gain insuffisant'
            if delta>=row['size']*GAIN[case.mode]:
                result.update(gain=100*delta/row['size'],decision='conservé')
    except (OSError,ValueError,RuntimeError,subprocess.SubprocessError) as exc:
        result.update(error=str(exc),gain=0,total=max(result['total'],time.perf_counter()-start))
    return result


@contextmanager
def lock(path):
    import msvcrt
    with path.open('a+b') as handle:
        handle.seek(0)
        try:
            msvcrt.locking(handle.fileno(),msvcrt.LK_NBLCK,1)
        except OSError as exc:
            raise RuntimeError('Une calibration est déjà en cours.') from exc
        yield


def key(r):
    return r['file'],r['enc'],r['factor'],token(r['value']),r['mode']


def restore(journal):
    records={}
    if journal.exists():
        with journal.open('rb+') as fp:
            while True:
                offset=fp.tell()
                line=fp.readline()
                if not line:
                    break
                if not line.endswith(b'\n'):
                    fp.truncate(offset)
                    break
                row=json.loads(line)
                if row.setdefault('sample_version',1)!=sample_version(row['file']):
                    continue
                records[key(row)]=row
    return records


def coverage(rows,plan,previous,cache):
    # No raw frames, encoding, or new measurements are written to the run cache.
    counts=Counter()
    for row in rows:
        with tempfile.TemporaryDirectory() as tmp:
            bank=Measurements(row,Path(tmp),cache,previous.get(row['sha256'],[]),readonly=True)
            for c in plan[row['band']]:
                counts['decisions']+=1
                first=('trial',*c.geometry,c.enc,c.profile,c.start)
                counts['first']+=first in bank.memory
            counts['trials']+=sum(k[0]=='trial' for k in bank.memory)
            counts['finals']+=sum(k[0]=='final' for k in bank.memory)
    print(f"{counts['trials']} essais et {counts['finals']} MKV distincts en cache avant filtrage du plan.")
    print(f"Premier q déjà mesuré pour {counts['first']}/{counts['decisions']} parcours. "
          "Les q suivants dépendent des scores et du budget.")


def campaign(rows,plan,previous,cache,folder,settings,expected):
    folder.mkdir(exist_ok=True,parents=True)
    save(folder/'plan.json',dict(settings,rows=rows,expected=expected))
    journal=folder/'mesures.jsonl'
    records=restore(journal)
    last=0
    def publish():
        nonlocal last
        save(folder/'progression.json',dict(parcours=len(records),attendu=expected,
             erreurs=sum(bool(r['error']) for r in records.values())))
        try:
            export(folder,rows,settings['encoders'],settings['factors'],list(records.values()),expected)
        except PermissionError:
            print('Fermer les fichiers de rapport ouverts pour permettre leur actualisation.',flush=True)
            return
        last=time.monotonic()
    try:
        with journal.open('ab') as stream:
            for row in rows:
                jobs=[]
                for c in plan[row['band']]:
                    k=(row['file'],c.enc,c.factor,token(c.value),c.mode)
                    if k not in records or records[k]['error']:
                        jobs.append(c)
                if not jobs:
                    continue
                print(f"{row['file']} · {len(jobs)} parcours restants sur cette vidéo",flush=True)
                with tempfile.TemporaryDirectory(dir=folder) as temp:
                    bank=Measurements(row,Path(temp),cache,previous.get(row['sha256'],[]))
                    # All encoders and policies with identical windows share one extraction.
                    jobs.sort(key=lambda c:(c.factor in ('n','length'),c.geometry))
                    failures=0
                    for c in jobs:
                        r=execute(row,c,bank)
                        stream.write((json.dumps(r,allow_nan=False)+'\n').encode())
                        stream.flush()
                        records[key(r)]=r
                        failures=failures+1 if r['error'] else 0
                        if r['error']:
                            print(row['file'],c.enc,r['error'],flush=True)
                        if failures>=5:
                            raise RuntimeError('Cinq erreurs consécutives. Vérifier les dépendances avant reprise.')
                        if time.monotonic()-last>120:
                            publish()
                            print(f"{len(records)}/{expected} · {row['file']} · {c.enc} · {c.factor}",flush=True)
                    print(dict(bank.counts),flush=True)
    finally:
        publish()
    if any(r['error'] for r in records.values()):
        raise RuntimeError('Résultats partiels. Relancer la même commande pour reprendre les erreurs.')
    print('Terminé.',folder/'rapport.md')


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    action=parser.add_mutually_exclusive_group()
    action.add_argument('--run',action='store_true',help='Lancer ou reprendre les mesures')
    action.add_argument('--plan',action='store_true',help='Inventaire et couverture du cache, sans encodage')
    parser.add_argument('--encoders',choices=list(CONFIG),nargs='+',default=list(CONFIG))
    parser.add_argument('--factors',choices=list(LABELS),nargs='+')
    parser.add_argument('--no-legacy',action='store_true',help='Ignorer les mesures de VideoBench')
    args=parser.parse_args()
    encoders=list(dict.fromkeys(args.encoders))
    factors=sorted(set(args.factors or []))
    rows=inventory()
    environment_info,compatible=environment()
    legacy=compatible and not args.no_legacy
    if not legacy:
        print('Import historique désactivé (option ou environnement différent).')
    previous=legacy_index(rows) if legacy else {}
    plan={i:[c for e in encoders for c in cases(e,i,factors)] for i in range(len(BANDS))}
    unknown=set(factors)-{c.factor for c in plan[0]}
    if unknown:
        parser.error(f'Paramètres sans encodeur correspondant : {unknown}')
    expected=sum(len(plan[r['band']]) for r in rows)
    settings=dict(encoders=encoders,factors=factors,environment=environment_info,legacy=legacy,
                  targets=TARGETS,minimum_gains=GAIN,search_version=2,
                  design=[[dict(enc=c.enc,axis=c.factor,mode=c.mode,params=c.p) for c in group]
                          for group in plan.values()])
    signature=token([settings,[(r['file'],r['sha256']) for r in rows]])[:16]
    folder=RESULTS/('run-'+signature)
    cache=RESULTS/('cache-'+token(environment_info)[:16])
    print(f'{DATASET}\n{len(rows)} vidéos · {sum(r["duration"] for r in rows)/60:.2f} min · '
          f'{expected} parcours logiques, avant mutualisation.')
    print(dict(Counter(BANDS[r['band']] for r in rows)))
    print('Encodeurs :',', '.join(encoders))
    print('Rapport :',folder/'rapport.md',flush=True)
    if not args.run:
        coverage(rows,plan,previous,cache)
        return
    RESULTS.mkdir(exist_ok=True,parents=True)
    with lock(RESULTS/'worker.lock'):
        # Fail early on missing devices, rather than counting a broken encoder as copies.
        for e in encoders:
            c=next(c for c in plan[0] if c.enc==e)
            for pix in sorted(set(r['pix'] for r in rows)):
                run('-f','lavfi','-i','testsrc2=s=320x240:r=24','-frames:v',3,
                    *options(e,c.profile,c.start,24,pix,4),'-f','null','-')
        (RESULTS/'dernier-rapport.txt').write_text(str(folder/'rapport.md'),encoding='utf-8')
        campaign(rows,plan,previous,cache,folder,settings,expected)


if __name__=='__main__':
    main()
