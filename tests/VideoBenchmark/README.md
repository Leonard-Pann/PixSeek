# Banc de compression vidéo de PixSeek

## Campagne actuelle · 30 vidéos · cibles 91 / 86 / 82

Depuis la racine de PixSeek sous Windows, lancer la campagne complète avec Python 3.11 ou supérieur.

```powershell
python -X utf8 -u tests/VideoBenchmark/calibrate.py --run
```

Le calcul peut durer plusieurs heures, voire dépasser une journée. Il utilise un travailleur et plusieurs threads FFmpeg. Prévoir de la place pour les séquences temporaires Y4M, en particulier en UHD 10 bits. Les entrées de `TestDataset/HyperparametreCalibration` sont lues sur place. Aucune vidéo source n’est modifiée. Les exécutables FFmpeg et FFprobe livrés avec PixSeek et les modèles VMAF de la campagne précédente doivent être disponibles localement. Pas de téléchargement.

**Suivi et reprise.** La commande affiche le chemin du rapport. Les tableaux sont actualisés environ toutes les deux minutes entre deux parcours, à l’interruption par Ctrl+C et en fin de calcul. Fermer les CSV dans Excel pour permettre leur remplacement. Pour reprendre après interruption ou réessayer les erreurs, relancer la même commande. Pour retrouver les résultats depuis PowerShell, utiliser

```powershell
$rapport = Get-Content -Raw artifacts/HyperparametreCalibration/dernier-rapport.txt
Get-Content (Join-Path (Split-Path $rapport) 'progression.json')
Get-Content -LiteralPath $rapport -TotalCount 30
```

**Commandes facultatives**

```powershell
# Inventaire et lecture du cache uniquement
python -X utf8 tests/VideoBenchmark/calibrate.py --plan
# Sous-ensemble de paramètres sur les 30 fichiers, pour AV1 uniquement
python -X utf8 -u tests/VideoBenchmark/calibrate.py --run --encoders av1_nvenc --factors preset q0 step
# Tests sans encodage
python -X utf8 -m unittest discover -s tests/VideoBenchmark
```

### Ce qui varie

Le [plan de calibration](calibration_plan.py) modifie un seul paramètre à la fois autour du témoin de chaque encodeur. Le rapport donne les réglages de référence et un tableau par axe, avec les trois modes côte à côte. Un changement de plan crée un autre dossier de rapport et conserve les mesures compatibles.

| Encodeur | Témoin | Effort et options testés | q₀ PL / Quality / Best | Pas p testés |
|---|---|---|---|---|
| AV1 NVENC | P4 | P2, P4, P5, P6 | 26 / 33 / 38 | 3, 5, 8 |
| HEVC NVENC | P4 | P2, P4, P5, P6 | 22 / 28 / 32 | 2, 4, 6 |
| x265 | ultrafast, pools 6 | ultrafast, superfast, veryfast et pools 4, 6, 8 | 15 / 18 / 23 | 3, 5, 8 |
| VP9 | realtime, cpu-used 6 | deadline realtime/good, cpu-used 5–8, row-mt 0/1, tile-columns 0–2, lag-in-frames 0/8/16/25 | 23 / 30 / 37 | 4, 7, 11 |

NVENC utilise VBR, HQ, débit cible 0, sans multipasse, anticipation ni AQ. Conformément au §3 de la [spécification](../../docs/ALGO_COMPRESSION_VIDEO.md), le débit variable piloté par la qualité sur CPU utilise le CRF de x265 et le CRF de libvpx-vp9 avec `-b:v 0`. Chez libvpx cela correspond au mode qualité constante, distinct du mode VBR à débit cible. Les profils du rapport indiquent, dans l’ordre, preset/anticipation/AQ spatiale/AQ temporelle/multipasse sur NVENC, preset/pools sur x265 et deadline/cpu-used/threads/row-mt/tile-columns/lag sur VP9. Les chemins QSV, AMF, VA-API et MediaCodec ne sont pas inclus sur cette machine.

| Paramètre | Valeurs |
|---|---|
| Budget B en secondes | C + S × (largeur × hauteur × FPS × durée en secondes / 62 208 000). C = 5, 10, 15, 20. S = 0,5 / 1 / 1,5 / 2 en matériel et 1 / 1,5 / 2 / 3 sur CPU. Témoins C = 10, S = 1 et 2 respectivement. |
| Échantillons 20–60 s | N = 2, 4, 6, 8. L = 0,5 / 1 / 1,5 s. Témoin 4 × 1 s. |
| Échantillons 1–5 min | N = 4, 6, 8, 10. L = 0,5 / 1 / 1,5 s. Témoin 6 × 1 s. |
| Échantillons 5–15 min | N = 6, 8, 10, 12. L = 1 / 1,5 / 2 s. Témoin 8 × 1,5 s. |
| q₀ et bornes | q₀ de référence et ± un pas témoin. Borne basse de référence et ±4. Borne haute de référence, −6 ou +4. |
| Plafond | 2 à 6 essais, témoin 4. |

Chaque extrait est centré dans sa tranche. Les marges de 0,5 s avant et 0,25 s après sont exclues des notes et tailles utiles. Le score vaut 0,75 × moyenne + 0,25 × P10 (rang supérieur) sur toutes les images utiles réunies. Le pas reste fixe jusqu’à encadrement du seuil. VMAF reste calculé, son temps est retiré du budget et des durées affichées.

La réserve extrapole le coût vidéo avec 15 % de sécurité, 1 s de finalisation et 0,02 s par seconde source et par piste audio. Sans succès ou si la taille estimée atteint la taille source, le banc évite le MKV. Il extrapole le débit vidéo utile et ajoute 96 kbit/s par piste Opus, hors surcoût du conteneur. Le gain réel minimal de 5, 10 ou 15 % est vérifié sur le MKV complet. Une copie simulée rapporte 0 %. Le temps de copie physique et un audit VMAF intégral sont exclus.

### Lecture du rapport

- `rapport.md` présente les moyennes arithmétiques par vidéo du gain en % et des temps en s/min (60 × temps / durée source). Le total inclut les copies. L’encodage seul porte sur les MKV produits, même rejetés pour taille.
- `synthese.csv` ajoute le nombre de MKV produits et d’encodages évités pour taille, le score moyen des succès, la recherche en s/min et le pire dépassement moyen de budget par tranche. `parcours.csv` détaille chaque décision et la taille estimée en octets. `mesures.jsonl` contient les trajectoires, la provenance des chronométrages et les statistiques globales par essai. Seule la dernière tentative compte dans les tableaux.
- Chaque valeur doit respecter le budget en moyenne dans chaque tranche représentée. Parmi les valeurs à moins de 0,5 point de gain du meilleur résultat admissible, le banc privilégie le temps total le plus court. Cette tolérance est un choix de classement modifiable dans [calibration_report.py](calibration_report.py). Les ex æquo restent visibles. Il s’agit d’estimations indépendantes, sans mesure des interactions ni garantie de qualité sur le fichier entier.
- Les trois tranches correspondent aux 30 fichiers actuels. Aucune extrapolation aux durées absentes. Le banc exige ici des entrées SDR 4:2:0 à cadence constante. Les groupes de quatre et trois fichiers sont fragiles.

### Réutilisation des mesures

Les fichiers MPEG-PS (`.mpg`, `.mpeg`) et MPEG-TS (`.ts`) sont décodés dans l’ordre des images pour éviter les sauts au prochain groupe d’images. Pour les autres conteneurs, une extraction de longueur incorrecte déclenche une lecture séquentielle. Le nombre d’images de référence est vérifié avant les essais.

À la première reprise après ce correctif, les parcours MPEG-PS calculés avec l’ancienne extraction sont écartés du décompte puis recalculés (`sample_version = 2`). Le journal conserve les anciennes lignes. Les mesures d’encodage complet compatibles et les parcours des autres formats restent réutilisables.

Les notes par image de `artifacts/VideoBench` sont réutilisées lorsque l’empreinte de la source, les fenêtres, le format, le GOP et les options de l’encodeur correspondent. Les scores et trajectoires sont recalculés. Les coûts et tailles des MKV sont indépendants des fenêtres. Les encodages de la grille visuelle en QP constant avec audio copié sont exclus. L’import suppose la même installation PixSeek sur cette RTX 5070. Pour l’ignorer, ajouter `--no-legacy`. Le nouveau cache local reste actif, y compris entre deux plans différents.

Le temps logique d’un parcours additionne les opérations comme si elles étaient exécutées isolément. Un accès au cache ne rend donc pas le budget artificiellement plus favorable. Les chronométrages réemployés ont pu subir une charge différente. Le temps réel de la campagne bénéficie de la mutualisation.

---

## Ancienne campagne · 60 vidéos · cibles 98 / 94 / 86

Ce banc Windows est indépendant de l’application. Il ne modifie aucun fichier de la bibliothèque. Les commandes partent de la racine du dépôt. Il faut Python 3.11 ou supérieur, requests pour les téléchargements, les exécutables FFmpeg et FFprobe de PixSeek et les modèles v1.0.16 sous `runtimes/win-x64/native`. La préparation choisie nécessite aussi NVENC AV1 et HEVC. Les mesures CPU et NVENC sont propres à cette machine.

## Reprendre la campagne

```powershell
Get-Content artifacts/VideoBench/state.json
Get-Content artifacts/VideoBench/campaign.log -Tail 10
Get-Content artifacts/VideoBench/campaign.err -Tail 10
```

Le fichier d’état indique le dernier changement d’étape et le PID. Vérifier le processus avant toute reprise. Le verrou Windows interdit deux instances simultanées de la campagne. Si elle est interrompue, la relancer avec la commande suivante.

```powershell
python -u tests/VideoBenchmark/campaign.py
```

Les résultats terminés sont réutilisés. Un essai partiel est refait. Les erreurs des parcours terminés restent visibles et comptent comme des copies. Les sources sont identifiées par SHA-256. Une campagne terminée écrit `artifacts/VideoBench/complete.json`. Le rapport est régénéré entre les étapes et environ toutes les trois minutes à la fin d’une mesure. Ne pas modifier le Markdown généré pendant la campagne. Pour le reconstruire après arrêt du travailleur, exécuter `python tests/VideoBenchmark/report.py`.

## Reconstituer les entrées sur une machine vierge

```powershell
python tests/VideoBenchmark/prepare.py
python -m unittest discover -s tests/VideoBenchmark -v
python -u tests/VideoBenchmark/campaign.py
python -u tests/VideoBenchmark/bounds.py
python -u tests/VideoBenchmark/audit.py
python tests/VideoBenchmark/report.py
```

[Les 60 sources](sources.json) sont des vidéos Wikimedia Commons. Chaque page de description donne les auteurs et conditions de redistribution. Les médias et modèles téléchargés restent locaux. La préparation utilise une source par ID. Les formats du plan sont définis dans [prepare.py](prepare.py). La fréquence est arrondie à une cadence standard, la résolution ramenée au multiple pair inférieur si nécessaire, et le son éventuel normalisé en stéréo. Les entrées sont destinées au test de recompression et ne prétendent pas reproduire une sortie de caméra native. Les modèles HFR proviennent du [dépôt de Netflix](https://github.com/Netflix/vmaf/tree/master/model/vmaf_v1.0.16_hfr). Une limitation HTTP 429 nécessite de patienter avant de relancer la préparation. Les téléchargements terminés sont réutilisés.

Les vidéos brutes et les entrées représentent ensemble environ 4,46 Go. Prévoir de la place supplémentaire pour une séquence Y4M temporaire et un MKV à la fois, en particulier en UHD 60 ips. La campagne utilise un seul travailleur et plusieurs threads FFmpeg. Elle peut durer plusieurs dizaines d’heures.

## Interpréter le plan

1. [lab.py](lab.py) mesure les opérations FFmpeg. Les valeurs d’un même essai partagent les mêmes images. Le comptage utile utilise les PTS des paquets vidéo ordonnés. Les MKV finaux sont temporaires. La décision de copie est comptabilisée sans dupliquer les entrées sur disque.
2. [search.py](search.py) applique les deux seuils et les arrêts. Le budget inclut la détection des PTS et la préparation des fenêtres. La disponibilité des encodeurs est considérée connue. Les temps de construction du corpus, d’audit intégral et de copie physique sont exclus.
3. [bench.py](bench.py) exécute la référence sur 60 × 4 × 3 cas. Pour un essai ciblé hors campagne, utiliser par exemple `python tests/VideoBenchmark/bench.py --ids 2 --encoders av1_nvenc`. Les fichiers déjà terminés sont réutilisés.
4. [study.py](study.py) balaie les paramètres fixes et q sur trois sources avec 2 × 0,5 s utiles. Le criblage varie un facteur à la fois et quelques combinaisons. Les variantes physiques de recherche sont comparées sur six sources. La validation garde quinze sources indépendantes. Les autres paramètres sont rejoués sans interpolation quand les q nécessaires existent. Les essais N, L, contexte et scènes difficiles utilisent les sources 6 et 2. La difficulté est approchée par la taille locale des paquets vidéo. Les suppléments et les bornes de durée utilisent les sources 6, 41 et 51. Le GOP est également essayé sur des sorties intégrales.
5. Les décisions de la série `selected` réutilisent les journaux identiques. Les CSV d’encodage excluent ces doublons. Les mesures et résumés sont produits dans [artifacts/VideoBench](../../artifacts/VideoBench). Le [rapport Markdown](../../docs/ALGO_COMPRESSION_VIDEO_HYPERPARAMETRE.md) détaille les limites et le périmètre mesuré.

L’étude complémentaire `bounds.py` ajoute 36 essais en dessous de la grille initiale, sans changer le résultat de la sélection. Une fois les deux séries de 720 décisions présentes, `audit.py` contrôle les sorties qui auraient été conservées sur les quinze fichiers de validation. Les contrôles identiques sont mutualisés et les résultats sont dans `artifacts/VideoBench/holdout`. La reprise des contrôles se fait avec la même commande. L’ancien script `inventory.py` concerne un autre lot d’échantillons et n’intervient pas ici.

La synthèse éditoriale entre les deux commentaires HTML du rapport concerne la campagne Windows du 19 décembre 2026. Le générateur la conserve. Pour lancer une étude sur une autre machine, utiliser un répertoire de résultats vierge et retirer cette synthèse de la copie de travail du rapport avant régénération.

## Vérification visuelle avec un observateur

`python tests/VideoBenchmark/blind.py --count 10` ouvre avec ffplay trois extraits muets par essai. A et B sont dans un ordre aléatoire, X reproduit l’un des deux. Choisir A ou B, puis indiquer la gêne ressentie entre A et B. Les séquences de quatre secondes sont prises au milieu des vidéos de validation retenues après sélection. Le journal est local, sous `artifacts/VideoBench/blind-*.json`. L’option `--test` contrôle seulement la création et le décodage de deux extraits sans ouvrir de fenêtre. Cet outil n’est pas une étude perceptuelle représentative.
