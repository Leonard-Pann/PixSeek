# Validation du 13 décembre 2026

Le banc d’essai a été exécuté sur les **30 photos** de `TestDataset/CompressionTest/photos`, avec les trois modes et les trois codecs : **270 runs de référence terminés sans erreur**. Les **16 tests automatisés**, dont les aller-retours natifs, passent. La reprise a réutilisé les 270 résultats sans réencodage de ces cas ; les empreintes des sources et des sorties archivées ont été vérifiées.

Les détails sont dans [le rapport de référence](results/baseline-30/report.html), [la synthèse CSV](results/baseline-30/summary.csv) et [la vérification d’intégrité](results/baseline-30/verification.json).

| Mode | Codec forcé | Sorties compressées / 30 | Gain pondéré | Temps moyen / photo | Convergence |
|---|---|---:|---:|---:|---:|
| Perceptual Lossless | JXL | 17 | 58,0 % | 6,25 s | 0 % |
| Perceptual Lossless | AVIF | 21 | 60,1 % | 7,98 s | 0 % |
| Perceptual Lossless | HEIF | 16 | 53,0 % | 7,61 s | 0 % |
| Quality | JXL | 28 | 72,3 % | 6,66 s | 0 % |
| Quality | AVIF | 24 | 65,3 % | 7,89 s | 0 % |
| Quality | HEIF | 25 | 67,0 % | 7,72 s | 0 % |
| Best Compression | JXL | 26 | 79,5 % | 7,12 s | 40,0 % |
| Best Compression | AVIF | 19 | 69,0 % | 8,27 s | 56,7 % |
| Best Compression | HEIF | 23 | 75,2 % | 7,88 s | 6,7 % |

Le gain pondéré est calculé sur les octets cumulés des 30 sources, en incluant les originaux conservés avec un gain nul. Il donne davantage de poids aux gros fichiers, notamment PNG/TIFF. La moyenne des pourcentages par photo et les résultats par taille sont également disponibles dans les CSV. En Perceptual Lossless, le candidat JPEG→JXL sans perte peut gagner même lorsque le codec principal forcé est AVIF ou HEIF, conformément au protocole ; les candidats principaux sont distingués dans les résultats.

Ces chiffres mesurent cette implémentation Python et les versions natives locales avec effort JXL 5, vitesse AVIF 6, x265 medium et 4 threads. Ils ne constituent pas une comparaison instrumentée avec l’ancien algorithme C#.

## Points à examiner avant de choisir les constantes

- **Convergence et sortie acceptable sont distinctes.** Les trois ou quatre essais de référence ne suffisent ici à aucun cas des modes Perceptual Lossless et Quality pour satisfaire le critère de convergence. Une sortie peut néanmoins passer les seuils et être retenue.
- **Le budget de 10 s est souple.** Selon la combinaison, 30 à 33,3 % des cas le dépassent, principalement les grandes photos. Les moyennes inférieures à 10 s masquent cette dispersion. Consulter le p95, les phases et chaque dépassement avant de choisir un budget.
- **Le minimum absolu peut rendre toute compression impossible.** `08_record_player_small.jpg` pèse 44 064 octets, moins que le gain minimal de 65 536 octets du mode Best Compression. Un candidat JXL de 7 316 octets obtient pourtant SSIMULACRA2 70,912 et passe le seuil de qualité. Il est rejeté par le seuil absolu, quel que soit le gain relatif.
- **Les régions ne suffisent pas à certifier l’image entière.** Par exemple, `11_desk_medium.avif` encodé en AVIF/Quality passe la recherche sur régions mais obtient seulement 72,453 au contrôle entier, sous le seuil final de 74. L’original est conservé.

Les balayages isolés servent à mesurer les effets des quatre hyperparamètres. Ils ne prouvent pas qu’une combinaison des meilleurs paramètres isolés sera optimale. Une configuration combinée doit être rejouée sur les 30 photos, avec un nouveau dossier de résultats.

## Contrôle des quatre balayages

Les quatre scripts ont aussi été exécutés ensemble sur `medium/15_valley_sun_medium.webp`, en mode Quality et avec les trois codecs : **60 runs physiques, 72 lignes comparatives, aucune erreur**. Ce contrôle couvre chaque valeur des quatre grilles de ce mode. Son [rapport](results/grid-check/report.html) et ses [résultats détaillés](results/grid-check/results.csv) vérifient le fonctionnement de la campagne ; une seule photo ne suffit pas à choisir des constantes générales.

Un résultat illustre l’intérêt de mesurer le gain final en plus de la convergence : pour JXL, avec distance initiale 1 et pas 1,5, la limite de quatre essais produit une sortie à SSIMULACRA2 **78,365**, avec **38,3 % de gain**. En autorisant dix essais, la recherche converge après six essais mais le candidat entier obtient **73,685**, sous le seuil final 74. L’original est alors conservé et le gain devient nul. Les autres paramètres sont identiques.

La campagne complète livrée représente **5 400 runs physiques / 6 480 lignes comparatives** sur les 30 photos. Elle est prête à être lancée ; ces 270 références ne constituent pas cette campagne exhaustive.

## Exécution parallèle ajoutée

L’option `--workers 8` traite huit cas simultanément. Elle utilise par défaut un thread par encodeur ; `--threads` permet de changer ce second réglage. Les 23 tests automatisés couvrent aussi la limite de concurrence, l’arrêt des processus natifs des cas annulés et la séparation des profils dans les synthèses.

Un [contrôle natif](results/parallel-8-check/report.html) de 27 cas, sur une photo de chaque taille, avec les trois modes et codecs, s’est terminé sans erreur avec huit workers. Son budget a été fixé à 30 s pour exercer les encodages complets sous concurrence ; ses durées ne se comparent donc pas directement aux références à 10 s.

Une [comparaison de débit](results/parallel-performance-check/comparison.json), effectuée séparément sur neuf cas du même petit JPEG, donne **29,61 s en séquentiel contre 8,59 s avec huit workers**, soit **×3,45**. Les encodeurs utilisent un thread dans les deux profils. Les tailles, scores et réglages retenus sont identiques. Il s’agit d’un contrôle avec une seule répétition, pas d’une estimation du temps de la campagne complète.

Les mesures parallèles sont enregistrées dans des dossiers distincts : la concurrence CPU peut allonger chaque essai, faire atteindre le budget plus tôt et modifier le résultat de la recherche sur régions. Les dossiers de référence précédents restent disponibles pour consultation.
