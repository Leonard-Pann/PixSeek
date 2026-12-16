# Banc d’essai de compression photo

Implémentation Python indépendante de [`docs/ALGO.md`](../../docs/ALGO.md), avec un script par hyperparamètre et un lanceur commun. Elle ne modifie ni les photos sources ni l’algorithme C# du logiciel.

La validation déjà effectuée et ses premiers résultats sont décrits dans [VALIDATION.md](VALIDATION.md).

Python **3.10 ou plus récent** suffit, sans installation par `pip`. Les exécutables ImageMagick, JXL, AVIF, HEIF/x265 et SSIMULACRA2 du projet sont détectés automatiquement. Sous Windows, `run.ps1` cherche aussi le Python du runtime Codex lorsque `python` n’est pas dans le `PATH`.

Le dataset est recherché dans `TestDataset/photos`, puis dans **`TestDataset/CompressionTest/photos`**, où se trouvent actuellement les 30 photos `small`, `medium`, `large`. Le traitement est récursif ; seuls les fichiers image sont sélectionnés.

## Lancer depuis la racine du dépôt

Vérifier le volume et les outils :

```powershell
.\tests\compressionTest\run.ps1 --plan
.\tests\compressionTest\run.ps1 --check-tools
```

Lancer les quatre expérimentations sur **toutes les photos, les trois modes et les trois codecs** :

```powershell
.\tests\compressionTest\run.ps1 --output tests/compressionTest/results/complet
```

Avec les grilles livrées, cela représente **5 400 runs physiques et 6 480 lignes comparatives** pour 30 photos. C’est une campagne longue, de plusieurs heures selon la machine. Par défaut, les cas s’exécutent successivement pour mesurer leur durée sans concurrence entre cas. La console indique la progression et les rapports sont actualisés environ toutes les 30 secondes.

## Exécuter huit cas en parallèle

```powershell
.\tests\compressionTest\run.ps1 --workers 8 --threads 1 --output tests/compressionTest/results/parallel-8
```

`--workers 8` traite jusqu’à huit cas indépendants simultanément, y compris les étapes de préparation, de décodage et de mesure SSIMULACRA2. Chaque cas dispose de ses propres outils, traces et fichiers temporaires. Les traitements coûteux se font dans des exécutables natifs séparés ; le verrou global de Python ne les sérialise pas.

`--threads` règle les threads **par encodeur**, ce qui est différent du nombre de cas simultanés. Avec plusieurs workers, sa valeur par défaut devient **1** : `--workers 8` seul suffit donc aussi. `--workers 8 --threads 4` peut demander jusqu’à 32 threads d’encodage, en plus des autres tâches ; cette combinaison peut ralentir la machine. Certains composants natifs ont leurs propres threads internes : le nombre de workers ne fixe pas exactement le nombre total de threads système.

Le gain de vitesse n’est pas garanti proportionnel au nombre de workers. Le décodage, la mémoire, les accès disque et les ressources CPU partagées peuvent le limiter.

Contrôle local sur neuf cas du même petit JPEG (trois modes × trois codecs, un thread par encodeur) : **29,6 s avec un worker**, contre **8,6 s avec huit workers**, soit **×3,45**, avec les mêmes tailles, scores et réglages retenus. Cette comparaison comporte une seule répétition et ne prédit pas le gain sur tout le dataset. Les mesures sont dans `results/parallel-performance-check/comparison.json` ; un contrôle supplémentaire de 27 cas couvrant les trois tailles est dans `results/parallel-8-check`.

**Les budgets restent basés sur le temps réellement écoulé par cas.** Sous concurrence, un essai peut prendre plus longtemps, atteindre le budget plus tôt et changer la sortie choisie. Le profil de concurrence figure dans le manifeste, les traces et les CSV ; le rapport HTML le rappelle. Pour calibrer le budget d’une image traitée seule, utiliser `--workers 1`. Pour mesurer un traitement en lot avec huit cas simultanés, utiliser `--workers 8`.

Choisir un nouveau `--output` pour le profil parallèle : les anciens résultats séquentiels restent consultables, mais leurs durées ne sont pas réutilisées dans une campagne parallèle. Le nombre de workers et les threads par encodeur doivent rester identiques lors d’une reprise. L’ajout de cette option modifie aussi l’empreinte du code : les dossiers créés par la version précédente restent lisibles avec `--report-only`, et nécessitent un nouveau dossier pour de nouveaux encodages.

Un `Ctrl+C` arrête les processus natifs des cas en cours, conserve les cas déjà terminés et libère le verrou de campagne. La même commande reprend ensuite les cas manquants.

## Contrôles courts

Pour un contrôle plus court :

```powershell
# Trois photos : la première de chaque catégorie ; neuf configurations par photo.
.\tests\compressionTest\run.ps1 --baseline-only --per-size 1 --output tests/compressionTest/results/controle

# Les 30 photos, trois modes, trois codecs : 270 runs de référence.
.\tests\compressionTest\run.ps1 --baseline-only --output tests/compressionTest/results/reference

# Les quatre balayages sur un seul JPEG, un seul mode et un seul codec.
.\tests\compressionTest\run.ps1 --include small/01_fence_small.jpg --modes quality --codecs jxl --output tests/compressionTest/results/premiere-grille
```

On peut aussi lancer directement `python tests/compressionTest/run_all.py` avec les mêmes arguments.

## Les quatre scripts

| Script | Paramètre modifié | Grille livrée |
|---|---|---|
| `test_initial_quality.py` | Distance JXL ou qualité AVIF/HEIF initiale | 5 valeurs par codec et par mode, autour de la référence |
| `test_optimization_step.py` | Pas multiplicatif JXL ou additif AVIF/HEIF | JXL : 1,2 / 1,35 / 1,5 / 2 / 3 ; autres : 2 / 4 / 8 / 12 / 16 |
| `test_max_attempts.py` | Nombre maximal d’essais | 1 / 2 / 3 / 4 / 5 / 7 / 10 |
| `test_time_budget.py` | Budget souple par image, en secondes | 2 / 5 / 10 / 15 / 20 / 30 |

`run_all.py` appelle les constructeurs d’expériences des quatre scripts et exécute leur plan commun. Chaque script est également autonome :

```powershell
python tests/compressionTest/test_initial_quality.py --output tests/compressionTest/results/qualite-initiale
python tests/compressionTest/test_optimization_step.py --output tests/compressionTest/results/pas
python tests/compressionTest/test_max_attempts.py --output tests/compressionTest/results/essais
python tests/compressionTest/test_time_budget.py --output tests/compressionTest/results/temps
```

Le lanceur PowerShell permet de sélectionner les mêmes expériences :

```powershell
.\tests\compressionTest\run.ps1 --experiments initial_quality optimization_step --output tests/compressionTest/results/qualite-et-pas
```

Toutes les grilles, références, seuils et constantes sont dans **`config.json`**. Copier ce fichier, modifier les valeurs souhaitées, puis utiliser `--config chemin/ma-config.json`. Les références initiales sont exactement celles de `ALGO.md` : distances 0,5 / 1 / 2 ; qualités AVIF 85 / 70 / 50 ; HEIF 80 / 65 / 50 ; essais 3 / 4 / 5 ; budget 10 s.

Chaque balayage modifie **un seul paramètre**. Les autres paramètres restent à leur valeur de référence. Cela permet d’attribuer les effets observés au paramètre testé. Les interactions ne sont pas couvertes : après avoir choisi une combinaison, la renseigner dans une nouvelle configuration et lancer `--baseline-only` sur les 30 photos pour la valider.

Les mêmes réglages complets peuvent apparaître dans plusieurs expériences. Ils sont exécutés une seule fois par photo et répétition, puis référencés par le même `run_id`. Cela évite de répéter les références, mais ces lignes partagées ne constituent pas des répétitions statistiques indépendantes. Aucun encodage, décodage ou temps intermédiaire n’est repris d’un autre réglage.

## Résultats

Ouvrir **`report.html`** dans le dossier passé à `--output`. Le fichier est autonome, sans dépendance réseau, et propose des tableaux filtrables par expérience, codec, mode et taille ; cliquer sur un en-tête pour trier. Le détail est paginé, et le tri s’applique à toutes les lignes filtrées, pas seulement à la page affichée.

| Fichier | Contenu |
|---|---|
| `results.csv` | Une ligne par photo, réglage, expérience et répétition ; scores, gains, temps, convergence, erreurs |
| `summary.csv` | Synthèse par expérience, valeur, codec, mode et taille, ainsi qu’une ligne `all` pour les trois tailles |
| `attempts.csv` | Chaque essai physique : paramètre, scores par région, bornes, prochain réglage, temps d’encodage/décodage/métrique |
| `candidates.csv` | Chaque candidat complet, même rejeté : score entier, taille, seuils et problèmes techniques |
| `suggestions.csv` | Valeurs provisoires au meilleur gain pondéré, à couverture complète et sans erreur |
| `results.jsonl` | Même tableau détaillé dans un format machine |
| `records/*.json` | Traces complètes de chaque run, commandes exactes, durées et messages des outils |
| `outputs/` | Fichiers compressés effectivement sélectionnés, nommés par `run_id` |
| `manifest.json`, `manifests/` | Configuration, inventaire et SHA-256 des sources, code, spécification, outils et DLL, versions et machine |
| `jobs.json`, `completion.json` | Plan, couverture et état de complétion |

Les CSV sont en UTF-8 avec BOM et séparateur `;`, pour faciliter l’ouverture dans Excel. Les nombres utilisent un point décimal ; l’import CSV d’Excel permet de choisir ce séparateur décimal si nécessaire.

Pour interpréter les colonnes :

- `converged` indique la convergence de la recherche, indépendamment de l’acceptation d’une sortie. `stop_reason` distingue convergence, nombre d’essais, budget sur régions, limite du paramètre et erreur.
- `search_quality_reached` indique qu’un essai a passé le seuil sur l’image entière ou les régions. `final_quality_rejected` signale un candidat issu des régions qui échoue au contrôle de qualité sur l’image entière.
- `output_ssimulacra2` est le score de la sortie sélectionnée. **100 avec `selected_original=true` signifie que l’original a été conservé**, pas qu’un encodage a atteint 100. Les moyennes `compressed_*` excluent ces originaux pour éviter de gonfler les scores.
- Les colonnes `primary_candidate_*` décrivent le candidat du codec testé, même si le JPEG→JXL sans perte ou l’original l’emporte. Pour les petits formats avec plusieurs candidats, elles décrivent le plus léger ; `candidates.csv` contient tous les autres.
- Les conditions de gain relatif et absolu sont séparées dans `primary_relative_gain_pass`, `primary_absolute_gain_pass` et `candidates.csv`. Une photo plus petite que le gain absolu minimal ne peut être retenue compressée, même avec un excellent score et une forte réduction relative.
- Le gain pondéré est `somme(octets économisés) / somme(octets source)`. La moyenne des pourcentages par photo est aussi fournie. Les deux incluent les originaux conservés avec un gain nul, et les catégories peuvent être comparées séparément.
- `budget_exceeded` et `budget_overrun_seconds` montrent le coût réel du budget souple. Les suggestions ne suppriment pas les réglages lents : il faut comparer leur gain à leurs dépassements et à leur p95.
- `workers`, `encoder_threads` et `timing_context` indiquent le profil d’exécution. Les profils séquentiels et parallèles ne sont pas moyennés ensemble dans les synthèses.
- Les erreurs et entrées non prises en charge apparaissent dans le tableau et les taux correspondants. Elles ne deviennent pas des succès de convergence. Une erreur d’outil donne un code de sortie non nul.

Les suggestions sont des pistes propres au corpus et aux versions d’encodeurs testés. Pour les durées, utiliser plusieurs répétitions et limiter les autres charges sur la machine. Les mesures de SSIMULACRA2 ne remplacent pas la comparaison visuelle des sorties conservées.

## Conventions de l’implémentation

Les seuils SSIMULACRA2, gains relatifs **et** absolus, bornes de qualité, pas et critères de convergence suivent `ALGO.md`. La recherche utilise toujours les pixels décodés de la source ; elle n’enchaîne pas plusieurs générations de compression avec perte.

- Les bornes en mégapixels utilisent 1 MP = 1 000 000 pixels. Une image de 1024 × 1024 dépasse donc 1 MP et utilise deux régions, même si son dossier se nomme `small`.
- Les régions pour 2, 4 et 6 blocs suivent les grilles du document, selon l’axe le plus long. Pour les nombres arbitraires au-delà de 9 MP, des divisions récursives proportionnelles créent des blocs d’aire équivalente, à l’arrondi de pixel près. Le nombre de régions utilise un arrondi arithmétique, `floor(1 + MP**0.83)`.
- On encode les 384 × 384 pixels centraux de chaque bloc et on évalue les 320 × 320 pixels centraux de ces régions décodées. Pour un bloc plus étroit, on utilise sa dimension disponible, sans agrandir ni ajouter de bordure. Le score de recherche est le minimum des régions.
- Un essai est l’évaluation de **toutes** les régions pour un réglage. On termine l’essai engagé. Avant le suivant, la recherche sur régions s’arrête si 80 % du budget est atteint, y compris si la préparation l’a déjà consommé. Les essais sur image entière n’ont pas d’arrêt temporel dans le document ; ils sont donc bornés par le nombre d’essais et la convergence.
- Le budget inclut lecture/décodage, préparation des régions, encodages, décodages, scores et vérifications. L’encodage final et son score entier restent effectués si un réglage sur régions a passé le seuil. Le budget est donc **souple** ; il ne garantit pas une sortie en 10 s. La copie d’archivage de la sortie et l’écriture des rapports sont exclues. Un watchdog séparé limite chaque processus natif à 120 s par défaut.
- Le milieu JXL est géométrique entre les meilleures bornes passante et échouée. Pour AVIF/HEIF, on utilise la formule du document, `ceil((qko+qok)/2)`, qui est un milieu arithmétique. Les bornes sont conservées au fil des itérations, et ne sont pas remplacées par les deux derniers essais s’ils sont du même côté du seuil.
- Si la meilleure qualité autorisée échoue encore, la recherche s’arrête avec `parameter_limit` plutôt qu’une convergence réussie. Le critère d’arrêt reste la saturation du paramètre ; cette distinction rend le taux de convergence interprétable.
- Pour les JPEG en mode `perceptual_lossless`, si JXL est disponible, un candidat JXL sans perte est ajouté **même dans les expériences forçant AVIF ou HEIF**. La reconstruction du JPEG doit être identique octet pour octet ; son SSIMULACRA2 est aussi réellement mesuré. Ce candidat ne consomme aucun essai d’optimisation, mais son temps compte dans le budget. Les colonnes du candidat principal permettent de comparer séparément le codec forcé.
- Sur image entière, on garde le plus léger des candidats déjà encodés qui satisfait tous les critères ; il n’y a pas de réencodage final. Sur régions, on choisit le plus grand `d` JXL passant, ou le plus petit `q` passant, puis on encode l’image entière une fois et on applique les seuils finaux 84 / 74 / 64.

Les paramètres de vitesse restent fixes et sont enregistrés : effort JXL **5**, vitesse AVIF **6**, preset x265 **medium**, **4 threads**. Ils ne sont pas spécifiés dans `ALGO.md` ; les changer modifie les performances et potentiellement les résultats. Le chroma AVIF est configurable par mode : 444 en `perceptual_lossless`, 420 dans les deux autres modes, et automatiquement 400 pour une source grise. Le HEIF utilise x265 avec un chroma fixé à 420 dans le moteur. Il n’y a pas de balayage chroma supplémentaire.

## Fidélité technique et limites du corpus

Les candidats complets sont vérifiés avant acceptation : dimensions, image unique, profondeur décodée, orientation, modèle de couleur, profil ICC quand la source en possède un, et identité du canal alpha. Les sources grises encodées dans un conteneur RGB doivent rester grises dans leurs pixels décodés. Les images transparentes sont mesurées sur fond noir **et** blanc, en retenant le score minimum, avec conservation exacte de l’alpha.

Le corpus livré contient des images SDR de 8 bits, dont des images grises. La chaîne conserve aussi 16 bits pour JXL. Les sources de profondeur supérieure à 8 bits sont conservées telles quelles dans les expériences AVIF/HEIF : leur conversion vers 10/12 bits réduirait la précision, ce que cet essai refuse. Les images animées/multipages et les espaces de couleur autres que RGB/sRGB/Gray sont également conservés et marqués `unsupported`. La qualification HDR et celle des sources AVIF/HEIF 10/12 bits demandent une extension de la chaîne de référence.

Le profil ICC est contrôlé, mais ce banc d’essai ne certifie pas la conservation exhaustive des EXIF/XMP et des données auxiliaires. Les gains sont ceux des fichiers réellement produits par les outils. Une future intégration au logiciel devra aussi respecter ses exigences de transport de métadonnées.

## Reprise, répétitions et réglages utiles

Interrompre avec `Ctrl+C`, puis **relancer la même commande avec le même `--output`** pour reprendre. Seuls les runs terminés sont réutilisés ; un essai interrompu est rejoué intégralement. Les sorties archivées sont vérifiées par SHA-256 et recréées si elles ont disparu ou changé.

Pour étendre une référence déjà terminée aux quatre balayages, relancer avec le même `--output` en retirant `--baseline-only`. Les références compatibles sont réutilisées et les nouvelles comparaisons sont ajoutées au rapport.

La configuration de référence, le code, la spécification et l’environnement doivent correspondre pour poursuivre dans le même dossier. Après modification de ceux-ci **ou du contenu des photos**, choisir un autre `--output` ; cela évite de mélanger des résultats incompatibles. Les dossiers sont protégés par `run.lock`. Si le processus a été tué brutalement, vérifier qu’il n’est plus actif avant de retirer ce verrou.

```powershell
# Reconstruire tous les tableaux, sans traitement d’image.
.\tests\compressionTest\run.ps1 --report-only --output tests/compressionTest/results/complet

# Rejouer les runs en erreur.
.\tests\compressionTest\run.ps1 --output tests/compressionTest/results/complet --retry-errors

# Trois répétitions indépendantes ; ordre déterministe mélangé pour réduire le biais d’ordre.
.\tests\compressionTest\run.ps1 --repeats 3 --seed 123 --output tests/compressionTest/results/repetitions

# Tester un dossier externe sans modifier ses sources.
.\tests\compressionTest\run.ps1 --dataset 'D:\Photos' --output tests/compressionTest/results/mes-photos

# Utiliser le choix de codec prioritaire du document : JXL, sinon AVIF, sinon HEIF.
.\tests\compressionTest\run.ps1 --codecs auto --baseline-only --output tests/compressionTest/results/auto
```

Autres options : `--native-dir`, `--workers`, `--threads`, `--keep-outputs none`, `--limit`, `--include`, `--modes`, `--codecs`, `--attempts`, `--budget-seconds`. Les deux dernières modifient la référence ; le balayage du paramètre concerné utilise ensuite les valeurs de sa grille. Sans `--allow-missing-codecs`, un encodeur absent ou incapable d’un aller-retour fait échouer le contrôle préalable. Avec cette option, les cas absents restent explicitement marqués dans les rapports.

## Vérifier le banc d’essai

```powershell
python -m unittest discover -s tests/compressionTest -p 'test_*.py' -v

# Activer aussi les vrais encodeurs : alpha, 16 bits, JPEG reconstructible et multipage.
$env:PIXSEEK_NATIVE_TESTS = '1'
python -m unittest discover -s tests/compressionTest -p 'test_*.py' -v
```

Les tests vérifient notamment l’encadrement après plusieurs dichotomies, la convergence aux frontières, les deux contraintes de gain, la géométrie des régions, l’isolation des hyperparamètres et l’absence de gonflement des scores par les originaux conservés.
