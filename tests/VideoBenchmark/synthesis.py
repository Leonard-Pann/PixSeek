"""Read-only recalculation from PixSeek archives. No FFmpeg invocations."""
import csv
import json
from statistics import mean, median
from pathlib import Path
from collections import defaultdict

from bench import load_row
from lab import CONFIG, GAIN, OUT, ROOT
from targets import score, WORK
from search import optimize
from study import profiles, alternatives

T = (91,86,82)
D = {i:load_row(i) for i in range(1,61)}
OUTDIR = OUT.parent/'VideoScores'
DOC = ROOT/'docs/ALGO_COMPRESSION_VIDEO_SYNTHESE_91_86_82.md'
NAMES = dict(zip(CONFIG,['AV1 NVENC','HEVC NVENC','x265','VP9']))
lines = []


def f(x):
    return f'{x:.2f}'.replace('.',',') if isinstance(x,float) else str(x)


def avg(values):
    seq = list(values)
    return float(mean(seq)) if seq else '—'


def table(head, rows):
    fields = head.split('|')
    lines.extend(['| '+' | '.join(fields)+' |','|'+'---|'*len(fields)])
    for row in rows:
        assert len(row)==len(fields), row
        lines.append('| '+' | '.join(map(f,row))+' |')
    lines.append('')


def csvfile(name,rows):
    with (OUTDIR/(name+'.csv')).open('w',encoding='utf-8-sig',newline='') as fp:
        w=csv.DictWriter(fp,fieldnames=rows[0],delimiter=';')
        w.writeheader()
        w.writerows(rows)


def paragraph(s):
    lines.extend([s,''])


def load(p):
    return json.loads(p.read_bytes())


def gains(items,mode):
    net=[]
    for i,output in items:
        size=D[i]['size']
        diff=size-output['bytes'] if output else 0
        net.append((size,diff if diff>=GAIN[mode]*size else 0))
    return [sum(d>0 for _,d in net),100*mean(d/s for s,d in net),
            100*sum(d for _,d in net)/sum(s for s,_ in net),sum(d for _,d in net)/1e6]


def visual():
    allclips=defaultdict(list)
    for p in sorted(WORK.rglob('qp*.json')):
        r=load(p)
        i=int(r['source'][:2])
        assert r['sha256_source']==D[i]['sha256'] and not r['extra']
        assert r['frames']==len(r['scores']) and r['pix']=='yuv420p10le'
        assert p.with_suffix('.mkv').stat().st_size==r['bytes']
        assert all(abs(v-r[k])<1e-8 for k,v in score(r['scores']).items())
        allclips[i].append(r)
    assert set(allclips)==set(range(1,16))
    viewed = {v['sha256'] for p in WORK.glob('??/results.json') for v in load(p)}
    assert len(viewed)==180 and viewed.issubset({r['sha256'] for a in allclips.values() for r in a})
    paragraph('## 1. Les 15 vidéos évaluées visuellement · scores intégraux')
    paragraph(f"Les {sum(map(len,allclips.values()))} encodages archivés incluent les 180 versions de la grille visuelle et les essais intermédiaires. "
              "Pour chaque source et cible, je retiens le plus petit MKV dont le score intégral atteint le seuil exact. "
              "Les cibles inscrites dans les noms de fichiers et la tolérance de la grille visuelle ne servent pas à la sélection. "
              "La durée d’encodage est celle de cette unique sortie par source, avant le filtre de gain. "
              "Les temps de toutes les tentatives et du calcul VMAF intégral sont exclus. Cette sélection a posteriori connaît déjà les scores.")
    rows=[]
    detail=[]
    for m,t in enumerate(T):
        picks=[]
        for i,rs in sorted(allclips.items()):
            best=min((r for r in rs if r['S']>=t),key=lambda r:(r['bytes'],-r['S']))
            picks.append((i,best))
            detail.append(dict(id=i,cible=t,QP=best['qp'],S=best['S'],M=best['M'],P10=best['P10'],
                               entree=D[i]['size'],sortie=best['bytes'],gain_net_octets=round(gains([(i,best)],m)[3]*1e6),
                               encodage_s=best['encode_s'],VMAF_s=best['vmaf_s'],sha256=best['sha256']))
        qs=[r['qp'] for _,r in picks]
        rows.append([t,avg(r['S'] for _,r in picks),f'{median(qs)} ({min(qs)}–{max(qs)})',*gains(picks,m),
                     avg(r['encode_s'] for _,r in picks),avg(r['vmaf_s'] for _,r in picks)])
    table('Seuil|S moyen|QP médian (min–max)|Gardés / 15|Moy. %|Lot %|Mo nets|Enc. s|VMAF s',rows)
    paragraph("AV1 NVENC P4, HQ, constqp, 10 bits, GOP 4 s, audio copié. Le QP de ce test n’est pas le CQ du mode VBR. "
              "Les 15 sources sont les ID 1 à 15, sans UHD. Les scores intégraux réemploient les modèles VMAF v1.0.16 du banc, "
              "avec le modèle HFR à 60 ips. La grille ne fournit pas de témoin VBR à audio et profondeur identiques. "
              "[Choix par vidéo](../artifacts/VideoScores/videos_15.csv).")
    csvfile('videos_15',detail)
    return allclips


def recalc(r):
    for t in r['raw']:
        t['new']=score([v for s in t['scores'] for v in s])['S']
    return r


def replay(r,p):
    # A single already aggregated score and a zero floor give margin S−T.
    cache={t['q']:dict(t,scores=[[t['new']]]) for t in r['raw']}
    return optimize(D[r['id']],r['enc'],dict(p,weight=1,floor=0),r['detect']+r['extract'],r['sample_s'],cache.get)


def initial(ref):
    paragraph('## 2. Premier essai des profils de référence et des variantes · 60 sources')
    paragraph('Chaque ligne utilise le premier essai des 60 recherches du mode indiqué. '
              'Les trois colonnes de réussite appliquent chaque nouveau seuil aux mêmes images. '
              'Les fenêtres PL sont plus nombreuses. Pour isoler q, comparer le même profil sur les fenêtres Q et B. '
              'Le temps du premier essai inclut la détection, la préparation, l’encodage et la notation des extraits. '
              'Les kbit/s ne concernent que les paquets vidéo utiles, sans audio. Un score trop haut suggère une marge de compression.')
    rows=[]
    for e in CONFIG:
        seen=set()
        for series,m in [('reference',j) for j in range(3)]+[('selected',j) for j in range(3)]:
            rs=[ref[i,e,m] if series=='reference' else recalc(load(OUT/series/f'{i:02}-{e}-{m}.json')) for i in D]
            ts=[r['raw'][0] for r in rs]
            profile=rs[0]['profile']
            assert all(r['profile']==profile and r['raw'][0]['q']==ts[0]['q'] for r in rs)
            key=(m==0,profile,ts[0]['q'])
            if key in seen:
                continue
            seen.add(key)
            rows.append([NAMES[e],profile,('PL','Q','B')[m],ts[0]['q'],avg(t['new'] for t in ts),
                         *[sum(t['new']>=target for t in ts) for target in T],
                         avg(r['detect']+r['extract']+r['raw'][0]['seconds'] for r in rs),
                         avg(t['bytes']*8*D[r['id']]['fps']/sum(map(len,t['scores']))/1000 for r,t in zip(rs,ts))])
    table('Encodeur|Profil (§5)|Fenêtres|q₀|S moyen|≥91 /60|≥86 /60|≥82 /60|Premier essai s|kbit/s',rows)
    paragraph('PL utilise 5, 8 ou 10 extraits et Q/B 4, 6 ou 8 selon la durée (≤ 60 s, ≤ 300 s, au-delà). '
              'L vaut 1 s puis 1,5 s au-delà de 300 s. Les marges de 0,5 s avant et 0,25 s après sont exclues des notes. '
              'Les mesures à pleine résolution utilisent le modèle 3H à 1080 ou 1,5H à 2160 selon le petit côté, avec HFR à 50–60 ips.')


def archived(ref):
    paragraph('## 3. Gains disponibles dans les anciens fichiers de référence · 60 sources')
    paragraph('Pour chaque vidéo et encodeur, je filtre les sorties complètes déjà chronométrées des deux anciennes recherches Quality et Best, '
              'dont les fenêtres sont identiques. Je conserve la plus petite dont le q retenu satisfait le nouveau score **sur ces extraits**. '
              'Les trois seuils utilisent le même ensemble de candidats. À défaut je compte zéro gain. '
              'Cette comparaison décrit ce qui est récupérable dans les archives. Elle ne prédit pas ce qu’une nouvelle recherche aurait produit. '
              'Les fichiers sans candidat ne sont ni des échecs démontrés du nouveau réglage, ni des encodages instantanés.')
    rows=[]
    decisions=[]
    for e in CONFIG:
        for m,t in enumerate(T):
            picked=[]
            for i in D:
                a,b=ref[i,e,1],ref[i,e,2]
                assert a['geometry']==b['geometry'] and a['raw'][0]['window']==b['raw'][0]['window']
                valid=[]
                for r in (a,b):
                    if 'final' not in r:
                        continue
                    q=r['best']['q']
                    s=next(x['new'] for x in r['raw'] if x['q']==q)
                    if s>=t:
                        valid.append(dict(r['final'],S=s,q=q))
                winner=min(valid,key=lambda v:v['bytes'],default=None)
                picked.append((i,winner))
                decisions.append(dict(id=i,encodeur=e,cible=t,octets_source=D[i]['size'],q=(winner or {}).get('q'),
                                      score_extraits=(winner or {}).get('S'),octets_MKV=(winner or {}).get('bytes'),
                                      encodage_s=(winner or {}).get('encode'),gain_net_octets=round(gains([(i,winner)],m)[3]*1e6)))
            hits=[r for _,r in picked if r]
            rows.append([NAMES[e],t,len(hits),avg(r['S'] for r in hits),*gains(picked,m),avg(r['encode'] for r in hits)])
    table('Encodeur|Seuil|Candidats /60|S extraits|Gardés /60|Moy. %|Lot %|Mo nets|Enc. s / candidat',rows)
    paragraph('Enc. s / candidat est la moyenne des encodages complets disponibles et admissibles avant filtrage de taille. '
              'Il n’existe pas ici de moyenne du temps de bout en bout sur 60 vidéos aux nouveaux seuils. '
              '[Détail des 720 décisions rétrospectives](../artifacts/VideoScores/candidats_60.csv).')
    csvfile('candidats_60',decisions)


def replays(ref):
    paragraph('## 4. Jusqu’où peut-on rejouer la recherche ?')
    paragraph('Je repars du q₀, du pas et du budget initiaux du mode correspondant. La nouvelle marge vaut S − cible. '
              'Un rejeu s’arrête comme incomplet dès qu’il demande un q absent du journal de la recherche. '
              'Les temps de recherche additionnent uniquement les mesures disponibles. « Final connu » exige une copie faute de succès '
              'ou un MKV mesuré au q choisi dans cette recherche. Les sous-groupes sont biaisés vers les arrêts précoces.')
    rows=[]
    sensitivity=[]
    for e in CONFIG:
        for m,t in enumerate(T):
            rs=[ref[i,e,m] for i in D]
            runs=[(r,replay(r,dict(r['params'],target=t))) for r in rs]
            ok=[(r,a) for r,a in runs if a]
            known=[(r,a) for r,a in ok if not a['best'] or ('final' in r and a['best']['q']==r['best']['q'])]
            p=rs[0]['params']
            rows.append([NAMES[e],t,p['q0'],p['step'],p['limit'],len(ok),len(known),
                         avg(len(a['trials']) for _,a in ok),avg(a['search'] for _,a in ok),
                         sum(bool(a['best']) for _,a in ok)])
            for key,val,params in alternatives(D[1],e,m):
                if key not in ('base','speed','reserve','limit','step','tol','marginal'):
                    continue
                sims=[replay(r,dict(params,target=t)) for r in rs]
                done=[a for a in sims if a]
                sensitivity.append(dict(encodeur=e,cible=t,parametre=key,valeur=val,rejoues=len(done),
                                        succes=sum(bool(a['best']) for a in done),essais=avg(len(a['trials']) for a in done),
                                        recherche_s=avg(a['search'] for a in done),arrets_budget=sum(a['stop']=='budget' for a in done)))
    table('Encodeur|Seuil|q₀|p|Max.|Rejoués /60|Final connu /60|Essais moyens¹|Recherche s¹|Succès¹',rows)
    paragraph('¹ Sur les recherches intégralement rejouées seulement. Le [CSV des variations](../artifacts/VideoScores/rejeux.csv) '
              'donne la couverture de chaque pas, plafond d’essais, tolérance, gain marginal, base, vitesse et réserve. '
              'Il ne faut pas classer les politiques sur des populations différentes.')
    csvfile('rejeux',sensitivity)
    paragraph('### Pas et plafond d’itérations · couverture des journaux')
    paragraph('Chaque effectif indique combien de recherches sur 60 peuvent être rejouées en ne modifiant que le paramètre indiqué. '
              'Une couverture plus grande signifie que les q existent dans les archives, sans impliquer une meilleure convergence. '
              'Les pas à 0,5× et 1,5× sont arrondis au supérieur en cas de demi-entier.')
    rows=[]
    for e in CONFIG:
        for target in T:
            subset=[r for r in sensitivity if r['encodeur']==e and r['cible']==target]
            steps=[r for r in subset if r['parametre']=='step']
            rows.append([NAMES[e],target,' / '.join(str(r['valeur']) for r in steps),
                         ' / '.join(str(r['rejoues']) for r in steps),
                         *[r['rejoues'] for r in subset if r['parametre']=='limit']])
    table('Encodeur|Cible|Pas p|Rejoués selon p|Max 2|Max 3|Max 4|Max 5|Max 6',rows)
    paragraph('### Deux ou quatre essais au maximum sur les mêmes vidéos')
    paragraph('Pour chaque ligne, la comparaison 2/4 essais utilise uniquement les vidéos rejouables sous les deux plafonds. '
              'Le pas et le budget sont ceux de référence. Les moyennes incluent les arrêts anticipés. '
              'Les succès désignent les recherches avec au moins un q admissible. Les vidéos sans quatrième essai connu '
              'alors qu’il aurait été nécessaire sont exclues des deux colonnes.')
    rows=[]
    for e in CONFIG:
        for m,t in enumerate(T):
            common=[]
            for i in D:
                r=ref[i,e,m]
                pair=[replay(r,dict(r['params'],target=t,limit=j)) for j in (2,4)]
                if all(pair):
                    common.append(pair)
            rows.append([NAMES[e],t,len(common),sum(len(b['trials'])>2 for a,b in common),
                         *[avg(p[j]['search'] for p in common) for j in (0,1)],
                         *[sum(bool(p[j]['best']) for p in common) for j in (0,1)]])
    table('Encodeur|Seuil|Paires|> 2 essais|Recherche s (2)|Recherche s (4)|Succès max 2|Succès max 4',rows)
    paragraph('### Budget et nombre d’essais')
    paragraph('Pour comparer les budgets sur les mêmes vidéos, je calcule le nombre de cas où le deuxième essai serait autorisé, '
              'après le premier q du mode. Le budget est B = base + D/s. La réserve vidéo vaut (1 + réserve) × D × temps '
              'd’encodage des extraits / durée encodée, plus 1 s et 0,02 × D par piste audio. Les arrêts pour proximité de la cible '
              'sont appliqués avant le budget. Les lignes ne donnent pas la qualité du deuxième essai.')
    rows=[]
    for e in CONFIG:
        for m,t in enumerate(T):
            group=[ref[i,e,m] for i in D]
            speed=group[0]['params']['speed']
            def count(s,b=10,rate=.15):
                n=0
                for r in group:
                    x=r['raw'][0]
                    d=D[r['id']]['duration']
                    if 0<=x['new']-t<=.5:
                        continue
                    cost=r['detect']+r['extract']+2*x['seconds']+(1+rate)*d*x['encode']/r['sample_s']+1+.02*d*D[r['id']]['audio']
                    n+=cost<=b+d/s
                return n
            rows.append([NAMES[e],t,speed,*[count(s) for s in (.5,1,2,4,8)],
                         count(speed,5),count(speed,15),count(speed,rate=.05),count(speed,rate=.25)])
    table('Encodeur|S min|s initial|s 0,5|s 1|s 2|s 4|s 8|Base 5|Base 15|Rés. 5 %|Rés. 25 %',rows)
    paragraph('Effectifs sur 60. Une seule variable change par colonne, avec base 10 s, réserve 15 % et s initial ailleurs. '
              'Une autorisation supplémentaire ne garantit ni une économie de place ni le respect du budget final.')

def profiles_table():
    paragraph('## 5. Options des encodeurs · trois sources, mêmes fenêtres')
    paragraph('Chaque ligne utilise deux extraits de 0,5 s sur les sources 2, 6 et 9, au q₀ historique de Quality. '
              'Le temps mesure l’encodage des deux extraits avec contexte, les ko uniquement une seconde utile. '
              'Les trois compteurs indiquent les sources atteignant chaque seuil. Comparer à q constant ne compare pas à qualité constante.')
    runs=[load(p) for p in (OUT/'screen').glob('*.json')]
    for e in CONFIG:
        q=CONFIG[e][0][1]
        rows=[]
        for profile,gop in profiles(e):
            if gop!=4:
                continue
            group=[r for r in runs if r['enc']==e and r['profile']==profile and r['gop']==4 and r['q']==q]
            assert sorted(r['id'] for r in group)==[2,6,9]
            scores=[score([v for s in r['scores'] for v in s])['S'] for r in group]
            rows.append([profile,avg(scores),*[sum(s>=t for s in scores) for t in T],
                         avg(r['bytes']/1000 for r in group),avg(r['encode'] for r in group)])
        paragraph(f'### {NAMES[e]} · q = {q}')
        if e.endswith('nvenc'):
            paragraph('Profil = preset / anticipation / AQ spatiale / AQ temporelle / multipasse (0 non, 1 quart, 2 pleine). '
                      'HQ, VBR, débit cible 0 et réglage CQ fixes. La première ligne est le témoin.')
        elif e=='libx265':
            paragraph('Profil = preset / pools. Mode CRF.')
        else:
            paragraph('Profil = deadline / cpu-used / threads / row-mt / tile-columns / lag. Mode CRF avec débit cible 0.')
        table('Profil|S moyen|≥91 /3|≥86 /3|≥82 /3|ko utiles|Enc. s',rows)
    paragraph('Le tune HQ et le contrôle de débit n’ont pas été isolés. Les séquences visuelles en constqp diffèrent aussi '
              'par l’audio et la profondeur. Les GOP de 2, 4 et 8 s dépassent la durée de chaque fenêtre de ce criblage. '
              'Les essais sur fichiers entiers de l’ancien rapport ne tranchent pas le GOP aux nouvelles cibles.')


def sampling(clips):
    paragraph('## 6. Nombre et durée des extraits')
    paragraph('Je reprends les 180 versions de la grille visuelle, douze par vidéo, et prélève les notes au centre de N tranches. '
              'S est recalculé sur les images prélevées puis comparé au score intégral. Les images proviennent du fichier complet. '
              'Cette simulation isole le choix des fenêtres et ne simule ni les changements de GOP ni le contexte d’un encodage court. '
              'Les faux accords sont les extraits admis à tort, les faux rejets les extraits refusés à tort. Les versions d’une même vidéo sont corrélées.')
    viewed={r['sha256'] for p in WORK.glob('??/results.json') for r in load(p)}
    samples=[r for rs in clips.values() for r in rs if r['sha256'] in viewed]
    rows=[]
    for n,length in [(1,1),(2,1),(4,.5),(4,1),(4,1.5),(4,2),(4,3),(6,1),(8,.5),(8,1),(12,1),(16,1)]:
        scores=[]
        for r in samples:
            size=round(r['fps']*length)
            starts=[round((j+.5)*r['frames']/n)-size//2 for j in range(n)]
            seq=[v for k in starts for v in r['scores'][k:k+size]]
            assert len(seq)==size*n
            scores.append((score(seq)['S'],r['S']))
        col=[]
        for t in T:
            col.extend([sum(x>=t and y<t for x,y in scores),sum(x<t and y>=t for x,y in scores)])
        rows.append([n,length,n*length,avg(abs(x-y) for x,y in scores),*col])
    table('N|L s|Utile s|Erreur absolue moy.|FA 91|FR 91|FA 86|FR 86|FA 82|FR 82',rows)
    paragraph('FA et FR sont des nombres de décisions sur 180 par seuil. Les fenêtres sont arrondies à l’image. '
              'Le tableau suivant utilise les véritables chronométrages de première itération sur les sources 2 et 6, '
              'au q₀ historique de Quality pour chaque encodeur. Il inclut préparation et notation. Les changements de N et L sont évalués '
              'sur deux sources, indépendamment de la simulation ci-dessus.')
    rows=[]
    for name in ['N1','N2','L0.5','N4','L1.5','L2','L3','N6','N8','N12','N16','avant0','avant1','avant2','apres0','apres0.5','difficile']:
        a=[load(p) for p in (OUT/('sample-'+name)).glob('*.json')]
        assert len(a)==8
        g=a[0]['geometry']
        rows.append([name,g['n'],g['length'],g.get('before',.5),g.get('after',.25),
                     *[avg(r['detect']+r['extract']+r['raw'][0]['seconds'] for r in a if r['enc']==e) for e in CONFIG]])
    table('Série|N|L s|Avant s|Après s|AV1 s|HEVC s|x265 s|VP9 s',rows)
    paragraph('« difficile » privilégie les plus gros paquets vidéo dans chaque tranche. Le coût d’une itération ne suffit pas '
              'à déterminer le coût de convergence. Les 15 sources de la simulation ne permettent pas de fixer les fenêtres des longues vidéos.')


def main():
    OUTDIR.mkdir(exist_ok=True)
    ref={}
    for path in (OUT/'reference').glob('*.json'):
        r=recalc(load(path))
        assert not r.get('error') and r['sha256']==D[r['id']]['sha256']
        ref[r['id'],r['enc'],r['mode']]=r
    assert len(ref)==720
    paragraph('# PixSeek · synthèse vidéo aux seuils 91, 86 et 82')
    paragraph('**Le benchmark historique ne donne pas les performances de bout en bout sur 60 vidéos aux nouveaux seuils.** '
              'Les notes par image existent pour les extraits. Les contrôles intégraux historiques n’ont conservé que des résumés '
              'qui ne permettent pas de retrouver la moyenne et le P10 globaux. Les essais visuels distincts sur 15 vidéos contiennent '
              'les notes intégrales nécessaires. Aucun réencodage supplémentaire dans cette synthèse.')
    paragraph('S = 0,75 × M + 0,25 × P10. Toutes les images utiles sont réunies avant le calcul, sans deuxième seuil. '
              'Le P10 est la note au rang ⌈0,1 × nombre d’images⌉ après tri croissant. Le score non arrondi doit atteindre '
              '91 en Perceptual Lossless, 86 en Quality ou 82 en Best Compression. Les gains minimaux historiques de 5, 10 et 15 % '
              'restent appliqués. « Moy. » donne le gain relatif moyen par vidéo. « Lot » rapporte la somme des économies à la taille totale '
              'des originaux. Une copie vaut zéro. Les Mo sont décimaux.')
    notes=Path(__file__).with_name('synthese_91_86_82.md')
    if notes.exists():
        paragraph(notes.read_text(encoding='utf-8').strip())
    clips=visual()
    initial(ref)
    archived(ref)
    replays(ref)
    profiles_table()
    sampling(clips)
    paragraph('## Provenance')
    paragraph('Journaux locaux [VideoBench](../artifacts/VideoBench/) et [VideoTargets](../artifacts/VideoTargets/). '
              'Les essais historiques ont été réalisés sur une RTX 5070 et un Core i5-12400. '
              'QSV, AMF, VA-API et MediaCodec n’ont pas de mesures exploitables. '
              'Le [rapport historique](ALGO_COMPRESSION_VIDEO_HYPERPARAMETRE.md) conserve ses anciennes cibles et sa propre définition du score. '
              'Pour reconstruire cette synthèse avec les journaux locaux, exécuter `python tests/VideoBenchmark/synthesis.py` depuis la racine.')
    DOC.write_text('\n'.join(lines),encoding='utf-8')


if __name__=='__main__':
    main()
