"""Per-axis matched tables. An unfinished comparison has no recommendation."""
import csv
from collections import defaultdict
from statistics import mean

from calibration_plan import BANDS, LABELS, NAMES, TARGETS, levels, profile


def fmt(value):
    if isinstance(value,(list,tuple)):
        return ' / '.join(map(fmt,value))
    if value is None:
        return '—'
    return (f'{value:.2f}'.replace('.',',') if isinstance(value,float) else str(value))


def summarize(records):
    if not records:
        return {}
    encoded = [r for r in records if r['output'] is not None]
    def per_minute(field, group=records):
        return mean(60*r[field]/r['duration'] for r in group) if group else None
    scored = [r['score'] for r in records if r['score'] is not None]
    by_band = defaultdict(list)
    for r in records:
        by_band[r['band']].append(r['total']-r['budget'])
    return dict(n=len(records),errors=sum(bool(r['error']) for r in records),
                hits=len(scored),kept=sum(r['gain']>0 for r in records),
                encoded=len(encoded),skipped_size=sum(r['decision']=='taille estimée excessive' for r in records),
                gain=mean(r['gain'] for r in records),
                total_min=per_minute('total'),search_min=per_minute('search'),
                encode_min=per_minute('encode',encoded),budget_min=per_minute('budget'),
                worst_budget_delta=max(mean(group) for group in by_band.values()),
                score=mean(scored) if scored else None,
                iterations=mean(r['steps'] for r in records))


def recommend(values,expected):
    if any(v.get('n')!=expected or v['errors'] for _,v in values):
        return 'incomplet'
    feasible = [(x,v) for x,v in values if v['worst_budget_delta']<=0]
    if not feasible:
        return 'hors budget'
    best = max(v['gain'] for _,v in feasible)
    if not best:
        return 'gain nul'
    # Prefer the least time within 0.5 percentage point of the highest saving.
    near = [(x,v) for x,v in feasible if v['gain']>=best-.5]
    winner,stats = min(near,key=lambda pair:(pair[1]['total_min'],-pair[1]['gain']))
    tied = [fmt(x) for x,v in near if v['total_min']==stats['total_min'] and v['gain']==stats['gain']]
    return ' = '.join(tied)


def write_csv(path,rows):
    if not rows:
        return
    temp=path.with_suffix('.tmp')
    with temp.open('w',encoding='utf-8-sig',newline='') as fp:
        writer=csv.DictWriter(fp,fieldnames=rows[0].keys(),delimiter=';')
        writer.writeheader()
        writer.writerows(rows)
    temp.replace(path)


def export(folder,rows,encoders,factors,records,expected):
    out=['# Calibration vidéo · 91 / 86 / 82','']
    summaries=[]
    detail=[]
    groups=defaultdict(list)
    for r in records:
        groups[r['enc'],r['factor'],fmt(r['value']),r['mode']].append(r)
        # A q0 tuple becomes a list on JSONL resume. Keep a single CSV format.
        value = list(r['value']) if isinstance(r['value'],tuple) else r['value']
        detail.append(dict({k:v for k,v in r.items() if k!='trials'},value=value,
                           total_min=60*r['total']/r['duration'],
                           encode_min=60*r['encode']/r['duration'] if r['output'] is not None else None))
    errors=sum(bool(r['error']) for r in records)
    state='Terminé' if expected==len(records) and not errors else 'Provisoire'
    out.extend([f'**{state}** · {len(records)} / {expected} parcours sur {len(rows)} vidéos. '
                f'Erreurs avec gain nul à reprendre · {errors}.','',
                'Chaque vidéo a le même poids. Durées moyennes en **secondes par minute**, sous la forme **total (encodage)**. '
                'Total inclut détection, extraction, recherche, encodage et contrôles par minute source, '
                'copies comprises. Encodage mesure le MKV seul par minute effectivement réencodée, '
                'y compris les fichiers ensuite rejetés pour taille. Un tiret indique qu’aucun MKV n’a été produit. '
                'Gain moyen des pourcentages par vidéo, copies à zéro.','',
                'Les durées sont reconstruites à partir des chronométrages physiques, y compris ceux réutilisés. '
                'Le temps de calcul économisé par le cache ne modifie pas les budgets. '
                'Score sur toutes les images utiles (75 % moyenne et 25 % P10). Temps VMAF exclu. '
                'P = largeur × hauteur × FPS × durée en secondes / 62 208 000. '
                'Gains minimaux de 5, 10 et 15 %. Aucun contrôle VMAF intégral.','',
                '★ marque le témoin. La recommandation locale maximise le gain sous budget moyen par tranche, '
                'puis privilégie le temps total le plus court à 0,5 point de gain près. '
                'Les ex æquo exacts sont indiqués. Pas de classement avant une couverture complète sans erreur. '
                'Les paramètres sont comparés séparément. Leur combinaison reste à valider.','',
                'Les tranches non couvertes ne permettent aucune estimation. '+
                ' · '.join(f"{label} ({sum(row['band']==i for row in rows)})" for i,label in enumerate(BANDS))+'.','',
                '[Résultats agrégés](synthese.csv) · [Détail des parcours](parcours.csv) · [Trajectoires](mesures.jsonl)',''])
    estimates=['## Estimations par paramètre','',
               '| Encodeur | Paramètre | Tranche | PL | Quality | Best |',
               '|---|---|---|---|---|---|']
    insert=len(out)
    for enc in encoders:
        fixed={k:v[0] for k,v in levels(enc,0).items()}
        out.extend([f'## {enc}','',
                    f"Profil témoin `{profile(enc,fixed)}` · q₀ {fmt(fixed['q0'])} · p {fixed['step']} · "
                    f"q {fixed['min']}–{fixed['max']} · {fixed['limit']} essais · "
                    f"B = {fixed['C']} + {fixed['S']} × P.",''])
        for axis,label in LABELS.items():
            if axis not in levels(enc,0) or (factors and axis not in factors):
                continue
            bins=sorted({r['band'] for r in rows}) if axis in ('n','length') else [None]
            out.extend([f'### {label}','',
                        '| Tranche | Valeur | PL s/min | Gain PL | Quality s/min | Gain Quality | Best s/min | Gain Best |',
                        '|---|---|---|---|---|---|---|---|'])
            for group in bins:
                band='Toutes' if group is None else BANDS[group]
                count=sum(group is None or r['band']==group for r in rows)
                choices=[[] for _ in NAMES]
                for j,value in enumerate(levels(enc,group or 0)[axis]):
                    val=fmt(value)
                    row=[band,val+(' ★' if not j else '')]
                    for m,mode in enumerate(NAMES):
                        key=(enc,axis,val,m) if j else (enc,'reference','—',m)
                        subset=[r for r in groups[key] if group is None or r['band']==group]
                        stats=summarize(subset)
                        choices[m].append((value[m] if axis=='q0' else value,stats))
                        if stats:
                            summaries.append(dict(encodeur=enc,parametre=axis,tranche=band,valeur=val,
                                                  temoin=not j,mode=mode,cible=TARGETS[m],attendu=count,**stats))
                        if len(subset)!=count:
                            row.extend([f'{len(subset)}/{count}','—'])
                        else:
                            suffix=' ⚠' if stats['errors'] else ' †' if stats['worst_budget_delta']>0 else ''
                            row.extend([f"{fmt(stats['total_min'])} ({fmt(stats['encode_min'])}){suffix}",
                                        f"{fmt(stats['gain'])} %"])
                    out.append('| '+' | '.join(row)+' |')
                estimates.append('| '+' | '.join([enc,label,band,*[recommend(c,count) for c in choices]])+' |')
            out.append('')
    out[insert:insert]=estimates+['']
    out.extend(['† Le temps moyen dépasse le budget dans au moins une tranche. ⚠ Une erreur a été comptée comme copie. '
                'Une fraction indique la progression et non une performance.',''])
    md=folder/'rapport.md'
    temp=md.with_suffix('.tmp')
    temp.write_text('\n'.join(out),encoding='utf-8')
    temp.replace(md)
    write_csv(folder/'synthese.csv',summaries)
    write_csv(folder/'parcours.csv',detail)
