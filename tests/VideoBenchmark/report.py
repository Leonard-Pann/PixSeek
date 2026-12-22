"""Regenerate the French Markdown report and flat tables from completed trials only."""
import csv
import json
from collections import Counter, defaultdict
from datetime import datetime
from statistics import mean
from pathlib import Path

from lab import CONFIG, GAIN, MODES, OUT, ROOT, TARGET, FLOOR
from study import alternatives, replay, shortlist, ANCHORS

REPORT = ROOT/'docs/ALGO_COMPRESSION_VIDEO_HYPERPARAMETRE.md'
PREFIX = '# Calibration de la compression vidéo de PixSeek'
lines = []
add = lines.append


def table(head, rows):
    add('| ' + ' | '.join(head.split('|')) + ' |')
    add('|'+'---|'*len(head.split('|')))
    for row in rows:
        add('| ' + ' | '.join(str(v).replace('|',r'\|') for v in row) + ' |')
    add('')


def avg(vals):
    nums = [x for x in vals if x is not None]
    return f'{mean(nums):.2f}' if nums else '—'


def groups(rows,key):
    bins = defaultdict(list)
    for r in rows:
        bins[key(r)].append(r)
    return sorted(bins.items())


def csvfile(name,rows):
    if not rows:
        return
    path = OUT/(name+'.csv')
    with path.with_suffix('.tmp').open('w',encoding='utf-8-sig',newline='') as f:
        writer = csv.DictWriter(f,fieldnames=rows[0],delimiter=';')
        writer.writeheader()
        writer.writerows(rows)
    path.with_suffix('.tmp').replace(path)


def false_positive(r):
    f = r.get('final',{})
    return 'full_score' in f and (f['full_score']<TARGET[r['mode']] or f['full_low']<FLOOR[r['mode']])


def total(r):
    return r.get('search',0)+r.get('final',{}).get('seconds',0)


def summary(rs):
    passed = [r for r in rs if r.get('best') and not r.get('error')]
    done = [r['final'] for r in rs if 'final' in r]
    valid = [r for r in rs if 'search' in r and 'error' not in r]
    savings = sum(r['saved'] for r in rs)
    size = sum(data[r['id']]['size'] for r in rs)
    return [len(rs),len(passed),sum(0<=r['best']['margin']<=.5 for r in passed),
            avg(r['search'] for r in valid),avg(r['best']['q'] for r in passed),
            avg(r['best']['score'] for r in passed),avg(r['best']['low'] for r in passed),
            avg(f['encode'] for f in done),avg(total(r) for r in valid),avg(r['budget'] for r in valid),
            sum(r['saved']>0 for r in rs),f'{savings/1e6:.2f}',f'{100*savings/size:.2f}']


HEADER = 'Cas|Seuils OK|m ≤ 0,5|Recherche s|q|S|P10|Enc. s|Total s|B s|Gardés|Gain Mo|Gain %'


def row_detail(r):
    b = r.get('best') or (r.get('trials') or [{}])[-1]
    f = r.get('final',{})
    size = data[r['id']]['size']
    return [r['id'],r['enc'],MODES[r['mode']],','.join(str(t['q']) for t in r['raw']),
            r.get('stop','erreur'),avg([r.get('search')]),(r.get('best') or {}).get('q','—'),
            avg([b.get('score')]),avg([b.get('low')]),avg([b.get('margin')]),avg([f.get('encode')]),
            f'{size/1e6:.2f}',avg([f['bytes']/1e6] if f else []),f"{100*r['saved']/size:.2f}"]


def paired(ref,selected):
    baseline = {(r['enc'],r['mode'],r['id']):r for r in ref}
    pairs = []
    for (enc,m),rs in groups(selected,lambda r:(r['enc'],r['mode'])):
        b = [r for r in rs if data[r['id']]['split']=='validation']
        if len(b)!=15:
            continue
        a = [baseline[enc,m,r['id']] for r in b]
        def viable(rows):
            if any('error' in r for r in rows):
                return False
            for lo,hi in [(0,60),(60,300),(300,600)]:
                part = [r for r in rows if lo<data[r['id']]['duration']<=hi]
                if part and sum(total(r)-r['budget'] for r in part)>0:
                    return False
            return True
        p = b[0]['params']
        delta = sum(y['saved']-x['saved'] for x,y in zip(a,b))
        if not viable(b):
            decision = 'budget ou erreur'
        elif delta>0:
            decision = 'gain supérieur'
        elif delta==0:
            decision = 'égalité'
        else:
            decision = 'gain inférieur'
        pairs.append([enc,MODES[m],p['q0'],p['step'],p['base'],p['speed'],p['reserve'],p['limit'],
                      p['tol'],f'{delta/1e6:+.2f}',avg(total(r) for r in a),avg(total(r) for r in b),
                      sum(r['saved']>0 for r in b),decision])
    if pairs:
        add('### Comparaison appariée sur les quinze vidéos de validation\n')
        add('Δ Mo mesure les octets supplémentaires gagnés par rapport à la référence sur les mêmes vidéos. '
            'Le budget est contrôlé séparément dans chaque tranche de durée représentée. '
            'Cette comparaison précède le contrôle intégral. Pour les gains corrigés, utiliser le tableau de validation.\n')
        table('Encodeur|Mode|q₀|p|Base|s|Réserve|Max|Tolérance|Δ Mo|Réf. s|Sélection s|Gardés|Gain brut',pairs)


def holdout(ref,selected):
    results = {}
    for path in (OUT/'holdout').glob('*.json'):
        check = json.loads(path.read_bytes())
        for series,name,size in check['decisions']:
            results[series,name] = check
    if not results:
        return
    add('## Contrôle intégral de toutes les sorties retenues en validation\n')
    add('Le lot de validation compte quinze fichiers distincts. Les deux politiques sont figées avant cet audit. '
        'Chaque couple source/réglage identique ne nécessite qu’un contrôle. Le banc réutilise les audits existants '
        'ou reproduit le MKV avec les mêmes paramètres. Les réencodages peuvent différer légèrement, '
        'notamment en matériel. Le tableau comptabilise le gain de la décision initiale uniquement si la qualité '
        'intégrale est suffisante et si le nouveau fichier atteint lui aussi le gain minimal. '
        'Les copies valent zéro et les lignes incomplètes ne permettent pas de conclure. '
        'Les valeurs sont calculées sur les octets cumulés des quinze sources, sans pondération par nombre de fichiers. '
        'Le journal [validation.csv](../artifacts/VideoBench/validation.csv) indique les écarts de taille, les scores et les temps.\n')
    rows = []
    details = []
    for (enc,m,series),rs in groups([r for r in ref+selected if data[r['id']]['split']=='validation'],
                                    lambda r:(r['enc'],r['mode'],r['series'])):
        source = sum(data[r['id']]['size'] for r in rs)
        saved = sum(r['saved'] for r in rs)
        kept = [r for r in rs if r['saved']]
        checked = false = passed = net = outside = 0
        largest = max(rs,key=lambda t:data[t['id']]['size'])['id']
        for r in kept:
            i = r['id']
            audit = results.get((series,f'{i:02}-{enc}-{m}.json'))
            if not audit or 'final' not in audit:
                continue
            checked += 1
            f = audit['final']
            failed = f['full_score']<TARGET[m] or f['full_low']<FLOOR[m]
            false += int(failed)
            valid = not failed and (1-f['bytes']/data[i]['size'])>=GAIN[m]
            if valid:
                passed += 1
                net += r['saved']
                if i!=largest:
                    outside += r['saved']
            details.append(dict(serie=series,id=i,encodeur=enc,mode=MODES[m],q=r['best']['q'],
                                S=r['best']['score'],P10=r['best']['low'],S_integral=f['full_score'],
                                P10_integral=f['full_low'],faux_accord=failed,accepte=valid,
                                taille_initiale=r['final']['bytes'],taille_auditee=f['bytes'],
                                mesure_reutilisee=audit['reused'],audit_s=f['audit_s'],gain_verifie=r['saved'] if valid else 0))
        rows.append([enc,MODES[m],series,len(kept),checked,false,passed,f'{100*saved/source:.2f}',
                     f'{100*net/source:.2f}' if checked==len(kept) else '—',f'{net/1e6:.2f}',
                     f"{100*outside/(source-data[largest]['size']):.2f}" if checked==len(kept) else '—'])
    add('La dernière colonne retire le fichier le plus lourd du numérateur et du dénominateur. '
        'La série reference applique les paramètres initiaux, selected les paramètres issus de la calibration.\n')
    table('Encodeur|Mode|Série|Gardés|Audités|Faux|Validés|Gain initial %|Gain vérifié %|Mo validés|Vérifié sans le plus lourd %',rows)
    csvfile('validation',details)
    if not (OUT/'holdout-complete.json').exists():
        return
    add('### Effet d’une marge de sécurité après la recherche\n')
    add('Analyse exploratoire conduite après lecture de la validation. Le filtre ci-dessous rejette une décision '
        'si min(S − T, P10 − P) est inférieur à la marge demandée. Il ne relance aucun encodage. '
        'Le temps de recherche ne change donc pas. Les quatre encodeurs sont regroupés et une même source '
        'peut apparaître plusieurs fois. Les colonnes de gain expriment la moyenne sur les quatre encodeurs '
        'pour les quinze fichiers, copies incluses. Un zéro observé sur quelques cas ne garantit pas la fiabilité du filtre.\n')
    rows = []
    denom = sum(d['size'] for d in data.values() if d['split']=='validation')*len(CONFIG)
    for (s,m),sub in groups(details,lambda d:(d['serie'],d['mode'])):
        j = MODES.index(m)
        for margin in (0,.25,.5,1,1.5,2):
            kept = [d for d in sub if min(d['S']-TARGET[j],d['P10']-FLOOR[j])>=margin]
            verified = sum(d['gain_verifie'] for d in kept)
            rows.append([s,m,margin,len(kept),sum(d['faux_accord'] for d in kept),
                         sum(d['accepte'] for d in kept),f'{100*verified/denom:.2f}'])
    table('Série|Mode|Marge min.|Gardés|Faux|Validés|Gain moyen vérifié %',rows)


def technical(ref):
    def key(r):
        x = data[r['id']]
        side = min(x['w'],x['h'])
        return (r['enc'],'SD' if side<720 else 'HD' if side<1080 else 'FHD' if side<2160 else 'UHD',
                10 if '10' in x['pix'] else 8,'≥ 50' if x['fps']>=50 else '< 50')
    add('### Résolution, profondeur et cadence en référence\n')
    add('Les trois modes sont regroupés. Les classes de définition se fondent sur le côté court.\n')
    table('Encodeur|Classe|Bits|ips|'+HEADER,
          [[*k,*summary(rs)] for k,rs in groups(ref,key)])


def overview(ref,selected):
    if len(ref)!=720:
        return
    add('## Synthèse sur les 60 vidéos\n')
    add('Chaque ligne porte sur les mêmes 60 entrées. Le gain net est la somme des économies divisée par '
        'la taille totale des entrées. Les faux accords sont signalés séparément. '
        'Les décisions de conservation simulent l’application avec ses seuls contrôles sur extraits.\n')
    for label,items in [('Référence',ref),('Sélection',selected)]:
        rows = []
        for (enc,m),rs in groups(items,lambda r:(r['enc'],r['mode'])):
            if len(rs)!=60:
                continue
            checked = [r for r in rs if 'full_score' in r.get('final',{})]
            rows.append([enc,MODES[m],*summary(rs),f'{sum(map(false_positive,checked))}/{len(checked)}'])
        if rows:
            add('### '+label+' sur le corpus complet\n')
            table('Encodeur|Mode|'+HEADER+'|Faux / audités',rows)
    add('### Coût du budget initial selon la définition\n')
    add('Ces lignes regroupent les modes de référence. Deux groupes séparent les vidéos courtes UHD et non UHD. '
        'La colonne s maximal donne la limite arithmétique qui couvrirait les temps observés, '
        'soit durée moyenne divisée par (temps moyen − base). ∞ correspond à un temps déjà couvert par la base. '
        'Ces limites sont descriptives. Modifier le budget peut autoriser des essais supplémentaires et déplacer la limite. '
        'La colonne Essai unique dénombre les recherches terminées après un essai à cause du budget.\n')
    def band(r):
        x = data[r['id']]
        if x['duration']<=60:
            return 'UHD ≤ 60 s' if min(x['w'],x['h'])>1080 else '≤ FHD ≤ 60 s'
        return '1 à 5 min' if x['duration']<=300 else '5 à 10 min'
    rows = []
    for (enc,b),rs in groups(ref,lambda r:(r['enc'],band(r))):
        ok = [r for r in rs if 'error' not in r]
        if not ok:
            continue
        d = mean(data[r['id']]['duration'] for r in ok)
        t = mean(total(r) for r in ok)
        budget = mean(r['budget'] for r in ok)
        rows.append([enc,b,len(ok),f'{d:.2f}',f'{t:.2f}',f'{budget:.2f}',f'{t-budget:+.2f}',
                     sum(r['stop']=='budget' and len(r['raw'])==1 for r in ok),
                     *[f'{d/(t-base):.2f}' if t>base else '∞' for base in (5,10,15)]])
    table('Encodeur|Tranche|n|D s|Réel s|B s|Écart s|Essai unique|s maximal base 5|base 10|base 15',rows)


def export(results,screen):
    trials,finals = [],[]
    for r in results:
        if 'reused' in r:
            continue
        common = dict(serie=r['series'],id=r['id'],lot=data[r['id']]['split'],encodeur=r['enc'],
                      mode=MODES[r['mode']],profil=r['profile'],gop=r['gop'],extraits=json.dumps(r['geometry']),
                      parametres=json.dumps(r['params']))
        for j,t in enumerate(r['raw']):
            trials.append(dict(common,iteration=j+1,q=t['q'],encodage_s=t['encode'],vmaf_s=t['scoring'],
                               essai_s=t['seconds'],octets_utiles=t['bytes'],mkv=t['container'],S=t['score'],P10=t['low']))
        f = r.get('final',{})
        b = r.get('best') or {}
        finals.append(dict(common,arret=r.get('stop'),q=b.get('q'),S=b.get('score'),P10=b.get('low'),
                           marge=b.get('margin'),recherche_s=r.get('search'),encodage_s=f.get('encode'),
                           final_controles_s=f.get('seconds'),budget_s=r.get('budget'),entree=data[r['id']]['size'],
                           mkv=f.get('bytes'),gain=r['saved'],audit_s=f.get('audit_s'),S_integral=f.get('full_score'),
                           P10_integral=f.get('full_low'),gpu=r.get('gpu'),erreur=r.get('error')))
    csvfile('iterations',trials)
    csvfile('fichiers',finals)
    csvfile('profils',[{k:t.get(k) for k in ('id','enc','profile','gop','q','encode','scoring','seconds','bytes',
                                              'container','score','low','error')} for t in screen])
    csvfile('corpus',list(data.values()))


def screening(screen):
    add('## Qualités initiales et profils physiques\n')
    if set(ANCHORS).issubset({t['id'] for t in screen}) and sum(not t.get('extension') for t in screen)>=363:
        estimates = []
        for enc in CONFIG:
            for mode in range(3):
                try:
                    q = shortlist(enc,mode,screen)
                except ValueError:
                    continue
                qs,lo,hi,step,profile = CONFIG[enc]
                items = [t for t in screen if t['enc']==enc and t['profile']==profile
                         and t['gop']==4 and t['q']==q and 'score' in t]
                hit = sum(t['score']>=TARGET[mode] and t['low']>=FLOOR[mode] for t in items)
                estimates.append([enc,MODES[mode],qs[mode],q,step,avg(t['score'] for t in items),
                                  avg(t['low'] for t in items),f'{hit}/{len(items)}','oui' if q in (lo,hi) else 'non'])
        add('### Points de départ à tester sur des vidéos complètes\n')
        add('Ces candidats proviennent des trois sources de criblage. Un q en borne ou un faible nombre '
            'de succès invite à élargir le domaine avant déploiement.\n')
        table('Encodeur|Mode|q₀ initial|q₀ candidat|p initial|S|P10|Succès|En borne',estimates)
    if any(t.get('extension') for t in screen):
        add('### Extension de la borne basse\n')
        add('Comparaison complémentaire des q 8, 5 et 2 avec le plus petit q de la grille initiale, à fenêtres '
            'identiques. Elle ne modifie pas les décisions de la campagne principale. Les coûts sont calculés '
            'sur les paquets utiles uniquement. Cette série a partagé les ressources avec le début de la référence.\n')
        lower = []
        for enc in CONFIG:
            short = [t for t in screen if t['enc']==enc and t['profile']==CONFIG[enc][-1] and t['gop']==4 and 'score' in t]
            base = min((t['q'] for t in short if not t.get('extension')),default=None)
            orig = {t['id']:t for t in short if t['q']==base}
            for q in (base,8,5,2):
                group = [t for t in short if t['q']==q and t['id'] in orig]
                if not group:
                    continue
                ratio = sum(t['bytes'] for t in group)/sum(orig[t['id']]['bytes'] for t in group)
                lower.append([enc,q,len(group),avg(t['score'] for t in group),avg(t['low'] for t in group),
                              sum(t['score']>=98 and t['low']>=96 for t in group),
                              avg(t['bytes']/1000 for t in group),f'{100*(ratio-1):+.1f}'])
        table('Encodeur|q|n|S|P10|OK PL|ko utiles|Surcoût %',lower)
    add('Deux fenêtres centrales de 0,5 s chacune avec contexte sur les sources 6, 2 et 9. '
        'Les octets utiles excluent les marges, le son et le conteneur. Chaque ligne agrège uniquement les mesures disponibles. '
        'Les profils sont testés au q initial du mode Quality. À q identique, la qualité peut changer. '
        'Le GOP 2/4/8 ne peut pas être départagé sur des fenêtres de 1,25 s séparées par une image clé.\n')
    rows = []
    for (enc,p,g),rs in groups([r for r in screen if r['q']==CONFIG[r['enc']][0][1]],
                                lambda r:(r['enc'],r['profile'],r['gop'])):
        ok = [r for r in rs if 'score' in r]
        rows.append([enc,p,g,len(ok),len(rs)-len(ok),avg(t['encode'] for t in ok),avg(t['scoring'] for t in ok),
                     avg(t['score'] for t in ok),avg(t['low'] for t in ok),avg(t['bytes']/1e3 for t in ok),
                     sum(t['score']>=94 and t['low']>=90 for t in ok)])
    add('Lecture des profils dans l’ordre des champs séparés par des barres obliques. NVENC indique preset, '
        'anticipation, AQ spatiale, AQ temporelle et multipasse (0 désactivé, 1 quart, 2 pleine résolution). '
        'x265 indique preset et pools. VP9 indique deadline, cpu-used, threads, row-mt, tile-columns et lag.\n')
    if rows:
        table('Encodeur|Profil|GOP s|n|Erreurs|Enc. s|VMAF s|S|P10|ko utiles|OK Quality',rows)
    rows = []
    for (enc,q),rs in groups([r for r in screen if r['profile']==CONFIG[r['enc']][-1] and r['gop']==4 and 'score' in r],
                              lambda r:(r['enc'],r['q'])):
        rows.append([enc,q,len(rs),avg(t['encode'] for t in rs),avg(t['seconds'] for t in rs),
                     avg(t['score'] for t in rs),avg(t['low'] for t in rs),avg(t['bytes']/1e3 for t in rs),
                     *[sum(t['score']>=T and t['low']>=P for t in rs) for T,P in zip(TARGET,FLOOR)]])
    if rows:
        table('Encodeur|q|n|Enc. s|Essai s|S|P10|ko utiles|OK PL|OK Quality|OK Best',rows)


def sensitivity(ref):
    add('## Sensibilité des règles de recherche\n')
    add('Rejeu sur la calibration uniquement, un paramètre à la fois. Une trajectoire est comptée seulement si tous '
        'ses q ont été mesurés pour cette source et ce profil. Les temps sont les sommes des durées observées, '
        'sans extrapolation des tailles finales. Le sous-échantillonnage relit les notes déjà calculées et ne mesure '
        'donc aucune accélération. Le dénominateur peut varier, ce qui interdit de classer les réglages sur ces moyennes seules. '
        'Détail par encodeur et mode dans [rejeux.csv](../artifacts/VideoBench/rejeux.csv).\n')
    bins = defaultdict(list)
    attempted = Counter()
    detailed = []
    for r in ref:
        row = data[r['id']]
        if row['split']!='calibration' or 'error' in r:
            continue
        for key,value,p in alternatives(row,r['enc'],r['mode']):
            attempted[key,value] += 1
            alt = replay(row,r,p)
            if alt is None:
                continue
            bins[key,value].append(alt)
            b = alt['best'] or {}
            detailed.append(dict(id=r['id'],encodeur=r['enc'],mode=MODES[r['mode']],parametre=key,valeur=value,
                                 essais=len(alt['trials']),recherche_s=alt['search'],budget_s=alt['budget'],q=b.get('q'),
                                 score=b.get('score'),p10=b.get('low'),marge=b.get('margin'),arret=alt['stop']))
    csvfile('rejeux',detailed)
    rows = []
    for (key,value),items in sorted(bins.items()):
        ok = [a['best'] for a in items if a['best']]
        rows.append([key,value,f'{len(items)}/{attempted[key,value]}',avg(len(a['trials']) for a in items),
                     avg(a['search'] for a in items),avg(a['budget'] for a in items),
                     sum(a['stop']=='budget' for a in items),len(ok),avg(b['score'] for b in ok),
                     avg(b['margin'] for b in ok)])
    if rows:
        table('Paramètre|Valeur|Rejoués|Essais|Recherche s|B s|Arrêts budget|Seuils OK|S|Marge',rows)


def report():
    global data
    data = {x['id']:x for x in [json.loads(p.read_bytes()) for p in sorted(OUT.glob('input-*.json'))]}
    screen = [json.loads(p.read_bytes()) for p in sorted((OUT/'screen').glob('*.json'))]
    results = [json.loads(p.read_bytes()) for p in sorted(OUT.glob('*/*.json'))
               if p.parent.name not in ('screen','pilot','smoke','holdout') and not p.parent.name.startswith('tmp')]
    ref = [r for r in results if r['series']=='reference']
    selected = [r for r in results if r['series']=='selected']
    real = [r for r in results if 'reused' not in r]
    trials = sum(len(r['raw']) for r in real)
    audits = [r for r in real if 'full_score' in r.get('final',{})]
    errors = [r for r in real if 'error' in r]
    export(results,screen)
    add(PREFIX+'\n')
    complete = len(ref)==len(selected)==720 and (OUT/'complete.json').exists() and (OUT/'holdout-complete.json').exists()
    status = 'Campagne terminée' if complete else 'Résultats intermédiaires'
    extra_audits = [json.loads(p.read_bytes()) for p in (OUT/'holdout').glob('*.json')]
    new = sum('final' in a and not a.get('reused') for a in extra_audits)
    add(f"**{status} · {datetime.now():%d/%m/%Y à %H:%M} (heure locale).** "
        f"{len(data)} vidéos, {len(real)} recherches physiques. "
        f"{len(ref)}/720 recherches de référence et {len(selected)}/720 décisions après sélection. "
        f"{trials} itérations de recherche mesurées, {sum('score' in r for r in screen)} essais isolés réussis, "
        f"{sum('final' in r for r in real)} encodages intégraux contrôlés pendant la recherche, "
        f"{new} reproductions complémentaires et {len(audits)+new} audits VMAF intégraux au total. "
        f"{len(errors)} erreurs de parcours et {sum('error' in r for r in screen)} erreurs de profil.\n")
    add('Les résultats proviennent de cette machine uniquement. Les comparaisons entre encodeurs exigent les mêmes '
        'vidéos dans chaque cellule. Une cellule incomplète ne suffit pas pour modifier les réglages de PixSeek. '
        'Aucune évaluation visuelle humaine en aveugle n’a été réalisée. Le terme Perceptual Lossless désigne une cible.\n')
    start = '<!-- analyse locale -->'
    end = '<!-- fin analyse locale -->'
    if REPORT.exists():
        old = REPORT.read_text(encoding='utf-8')
        if start in old and end in old:
            add(start+old.split(start,1)[1].split(end,1)[0]+end+'\n')
    overview(ref,selected)
    holdout(ref,selected)
    add('## Décisions par encodeur et par mode\n')
    paired(ref,selected)
    add('Les cibles S/P10 valent 98/96 pour Perceptual Lossless (PL), 94/90 pour Quality et 86/80 pour Best Compression. '
        'Les gains minimaux sont respectivement de 5, 10 et 15 %. Le tableau distingue la réussite des deux seuils '
        'et la convergence à 0,5 point. Seules les sorties intègres et assez petites génèrent un gain. '
        'Les copies comptent pour zéro. Les gains sont pondérés par les octets source, en Mo décimaux. '
        'Les temps sont des moyennes hors erreurs. La recherche inclut détection de la chronologie, préparation, '
        'encodages et notation. Enc. mesure le MKV complet avec audio sur les seuls succès. Total ajoute aux recherches '
        'la production et les contrôles éventuels, hors audit VMAF intégral. q, S et P10 portent sur les essais retenus.\n')
    for name,subset in [('Référence',ref),('Après sélection',selected)]:
        if subset:
            add('### '+name+'\n')
            table('Lot|Encodeur|Mode|'+HEADER,
                  [[s,e,MODES[m],*summary(rs)] for (s,e,m),rs in groups(subset,lambda r:(data[r['id']]['split'],r['enc'],r['mode']))])
    add('### Budgets par durée\n')
    def key(r):
        d = data[r['id']]['duration']
        return r['series'],r['enc'],('≤ 60 s' if d<=60 else '61–300 s' if d<=300 else '> 300 s')
    table('Série|Encodeur|Durée|'+HEADER,[[s,e,k,*summary(rs)] for (s,e,k),rs in groups(ref+selected,key)])
    technical(ref)
    add('### Réglages candidats\n')
    add('Le balayage q₀ couvre ±2 pas par demi-pas, arrondis au supérieur en cas de demi-entier et bornés. '
        'Les trois sources de calibration 6, 2 et 9 proposent chacune le q admissible le plus économe ou, à défaut, '
        'la meilleure marge. Leur médiane initialise six variantes. Les variantes step0, step1 et step2 testent '
        '0,5×, 1× et 1,5× le pas. La variante rapide réduit le plafond à trois essais et la réserve à 5 %, double s, '
        'prend une base de 5 s et une tolérance de 1. La variante précise utilise six essais, 25 %, s/2, 15 s et 0,25. '
        'La variante profil remplace les options fixes par un concurrent au même q₀ candidat. Parmi les profils dont '
        'le temps cumulé est au plus le double du témoin à q commun en Quality, le banc maximise le nombre de succès '
        'puis minimise les déficits cumulés et les octets. Les fichiers 1, 6, 9, 11, 41 et 51 départagent ensuite '
        'les six variantes et la référence sur les octets gagnés sous budget '
        'moyen dans chaque tranche, puis les succès et le temps de recherche. Sans variante viable, la référence sert de témoin. '
        'Les décisions identiques sont réutilisées. Les quinze sources de validation restent hors sélection.\n')
    choices = []
    for p in sorted(OUT.glob('choice-*.json')):
        enc,m = p.stem.removeprefix('choice-').rsplit('-',1)
        d = json.loads(p.read_bytes())
        choices.append([enc,MODES[int(m)],d['q'],d['challenger'],d['name'],d['objectives'][d['name']][0]])
    if choices:
        table('Encodeur|Mode|q₀ candidat|Profil concurrent|Politique|Gain calibration en octets, −1 si non viable',choices)
    else:
        add('Aucun gagnant sélectionné à ce stade.\n')
    extra = [r for r in results if r['series'] not in ('reference','selected')]
    if extra:
        table('Série|Encodeur|Mode|'+HEADER,[[s,e,MODES[m],*summary(rs)] for (s,e,m),rs in
              groups(extra,lambda r:(r['series'],r['enc'],r['mode']))])
    add('## Détail des recherches de référence\n')
    add('Si aucun q n’est retenu, les trois notes concernent le dernier essai. Un tiret indique une valeur non mesurée. '
        'Les séquences de q se lisent de gauche à droite.\n')
    table('ID|Encodeur|Mode|q essayés|Arrêt|Recherche s|q retenu|S|P10|Marge|Enc. s|Source Mo|MKV Mo|Gain %',
          [row_detail(r) for r in ref])
    add('## Audits intégrés aux recherches, avant le contrôle complémentaire\n')
    add('Le contrôle du banc découpe toutes les images du fichier en blocs consécutifs de 1 s, dernier bloc inclus. '
        'Il applique les mêmes seuils aux minima et moyennes de ces blocs. Un échec indique un passage manqué par '
        'les extraits selon cette définition plus sévère. Le contrôle porte sur les fichiers sources 2, 4, 8 et 16 '
        'en référence et une sélection d’essais supplémentaires. Il ne modifie pas les décisions simulées de PixSeek. '
        f"**Faux accords détectés sur les {len(audits)} contrôles · {sum(map(false_positive,audits))}**. "
        f"Les cas démentis représentent {sum(r['saved'] for r in audits if false_positive(r))/1e6:.2f} Mo "
        "de gains théoriques cumulés sur les essais audités. Ce ratio n’est pas une estimation du corpus entier.\n")
    if audits:
        table('Série|ID|Encodeur|Mode|S extraits|P10 extraits|S intégral|P10 intégral|Audit s|Faux accord',
              [[r['series'],r['id'],r['enc'],MODES[r['mode']],avg([r['best']['score']]),avg([r['best']['low']]),
                avg([r['final']['full_score']]),avg([r['final']['full_low']]),avg([r['final']['audit_s']]),
                'oui' if false_positive(r) else 'non'] for r in audits])
    screening(screen)
    sensitivity(ref)

    add('## Corpus et reproductibilité\n')
    a = list(data.values())
    add(f"{sum(v['size'] for v in a)/1e9:.3f} Go, {sum(v['duration'] for v in a)/60:.2f} min. "
        f"{sum(min(v['w'],v['h'])>=2160 for v in a)} vidéos UHD, {sum('10' in v['pix'] for v in a)} en 10 bits, "
        f"{sum(v['fps']>=50 for v in a)} à haute cadence et {sum(v['w']<v['h'] for v in a)} verticales. "
        "Chaque entrée provient d’un fichier distinct de Wikimedia Commons. Les liens donnent accès aux crédits et licences. "
        "Les fichiers sont transcodés pour varier les formats avec une cadence fixe et, le cas échéant, un son stéréo. "
        "La profondeur de sortie ne garantit pas une captation native en 10 bits. Les résultats incluent les effets "
        "de cette recompression préalable. Le corpus ne valide ni le HDR, ni les cadences variables générales, "
        "ni les sous-titres ou pistes audio multiples. Les fichiers dont l’ID est divisible par quatre forment le lot de validation.\n")
    counts = Counter(v['codec'] for v in a)
    table('Codec entrant|Effectif|Conteneurs',[[c,n,', '.join(sorted(set(Path(v['file']).suffix for v in a if v['codec']==c)))]
                                       for c,n in counts.most_common()])
    table('ID|Lot|Source et licence|Entrée|Codec|Pixels|ips|Bits|Audio|Durée s|Mo',
          [[v['id'],v['split'],f"[{v['title'].replace('[','(').replace(']',')')}]({v['source']})",v['file'],v['codec'],
            f"{v['w']}×{v['h']}",v['fps'],10 if '10' in v['pix'] else 8,v['audio'],round(v['duration'],2),
            round(v['size']/1e6,2)] for v in a])
    add('## Conditions et limites\n')
    add('Windows, Core i5-12400, 12 processeurs logiques, RTX 5070, pilote 621.47. FFmpeg PixSeek 8.1.2. '
        'QSV a échoué à l’ouverture MFX (−9), AMF au chargement de amfrt64.dll. Aucun appareil VA-API ou MediaCodec testé. '
        'Aucune conclusion sur ces plateformes. Le GPU a été observé entre charge faible et saturation. '
        'Les premiers parcours réalisés pendant la préparation et l’extension des bornes ont été archivés et relancés. '
        'Les mesures uniques incluent le coût de lancement des processus. '
        'Le journal conserve les relevés de charge GPU au début des recherches.\n')
    add('Le banc suit la [spécification](ALGO_COMPRESSION_VIDEO.md). Chaque recherche assemble les fenêtres non compressées '
        'en Y4M à la résolution de l’entrée avec une image clé forcée à chaque début. Les contextes sont inclus dans le temps '
        'mais retirés des scores et des octets de paquets. Les PTS sont contrôlés, puis normalisés à cadence constante pour la comparaison. '
        'La lecture des MPEG-TS est séquentielle pour éviter les sauts de groupes d’images lors des recherches. '
        'Les MP4 AAC aux horodatages irréguliers utilisent aresample=async=1 avant Opus. '
        'Le premier passage avait échoué cinq fois sur la piste de la vidéo 6 et une fois sur les fenêtres de la vidéo 40. '
        'Ces mesures sont conservées sous artifacts/VideoBench/pilot/avant-correction, hors des agrégats. '
        'Les deux images sont redimensionnées en bicubique au même format 1080 ou 2160 selon leur petit côté. '
        'Les [modèles VMAF v1.0.16](https://github.com/Netflix/vmaf/blob/master/resource/doc/models_v1.md) '
        '3H et 1,5H sont utilisés, avec leurs variantes HFR à 50–60 ips. La durée identique des images utiles donne '
        'une moyenne arithmétique et un percentile au rang supérieur. S pondère le pire extrait à 70 % et la moyenne à 30 %. '
        'La marge est le minimum des deux écarts aux seuils. Les tailles de sélection sont les sommes des paquets utiles.\n')
    add('Le budget vaut base + durée/s. La réserve extrapole le coût moyen des encodages courts, démarrage inclus, '
        'avec 15 % de sécurité par défaut, 1 s de finalisation et 0,02 s par seconde et par piste audio. '
        'Ces deux dernières constantes restent des hypothèses. Le contrôle final vérifie trames, PTS, durée à 250 ms près, '
        'format, dimensions, pistes Opus et décodage. Il ne prouve pas la synchronisation perceptive. '
        'Seuls les journaux sont conservés après contrôle. Aucun original n’est remplacé.\n')
    if errors:
        table('Série|ID|Encodeur|Erreur',[[r['series'],r['id'],r['enc'],r['error'].splitlines()[0][:130]] for r in errors])
    add('Le [manifeste](../tests/VideoBenchmark/sources.json) et le [mode opératoire](../tests/VideoBenchmark/README.md) '
        'accompagnent le banc. Les données locales sont disponibles dans [corpus.csv](../artifacts/VideoBench/corpus.csv), '
        '[iterations.csv](../artifacts/VideoBench/iterations.csv), [fichiers.csv](../artifacts/VideoBench/fichiers.csv) '
        'et [profils.csv](../artifacts/VideoBench/profils.csv). Les JSON contiennent les mesures par image. '
        'Ces artefacts sont ignorés par Git.\n')
    if REPORT.exists() and REPORT.stat().st_size and not REPORT.read_text(encoding='utf-8').startswith(PREFIX):
        raise ValueError('Le rapport contient un autre document')
    tmp = REPORT.with_suffix('.md.tmp')
    tmp.write_text('\n'.join(lines),encoding='utf-8')
    tmp.replace(REPORT)


if __name__ == '__main__':
    report()
