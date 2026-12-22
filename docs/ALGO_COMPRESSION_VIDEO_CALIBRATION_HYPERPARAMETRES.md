# Algo Compression Vidéo Calibration Hyperparamètres

**Terminé** · 10440 / 10440 parcours sur 30 vidéos. Erreurs avec gain nul à reprendre · 0.

## Méthode de calibration

Les trois cibles de qualité ont été fixées après examen visuel de 15 vidéos réencodées à différents niveaux de qualité. Le banc teste ensuite **un seul paramètre à la fois** sur 30 vidéos (44,55 min au total), en gardant les autres réglages du témoin. Il compare AV1 NVENC, HEVC NVENC, x265 et VP9 libvpx sur une GeForce RTX 5070 et un Core i5-12400. Les seuils de Perceptual Lossless, Quality et Best Compression sont respectivement de **91, 86 et 82**.

Pour chaque vidéo, les extraits sont centrés dans des intervalles réguliers. Les marges de 0,5 s avant et 0,25 s après chaque extrait sont exclues de la mesure. Le banc ajuste q par pas constant sur les mêmes extraits jusqu’à encadrer la cible ou atteindre une condition d’arrêt de [l’algorithme](ALGO_COMPRESSION_VIDEO.md). Le budget en secondes vaut `C + S × P`.

Parmi les essais qui atteignent la cible, le banc retient celui qui produit le moins d’octets vidéo utiles. Il estime la taille finale à partir du débit vidéo mesuré et de 96 kbit/s par piste audio Opus. Sans essai admissible ou si la taille estimée atteint celle de la source, il conserve l’original. Sinon, il encode le fichier entier et vérifie le gain réel. Le [protocole du benchmark](../tests/VideoBenchmark/README.md) détaille les réglages et la réutilisation des mesures.

## Lecture des tableaux

Chaque vidéo a le même poids. Durées moyennes en **secondes par minute**, sous la forme **total (encodage)**. Total inclut détection, extraction, recherche, encodage et contrôles par minute source, copies comprises. Encodage mesure le MKV seul par minute effectivement réencodée, y compris les fichiers ensuite rejetés pour taille. Un tiret indique qu’aucun MKV n’a été produit. Gain moyen des pourcentages par vidéo, copies à zéro.

Les durées sont reconstruites à partir des chronométrages physiques, y compris ceux réutilisés. Le temps de calcul économisé par le cache ne modifie pas les budgets. Score sur toutes les images utiles (75 % moyenne et 25 % P10). Temps VMAF exclu. P = largeur × hauteur × FPS × durée en secondes / 62 208 000. Gains minimaux de 5, 10 et 15 %. Aucun contrôle VMAF intégral.

★ marque le témoin. La recommandation locale maximise le gain sous budget moyen par tranche, puis privilégie le temps total le plus court à 0,5 point de gain près. Les ex æquo exacts sont indiqués. Pas de classement avant une couverture complète sans erreur. Les paramètres sont comparés séparément. Leur combinaison reste à valider.

Les tranches non couvertes ne permettent aucune estimation. 20–60 s (23) · 1–5 min (4) · 5–15 min (3).

[Résultats agrégés](../artifacts/HyperparametreCalibration/run-fcb5dee920d63d21/synthese.csv) · [Détail des parcours](../artifacts/HyperparametreCalibration/run-fcb5dee920d63d21/parcours.csv) · [Trajectoires](../artifacts/HyperparametreCalibration/run-fcb5dee920d63d21/mesures.jsonl)

## Estimations par paramètre

| Encodeur | Paramètre | Tranche | PL | Quality | Best |
|---|---|---|---|---|---|
| av1_nvenc | Qualité initiale q₀ (PL / Quality / Best) | Toutes | 31 | 38 | 43 |
| av1_nvenc | Pas p | Toutes | 5 | 5 | 3 |
| av1_nvenc | Borne minimale de q | Toutes | 14 | 10 | 10 |
| av1_nvenc | Borne maximale de q | Toutes | 52 | 46 | 56 |
| av1_nvenc | Nombre maximal d’essais | Toutes | 5 | 4 | 4 |
| av1_nvenc | Budget fixe C (s) | Toutes | 5 | 5 | 5 |
| av1_nvenc | Pente S (s par 62 208 000 pixels) | Toutes | 0,50 | 0,50 | 0,50 |
| av1_nvenc | Nombre d’extraits N | 20–60 s | 6 | 6 | 6 |
| av1_nvenc | Nombre d’extraits N | 1–5 min | 6 | 6 | 6 |
| av1_nvenc | Nombre d’extraits N | 5–15 min | 8 | 6 | 6 |
| av1_nvenc | Durée utile L (s) | 20–60 s | 1 | 1 | 0,50 |
| av1_nvenc | Durée utile L (s) | 1–5 min | 0,50 | 0,50 | 0,50 |
| av1_nvenc | Durée utile L (s) | 5–15 min | 1 | 1 | 1 |
| av1_nvenc | Preset | Toutes | p2 | p5 | p5 |
| hevc_nvenc | Qualité initiale q₀ (PL / Quality / Best) | Toutes | 26 | 32 | 36 |
| hevc_nvenc | Pas p | Toutes | 4 | 2 | 4 |
| hevc_nvenc | Borne minimale de q | Toutes | 14 | 10 = 6 = 14 | 10 = 6 = 14 |
| hevc_nvenc | Borne maximale de q | Toutes | 45 = 39 = 49 | 39 | 39 |
| hevc_nvenc | Nombre maximal d’essais | Toutes | 4 | 4 | 3 |
| hevc_nvenc | Budget fixe C (s) | Toutes | 5 | 5 | 5 |
| hevc_nvenc | Pente S (s par 62 208 000 pixels) | Toutes | 0,50 | 0,50 | 0,50 |
| hevc_nvenc | Nombre d’extraits N | 20–60 s | 4 | 4 | 4 |
| hevc_nvenc | Nombre d’extraits N | 1–5 min | 6 | 6 | 6 |
| hevc_nvenc | Nombre d’extraits N | 5–15 min | 8 | 6 | 6 |
| hevc_nvenc | Durée utile L (s) | 20–60 s | 1 | 1,50 | 1 |
| hevc_nvenc | Durée utile L (s) | 1–5 min | 0,50 | 0,50 | 0,50 |
| hevc_nvenc | Durée utile L (s) | 5–15 min | 1 | 1 | 2 |
| hevc_nvenc | Preset | Toutes | p5 | p5 | p5 |
| libx265 | Qualité initiale q₀ (PL / Quality / Best) | Toutes | 20 | 23 | 28 |
| libx265 | Pas p | Toutes | 3 | 3 | 3 |
| libx265 | Borne minimale de q | Toutes | 14 | 14 | 14 |
| libx265 | Borne maximale de q | Toutes | 45 = 39 = 49 | 45 = 39 = 49 | 45 = 39 = 49 |
| libx265 | Nombre maximal d’essais | Toutes | 3 | 3 | 2 |
| libx265 | Budget fixe C (s) | Toutes | 10 = 5 = 15 = 20 | 10 = 5 = 15 = 20 | 10 = 5 = 15 = 20 |
| libx265 | Pente S (s par 62 208 000 pixels) | Toutes | 1 | 1 | 1 |
| libx265 | Nombre d’extraits N | 20–60 s | 2 | 6 | 4 |
| libx265 | Nombre d’extraits N | 1–5 min | 6 | 8 | 6 |
| libx265 | Nombre d’extraits N | 5–15 min | 8 | 6 | 6 |
| libx265 | Durée utile L (s) | 20–60 s | 0,50 | 0,50 | 1 |
| libx265 | Durée utile L (s) | 1–5 min | 0,50 | 0,50 | 0,50 |
| libx265 | Durée utile L (s) | 5–15 min | 1 | 1 | 1 |
| libx265 | Preset | Toutes | superfast | superfast | superfast |
| libx265 | Pools x265 | Toutes | 8 | 8 | 8 |
| libvpx-vp9 | Qualité initiale q₀ (PL / Quality / Best) | Toutes | 30 | 37 | 37 |
| libvpx-vp9 | Pas p | Toutes | 7 | 4 | 4 |
| libvpx-vp9 | Borne minimale de q | Toutes | 12 | 8 = 4 | 8 = 4 = 12 |
| libvpx-vp9 | Borne maximale de q | Toutes | 55 = 49 = 59 | 49 | 49 |
| libvpx-vp9 | Nombre maximal d’essais | Toutes | 4 | 4 | 4 |
| libvpx-vp9 | Budget fixe C (s) | Toutes | 5 | 10 = 5 = 15 = 20 | 10 = 5 = 15 = 20 |
| libvpx-vp9 | Pente S (s par 62 208 000 pixels) | Toutes | 1 | 1 = 1,50 | 1 |
| libvpx-vp9 | Nombre d’extraits N | 20–60 s | 4 | 6 | 6 |
| libvpx-vp9 | Nombre d’extraits N | 1–5 min | 6 | 6 | 6 |
| libvpx-vp9 | Nombre d’extraits N | 5–15 min | 6 | 8 | 6 |
| libvpx-vp9 | Durée utile L (s) | 20–60 s | 0,50 | 0,50 | 1 |
| libvpx-vp9 | Durée utile L (s) | 1–5 min | 0,50 | 0,50 | 1 |
| libvpx-vp9 | Durée utile L (s) | 5–15 min | 1 | 1 | 1 |
| libvpx-vp9 | Effort VP9 (cpu-used) | Toutes | 5 | 5 | 5 |
| libvpx-vp9 | Deadline VP9 | Toutes | realtime | realtime | realtime |
| libvpx-vp9 | VP9 row-mt | Toutes | 1 | 1 | 1 |
| libvpx-vp9 | VP9 tile-columns | Toutes | 1 | 2 | 2 |
| libvpx-vp9 | VP9 lag-in-frames | Toutes | 0 | 0 | 0 |

## av1_nvenc

Profil témoin `p4/0/0/0/0` · q₀ 26 / 33 / 38 · p 5 · q 10–52 · 4 essais · B = 10 + 1 × P.

### Qualité initiale q₀ (PL / Quality / Best)

| Tranche | Valeur | PL s/min | Gain PL | Quality s/min | Gain Quality | Best s/min | Gain Best |
|---|---|---|---|---|---|---|---|
| Toutes | 26 / 33 / 38 ★ | 14,50 (5,38) | 41,05 % | 13,97 (4,76) | 59,39 % | 13,76 (4,52) | 68,30 % |
| Toutes | 21 / 28 / 33 | 14,71 (5,35) | 38,18 % | 14,39 (4,76) | 58,21 % | 14,26 (4,53) | 67,80 % |
| Toutes | 31 / 38 / 43 | 13,81 (5,34) | 42,00 % | 13,36 (4,77) | 59,74 % | 13,04 (4,52) | 68,30 % |

### Pas p

| Tranche | Valeur | PL s/min | Gain PL | Quality s/min | Gain Quality | Best s/min | Gain Best |
|---|---|---|---|---|---|---|---|
| Toutes | 5 ★ | 14,50 (5,38) | 41,05 % | 13,97 (4,76) | 59,39 % | 13,76 (4,52) | 68,30 % |
| Toutes | 3 | 14,63 (5,15) | 37,99 % | 14,31 (4,75) | 59,49 % | 14,04 (4,50) | 70,29 % |
| Toutes | 8 | 13,68 (5,44) | 37,44 % | 13,60 (4,78) | 56,89 % | 13,13 (4,66) | 66,87 % |

### Borne minimale de q

| Tranche | Valeur | PL s/min | Gain PL | Quality s/min | Gain Quality | Best s/min | Gain Best |
|---|---|---|---|---|---|---|---|
| Toutes | 10 ★ | 14,50 (5,38) | 41,05 % | 13,97 (4,76) | 59,39 % | 13,76 (4,52) | 68,30 % |
| Toutes | 6 | 14,50 (5,38) | 41,05 % | 13,97 (4,76) | 59,39 % | 13,76 (4,52) | 68,30 % |
| Toutes | 14 | 14,49 (5,38) | 41,05 % | 13,97 (4,76) | 59,39 % | 13,76 (4,52) | 68,30 % |

### Borne maximale de q

| Tranche | Valeur | PL s/min | Gain PL | Quality s/min | Gain Quality | Best s/min | Gain Best |
|---|---|---|---|---|---|---|---|
| Toutes | 52 ★ | 14,50 (5,38) | 41,05 % | 13,97 (4,76) | 59,39 % | 13,76 (4,52) | 68,30 % |
| Toutes | 46 | 14,50 (5,38) | 41,05 % | 13,96 (4,75) | 59,63 % | 13,36 (4,52) | 67,34 % |
| Toutes | 56 | 14,50 (5,38) | 41,05 % | 13,97 (4,76) | 59,39 % | 13,74 (4,52) | 68,39 % |

### Nombre maximal d’essais

| Tranche | Valeur | PL s/min | Gain PL | Quality s/min | Gain Quality | Best s/min | Gain Best |
|---|---|---|---|---|---|---|---|
| Toutes | 4 ★ | 14,50 (5,38) | 41,05 % | 13,97 (4,76) | 59,39 % | 13,76 (4,52) | 68,30 % |
| Toutes | 2 | 13,34 (5,87) | 28,43 % | 12,87 (4,81) | 52,91 % | 12,37 (4,76) | 63,23 % |
| Toutes | 3 | 13,70 (5,35) | 38,18 % | 13,49 (4,76) | 58,21 % | 13,31 (4,53) | 67,80 % |
| Toutes | 5 | 14,66 (5,34) | 42,00 % | 14,15 (4,77) | 59,74 % | 13,76 (4,52) | 68,30 % |
| Toutes | 6 | 14,75 (5,34) | 42,00 % | 14,15 (4,77) | 59,74 % | 13,76 (4,52) | 68,30 % |

### Budget fixe C (s)

| Tranche | Valeur | PL s/min | Gain PL | Quality s/min | Gain Quality | Best s/min | Gain Best |
|---|---|---|---|---|---|---|---|
| Toutes | 10 ★ | 14,50 (5,38) | 41,05 % | 13,97 (4,76) | 59,39 % | 13,76 (4,52) | 68,30 % |
| Toutes | 5 | 14,49 (5,38) | 41,05 % | 13,97 (4,76) | 59,39 % | 13,76 (4,52) | 68,30 % |
| Toutes | 15 | 14,50 (5,38) | 41,05 % | 13,97 (4,76) | 59,39 % | 13,77 (4,52) | 68,30 % |
| Toutes | 20 | 14,50 (5,38) | 41,05 % | 13,97 (4,76) | 59,39 % | 13,77 (4,52) | 68,30 % |

### Pente S (s par 62 208 000 pixels)

| Tranche | Valeur | PL s/min | Gain PL | Quality s/min | Gain Quality | Best s/min | Gain Best |
|---|---|---|---|---|---|---|---|
| Toutes | 1 ★ | 14,50 (5,38) | 41,05 % | 13,97 (4,76) | 59,39 % | 13,76 (4,52) | 68,30 % |
| Toutes | 0,50 | 14,49 (5,38) | 41,05 % | 13,97 (4,76) | 59,39 % | 13,76 (4,52) | 68,30 % |
| Toutes | 1,50 | 14,50 (5,38) | 41,05 % | 13,97 (4,76) | 59,39 % | 13,77 (4,52) | 68,30 % |
| Toutes | 2 | 14,50 (5,38) | 41,05 % | 13,97 (4,76) | 59,39 % | 13,77 (4,52) | 68,30 % |

### Nombre d’extraits N

| Tranche | Valeur | PL s/min | Gain PL | Quality s/min | Gain Quality | Best s/min | Gain Best |
|---|---|---|---|---|---|---|---|
| 20–60 s | 4 ★ | 17,90 (6,23) | 42,10 % | 17,04 (5,76) | 60,00 % | 16,81 (5,37) | 69,61 % |
| 20–60 s | 2 | 13,70 (6,80) | 40,90 % | 13,53 (5,40) | 60,44 % | 13,15 (5,36) | 70,75 % |
| 20–60 s | 6 | 20,41 (6,52) | 43,22 % | 19,47 (5,54) | 63,49 % | 19,26 (5,36) | 71,68 % |
| 20–60 s | 8 | 23,01 (6,54) | 42,57 % | 22,34 (5,76) | 59,19 % | 21,76 (5,37) | 69,49 % |
| 1–5 min | 6 ★ | 5,09 (1,75) | 45,26 % | 5,72 (1,73) | 68,97 % | 5,62 (1,71) | 74,75 % |
| 1–5 min | 4 | 4,27 (1,74) | 31,92 % | 4,89 (1,74) | 60,23 % | 4,60 (1,71) | 73,63 % |
| 1–5 min | 8 | 5,38 (1,75) | 42,86 % | 6,23 (1,74) | 62,11 % | 5,94 (1,71) | 74,75 % |
| 1–5 min | 10 | 6,08 (1,75) | 42,86 % | 6,75 (1,74) | 62,11 % | 6,47 (1,71) | 74,75 % |
| 5–15 min | 8 ★ | 0,94 (0,92) | 27,34 % | 1,43 (0,91) | 41,96 % | 1,28 (0,87) | 49,63 % |
| 5–15 min | 6 | 0,96 (0,95) | 24,26 % | 1,36 (0,91) | 41,96 % | 1,19 (0,87) | 49,63 % |
| 5–15 min | 10 | 1,10 (0,95) | 24,26 % | 1,49 (0,91) | 41,96 % | 1,33 (0,87) | 49,63 % |
| 5–15 min | 12 | 1,13 (0,95) | 24,26 % | 1,52 (0,91) | 41,96 % | 1,36 (0,87) | 49,63 % |

### Durée utile L (s)

| Tranche | Valeur | PL s/min | Gain PL | Quality s/min | Gain Quality | Best s/min | Gain Best |
|---|---|---|---|---|---|---|---|
| 20–60 s | 1 ★ | 17,90 (6,23) | 42,10 % | 17,04 (5,76) | 60,00 % | 16,81 (5,37) | 69,61 % |
| 20–60 s | 0,50 | 15,89 (6,53) | 40,90 % | 15,32 (5,78) | 59,30 % | 15,19 (5,18) | 69,61 % |
| 20–60 s | 1,50 | 18,65 (6,23) | 42,10 % | 17,84 (5,76) | 59,79 % | 17,71 (5,37) | 69,61 % |
| 1–5 min | 1 ★ | 5,09 (1,75) | 45,26 % | 5,72 (1,73) | 68,97 % | 5,62 (1,71) | 74,75 % |
| 1–5 min | 0,50 | 4,44 (1,75) | 45,26 % | 5,01 (1,73) | 68,97 % | 4,94 (1,71) | 75,32 % |
| 1–5 min | 1,50 | 5,17 (1,75) | 45,26 % | 6,01 (1,74) | 63,23 % | 5,75 (1,71) | 74,75 % |
| 5–15 min | 1,50 ★ | 0,94 (0,92) | 27,34 % | 1,43 (0,91) | 41,96 % | 1,28 (0,87) | 49,63 % |
| 5–15 min | 1 | 0,83 (0,92) | 27,34 % | 1,38 (0,91) | 41,96 % | 1,23 (0,87) | 49,63 % |
| 5–15 min | 2 | 0,93 (0,92) | 27,34 % | 1,45 (0,91) | 41,96 % | 1,29 (0,87) | 49,63 % |

### Preset

| Tranche | Valeur | PL s/min | Gain PL | Quality s/min | Gain Quality | Best s/min | Gain Best |
|---|---|---|---|---|---|---|---|
| Toutes | p4 ★ | 14,50 (5,38) | 41,05 % | 13,97 (4,76) | 59,39 % | 13,76 (4,52) | 68,30 % |
| Toutes | p2 | 13,52 (4,93) | 41,04 % | 13,25 (4,46) | 59,03 % | 13,07 (4,16) | 68,28 % |
| Toutes | p5 | 14,29 (5,41) | 41,05 % | 13,84 (4,81) | 59,49 % | 13,69 (4,58) | 69,66 % |
| Toutes | p6 | 15,23 (6,13) | 41,14 % | 14,80 (5,49) | 59,58 % | 14,70 (5,23) | 68,34 % |

## hevc_nvenc

Profil témoin `p4/0/0/0/0` · q₀ 22 / 28 / 32 · p 4 · q 10–45 · 4 essais · B = 10 + 1 × P.

### Qualité initiale q₀ (PL / Quality / Best)

| Tranche | Valeur | PL s/min | Gain PL | Quality s/min | Gain Quality | Best s/min | Gain Best |
|---|---|---|---|---|---|---|---|
| Toutes | 22 / 28 / 32 ★ | 13,05 (5,33) | 37,75 % | 12,83 (4,73) | 56,16 % | 12,57 (4,44) | 66,39 % |
| Toutes | 18 / 24 / 28 | 13,40 (5,59) | 35,36 % | 13,48 (4,72) | 55,56 % | 13,25 (4,44) | 66,39 % |
| Toutes | 26 / 32 / 36 | 12,58 (5,32) | 38,04 % | 12,35 (4,73) | 56,16 % | 12,02 (4,44) | 66,39 % |

### Pas p

| Tranche | Valeur | PL s/min | Gain PL | Quality s/min | Gain Quality | Best s/min | Gain Best |
|---|---|---|---|---|---|---|---|
| Toutes | 4 ★ | 13,05 (5,33) | 37,75 % | 12,83 (4,73) | 56,16 % | 12,57 (4,44) | 66,39 % |
| Toutes | 2 | 13,63 (5,48) | 32,85 % | 13,42 (4,67) | 58,15 % | 13,06 (4,57) | 66,81 % |
| Toutes | 6 | 12,17 (5,35) | 33,72 % | 12,73 (4,92) | 52,77 % | 12,16 (4,44) | 64,12 % |

### Borne minimale de q

| Tranche | Valeur | PL s/min | Gain PL | Quality s/min | Gain Quality | Best s/min | Gain Best |
|---|---|---|---|---|---|---|---|
| Toutes | 10 ★ | 13,05 (5,33) | 37,75 % | 12,83 (4,73) | 56,16 % | 12,57 (4,44) | 66,39 % |
| Toutes | 6 | 13,05 (5,33) | 37,75 % | 12,83 (4,73) | 56,16 % | 12,57 (4,44) | 66,39 % |
| Toutes | 14 | 13,00 (5,33) | 37,75 % | 12,83 (4,73) | 56,16 % | 12,57 (4,44) | 66,39 % |

### Borne maximale de q

| Tranche | Valeur | PL s/min | Gain PL | Quality s/min | Gain Quality | Best s/min | Gain Best |
|---|---|---|---|---|---|---|---|
| Toutes | 45 ★ | 13,05 (5,33) | 37,75 % | 12,83 (4,73) | 56,16 % | 12,57 (4,44) | 66,39 % |
| Toutes | 39 | 13,05 (5,33) | 37,75 % | 12,81 (4,72) | 56,25 % | 12,41 (4,43) | 66,74 % |
| Toutes | 49 | 13,05 (5,33) | 37,75 % | 12,83 (4,73) | 56,16 % | 12,57 (4,44) | 66,39 % |

### Nombre maximal d’essais

| Tranche | Valeur | PL s/min | Gain PL | Quality s/min | Gain Quality | Best s/min | Gain Best |
|---|---|---|---|---|---|---|---|
| Toutes | 4 ★ | 13,05 (5,33) | 37,75 % | 12,83 (4,73) | 56,16 % | 12,57 (4,44) | 66,39 % |
| Toutes | 2 | 11,80 (5,59) | 27,14 % | 11,86 (4,88) | 50,88 % | 11,55 (4,68) | 63,44 % |
| Toutes | 3 | 12,75 (5,35) | 35,58 % | 12,64 (4,72) | 55,56 % | 12,40 (4,44) | 66,39 % |
| Toutes | 5 | 13,18 (5,33) | 37,75 % | 12,94 (4,73) | 56,16 % | 12,57 (4,44) | 66,39 % |
| Toutes | 6 | 13,18 (5,33) | 37,75 % | 12,94 (4,73) | 56,16 % | 12,57 (4,44) | 66,39 % |

### Budget fixe C (s)

| Tranche | Valeur | PL s/min | Gain PL | Quality s/min | Gain Quality | Best s/min | Gain Best |
|---|---|---|---|---|---|---|---|
| Toutes | 10 ★ | 13,05 (5,33) | 37,75 % | 12,83 (4,73) | 56,16 % | 12,57 (4,44) | 66,39 % |
| Toutes | 5 | 13,05 (5,33) | 37,75 % | 12,83 (4,73) | 56,16 % | 12,56 (4,44) | 66,39 % |
| Toutes | 15 | 13,05 (5,33) | 37,75 % | 12,83 (4,73) | 56,16 % | 12,57 (4,44) | 66,39 % |
| Toutes | 20 | 13,05 (5,33) | 37,75 % | 12,83 (4,73) | 56,16 % | 12,57 (4,44) | 66,39 % |

### Pente S (s par 62 208 000 pixels)

| Tranche | Valeur | PL s/min | Gain PL | Quality s/min | Gain Quality | Best s/min | Gain Best |
|---|---|---|---|---|---|---|---|
| Toutes | 1 ★ | 13,05 (5,33) | 37,75 % | 12,83 (4,73) | 56,16 % | 12,57 (4,44) | 66,39 % |
| Toutes | 0,50 | 13,05 (5,33) | 37,75 % | 12,83 (4,73) | 56,16 % | 12,56 (4,44) | 66,39 % |
| Toutes | 1,50 | 13,05 (5,33) | 37,75 % | 12,83 (4,73) | 56,16 % | 12,57 (4,44) | 66,39 % |
| Toutes | 2 | 13,05 (5,33) | 37,75 % | 12,83 (4,73) | 56,16 % | 12,57 (4,44) | 66,39 % |

### Nombre d’extraits N

| Tranche | Valeur | PL s/min | Gain PL | Quality s/min | Gain Quality | Best s/min | Gain Best |
|---|---|---|---|---|---|---|---|
| 20–60 s | 4 ★ | 16,07 (6,18) | 38,18 % | 15,61 (5,72) | 56,87 % | 15,32 (5,28) | 67,90 % |
| 20–60 s | 2 | 12,21 (6,69) | 35,25 % | 12,19 (5,48) | 56,34 % | 11,79 (5,27) | 66,15 % |
| 20–60 s | 6 | 18,19 (6,69) | 36,28 % | 18,09 (5,48) | 56,84 % | 17,44 (5,08) | 68,01 % |
| 20–60 s | 8 | 20,75 (6,49) | 36,77 % | 20,55 (5,49) | 55,13 % | 19,97 (5,27) | 67,44 % |
| 1–5 min | 6 ★ | 4,84 (1,68) | 43,31 % | 5,47 (1,69) | 62,31 % | 5,15 (1,63) | 75,65 % |
| 1–5 min | 4 | 3,29 (2,07) | 27,07 % | 4,48 (1,68) | 57,62 % | 4,21 (1,63) | 73,00 % |
| 1–5 min | 8 | 4,49 (2,07) | 38,63 % | 5,52 (1,68) | 60,63 % | 5,30 (1,64) | 74,68 % |
| 1–5 min | 10 | 4,89 (2,10) | 34,48 % | 5,99 (1,68) | 60,63 % | 5,79 (1,64) | 74,68 % |
| 5–15 min | 8 ★ | 0,84 (0,83) | 27,02 % | 1,32 (0,87) | 42,46 % | 1,31 (0,87) | 42,46 % |
| 5–15 min | 6 | 0,84 (0,87) | 23,36 % | 1,23 (0,87) | 42,46 % | 1,11 (0,82) | 48,82 % |
| 5–15 min | 10 | 0,95 (0,87) | 23,36 % | 1,33 (0,87) | 42,46 % | 1,33 (0,87) | 42,46 % |
| 5–15 min | 12 | 0,97 (0,87) | 23,36 % | 1,37 (0,87) | 42,46 % | 1,35 (0,87) | 42,46 % |

### Durée utile L (s)

| Tranche | Valeur | PL s/min | Gain PL | Quality s/min | Gain Quality | Best s/min | Gain Best |
|---|---|---|---|---|---|---|---|
| 20–60 s | 1 ★ | 16,07 (6,18) | 38,18 % | 15,61 (5,72) | 56,87 % | 15,32 (5,28) | 67,90 % |
| 20–60 s | 0,50 | 14,27 (6,49) | 37,16 % | 13,94 (5,72) | 56,87 % | 13,65 (5,28) | 67,02 % |
| 20–60 s | 1,50 | 16,71 (6,18) | 38,18 % | 16,37 (5,72) | 57,79 % | 15,83 (5,27) | 68,21 % |
| 1–5 min | 1 ★ | 4,84 (1,68) | 43,31 % | 5,47 (1,69) | 62,31 % | 5,15 (1,63) | 75,65 % |
| 1–5 min | 0,50 | 4,07 (1,68) | 43,31 % | 4,82 (1,69) | 62,31 % | 4,39 (1,63) | 75,65 % |
| 1–5 min | 1,50 | 4,81 (1,68) | 43,31 % | 5,55 (1,69) | 62,31 % | 5,13 (1,64) | 74,68 % |
| 5–15 min | 1,50 ★ | 0,84 (0,83) | 27,02 % | 1,32 (0,87) | 42,46 % | 1,31 (0,87) | 42,46 % |
| 5–15 min | 1 | 0,78 (0,83) | 27,02 % | 1,26 (0,87) | 42,46 % | 1,24 (0,87) | 42,46 % |
| 5–15 min | 2 | 0,83 (0,83) | 27,02 % | 1,31 (0,87) | 42,46 % | 1,26 (0,87) | 44,22 % |

### Preset

| Tranche | Valeur | PL s/min | Gain PL | Quality s/min | Gain Quality | Best s/min | Gain Best |
|---|---|---|---|---|---|---|---|
| Toutes | p4 ★ | 13,05 (5,33) | 37,75 % | 12,83 (4,73) | 56,16 % | 12,57 (4,44) | 66,39 % |
| Toutes | p2 | 10,95 (4,44) | 32,21 % | 11,68 (4,20) | 53,94 % | 11,43 (3,87) | 64,87 % |
| Toutes | p5 | 12,92 (5,39) | 37,77 % | 12,73 (4,76) | 56,18 % | 12,37 (4,49) | 66,57 % |
| Toutes | p6 | 19,39 (10,74) | 37,87 % | 19,43 (9,59) | 56,44 % | 19,34 (9,11) | 66,88 % |

## libx265

Profil témoin `ultrafast/6` · q₀ 15 / 18 / 23 · p 5 · q 10–45 · 4 essais · B = 10 + 2 × P.

### Qualité initiale q₀ (PL / Quality / Best)

| Tranche | Valeur | PL s/min | Gain PL | Quality s/min | Gain Quality | Best s/min | Gain Best |
|---|---|---|---|---|---|---|---|
| Toutes | 15 / 18 / 23 ★ | 26,94 (23,15) | 26,54 % | 29,99 (19,04) | 48,17 % | 26,30 (15,79) | 60,89 % |
| Toutes | 10 / 13 / 18 | 30,32 (23,15) | 26,54 % | 33,46 (19,04) | 48,17 % | 29,22 (15,79) | 60,89 % |
| Toutes | 20 / 23 / 28 | 25,20 (23,15) | 26,54 % | 27,69 (19,04) | 48,17 % | 25,45 (15,79) | 60,89 % |

### Pas p

| Tranche | Valeur | PL s/min | Gain PL | Quality s/min | Gain Quality | Best s/min | Gain Best |
|---|---|---|---|---|---|---|---|
| Toutes | 5 ★ | 26,94 (23,15) | 26,54 % | 29,99 (19,04) | 48,17 % | 26,30 (15,79) | 60,89 % |
| Toutes | 3 | 30,57 (24,36) | 30,48 % | 30,99 (18,45) | 50,88 % | 27,54 (15,36) | 64,29 % |
| Toutes | 8 | 24,85 (27,07) | 15,97 % | 28,54 (20,41) | 42,26 % | 26,60 (18,67) | 50,78 % |

### Borne minimale de q

| Tranche | Valeur | PL s/min | Gain PL | Quality s/min | Gain Quality | Best s/min | Gain Best |
|---|---|---|---|---|---|---|---|
| Toutes | 10 ★ | 26,94 (23,15) | 26,54 % | 29,99 (19,04) | 48,17 % | 26,30 (15,79) | 60,89 % |
| Toutes | 6 | 27,15 (23,15) | 26,54 % | 30,03 (19,04) | 48,17 % | 26,30 (15,79) | 60,89 % |
| Toutes | 14 | 26,36 (21,14) | 27,25 % | 29,73 (18,89) | 49,04 % | 26,26 (15,78) | 61,51 % |

### Borne maximale de q

| Tranche | Valeur | PL s/min | Gain PL | Quality s/min | Gain Quality | Best s/min | Gain Best |
|---|---|---|---|---|---|---|---|
| Toutes | 45 ★ | 26,94 (23,15) | 26,54 % | 29,99 (19,04) | 48,17 % | 26,30 (15,79) | 60,89 % |
| Toutes | 39 | 26,94 (23,15) | 26,54 % | 29,99 (19,04) | 48,17 % | 26,30 (15,79) | 60,89 % |
| Toutes | 49 | 26,94 (23,15) | 26,54 % | 29,99 (19,04) | 48,17 % | 26,30 (15,79) | 60,89 % |

### Nombre maximal d’essais

| Tranche | Valeur | PL s/min | Gain PL | Quality s/min | Gain Quality | Best s/min | Gain Best |
|---|---|---|---|---|---|---|---|
| Toutes | 4 ★ | 26,94 (23,15) | 26,54 % | 29,99 (19,04) | 48,17 % | 26,30 (15,79) | 60,89 % |
| Toutes | 2 | 25,28 (23,21) | 25,04 % | 28,02 (19,07) | 47,25 % | 25,32 (16,00) | 60,49 % |
| Toutes | 3 | 26,88 (23,15) | 26,54 % | 29,93 (19,04) | 48,17 % | 26,22 (15,79) | 60,89 % |
| Toutes | 5 | 26,94 (23,15) | 26,54 % | 29,99 (19,04) | 48,17 % | 26,30 (15,79) | 60,89 % |
| Toutes | 6 | 26,94 (23,15) | 26,54 % | 29,99 (19,04) | 48,17 % | 26,30 (15,79) | 60,89 % |

### Budget fixe C (s)

| Tranche | Valeur | PL s/min | Gain PL | Quality s/min | Gain Quality | Best s/min | Gain Best |
|---|---|---|---|---|---|---|---|
| Toutes | 10 ★ | 26,94 (23,15) | 26,54 % | 29,99 (19,04) | 48,17 % | 26,30 (15,79) | 60,89 % |
| Toutes | 5 | 26,94 (23,15) | 26,54 % | 29,99 (19,04) | 48,17 % | 26,30 (15,79) | 60,89 % |
| Toutes | 15 | 26,94 (23,15) | 26,54 % | 29,99 (19,04) | 48,17 % | 26,30 (15,79) | 60,89 % |
| Toutes | 20 | 26,94 (23,15) | 26,54 % | 29,99 (19,04) | 48,17 % | 26,30 (15,79) | 60,89 % |

### Pente S (s par 62 208 000 pixels)

| Tranche | Valeur | PL s/min | Gain PL | Quality s/min | Gain Quality | Best s/min | Gain Best |
|---|---|---|---|---|---|---|---|
| Toutes | 2 ★ | 26,94 (23,15) | 26,54 % | 29,99 (19,04) | 48,17 % | 26,30 (15,79) | 60,89 % |
| Toutes | 1 | 26,89 (23,15) | 26,54 % | 29,99 (19,04) | 48,17 % | 26,30 (15,79) | 60,89 % |
| Toutes | 1,50 | 26,94 (23,15) | 26,54 % | 29,99 (19,04) | 48,17 % | 26,30 (15,79) | 60,89 % |
| Toutes | 3 | 26,94 (23,15) | 26,54 % | 29,99 (19,04) | 48,17 % | 26,30 (15,79) | 60,89 % |

### Nombre d’extraits N

| Tranche | Valeur | PL s/min | Gain PL | Quality s/min | Gain Quality | Best s/min | Gain Best |
|---|---|---|---|---|---|---|---|
| 20–60 s | 4 ★ | 33,14 (26,52) | 25,51 % | 36,18 (22,73) | 50,42 % | 31,83 (18,39) | 62,81 % |
| 20–60 s | 2 | 25,15 (23,88) | 29,64 % | 29,09 (21,41) | 48,77 % | 25,81 (18,48) | 61,49 % |
| 20–60 s | 6 | 39,10 (25,43) | 29,64 % | 42,46 (21,03) | 52,63 % | 37,15 (18,48) | 61,49 % |
| 20–60 s | 8 | 46,62 (27,41) | 26,24 % | 47,38 (23,42) | 50,63 % | 41,28 (18,42) | 62,30 % |
| 1–5 min | 6 ★ | 9,37 (8,08) | 34,57 % | 13,54 (8,33) | 45,78 % | 10,89 (6,67) | 69,88 % |
| 1–5 min | 4 | 8,10 (9,23) | 16,33 % | 11,95 (8,54) | 41,98 % | 11,39 (7,99) | 52,67 % |
| 1–5 min | 8 | 9,88 (8,08) | 34,57 % | 11,59 (7,80) | 45,78 % | 11,11 (7,58) | 47,69 % |
| 1–5 min | 10 | 11,11 (8,62) | 28,77 % | 12,76 (7,80) | 45,78 % | 11,74 (7,51) | 48,30 % |
| 5–15 min | 8 ★ | 2,81 (6,11) | 23,68 % | 4,53 (5,45) | 34,15 % | 4,47 (5,45) | 34,15 % |
| 5–15 min | 6 | 2,95 (7,05) | 16,28 % | 4,36 (5,45) | 34,15 % | 3,68 (4,61) | 44,52 % |
| 5–15 min | 10 | 2,86 (6,11) | 23,68 % | 4,62 (5,45) | 34,15 % | 4,55 (5,45) | 34,15 % |
| 5–15 min | 12 | 3,01 (6,11) | 23,68 % | 4,73 (5,45) | 34,15 % | 4,65 (5,45) | 34,15 % |

### Durée utile L (s)

| Tranche | Valeur | PL s/min | Gain PL | Quality s/min | Gain Quality | Best s/min | Gain Best |
|---|---|---|---|---|---|---|---|
| 20–60 s | 1 ★ | 33,14 (26,52) | 25,51 % | 36,18 (22,73) | 50,42 % | 31,83 (18,39) | 62,81 % |
| 20–60 s | 0,50 | 32,01 (28,07) | 27,33 % | 32,15 (22,73) | 50,42 % | 29,15 (19,16) | 61,61 % |
| 20–60 s | 1,50 | 37,57 (28,25) | 25,73 % | 38,72 (22,73) | 50,42 % | 34,02 (19,17) | 60,98 % |
| 1–5 min | 1 ★ | 9,37 (8,08) | 34,57 % | 13,54 (8,33) | 45,78 % | 10,89 (6,67) | 69,88 % |
| 1–5 min | 0,50 | 7,86 (8,08) | 34,57 % | 12,21 (8,33) | 45,78 % | 9,84 (6,67) | 69,88 % |
| 1–5 min | 1,50 | 9,98 (8,08) | 34,57 % | 14,07 (8,33) | 45,78 % | 13,15 (7,83) | 55,87 % |
| 5–15 min | 1,50 ★ | 2,81 (6,11) | 23,68 % | 4,53 (5,45) | 34,15 % | 4,47 (5,45) | 34,15 % |
| 5–15 min | 1 | 2,65 (6,11) | 23,68 % | 4,38 (5,45) | 34,15 % | 4,34 (5,45) | 34,15 % |
| 5–15 min | 2 | 2,83 (6,11) | 23,68 % | 4,56 (5,45) | 34,15 % | 4,50 (5,45) | 34,15 % |

### Preset

| Tranche | Valeur | PL s/min | Gain PL | Quality s/min | Gain Quality | Best s/min | Gain Best |
|---|---|---|---|---|---|---|---|
| Toutes | ultrafast ★ | 26,94 (23,15) | 26,54 % | 29,99 (19,04) | 48,17 % | 26,30 (15,79) | 60,89 % |
| Toutes | superfast | 36,15 (30,70) | 30,16 % | 41,32 (25,29) | 50,86 % | 35,18 (20,47) | 62,74 % |
| Toutes | veryfast | 57,05 (50,14) | 30,58 % | 55,06 (35,77) | 48,50 % | 50,58 (31,64) | 63,08 % |

### Pools x265

| Tranche | Valeur | PL s/min | Gain PL | Quality s/min | Gain Quality | Best s/min | Gain Best |
|---|---|---|---|---|---|---|---|
| Toutes | 6 ★ | 26,94 (23,15) | 26,54 % | 29,99 (19,04) | 48,17 % | 26,30 (15,79) | 60,89 % |
| Toutes | 4 | 33,60 (30,32) | 26,54 % | 35,77 (23,71) | 48,17 % | 31,66 (20,07) | 60,89 % |
| Toutes | 8 | 23,79 (20,05) | 26,54 % | 25,73 (15,97) | 48,17 % | 23,20 (13,67) | 60,89 % |

## libvpx-vp9

Profil témoin `realtime/6/8/1/1/16` · q₀ 23 / 30 / 37 · p 7 · q 8–55 · 4 essais · B = 10 + 2 × P.

### Qualité initiale q₀ (PL / Quality / Best)

| Tranche | Valeur | PL s/min | Gain PL | Quality s/min | Gain Quality | Best s/min | Gain Best |
|---|---|---|---|---|---|---|---|
| Toutes | 23 / 30 / 37 ★ | 31,96 (28,44) | 30,19 % | 32,00 (21,14) | 47,90 % | 29,50 (17,67) | 59,63 % |
| Toutes | 16 / 23 / 30 | 34,00 (28,50) | 29,21 % | 34,79 (21,15) | 47,45 % | 32,36 (17,64) | 59,47 % |
| Toutes | 30 / 37 / 44 | 31,14 (28,44) | 30,19 % | 30,33 (21,18) | 48,07 % | 26,94 (17,15) | 58,69 % |

### Pas p

| Tranche | Valeur | PL s/min | Gain PL | Quality s/min | Gain Quality | Best s/min | Gain Best |
|---|---|---|---|---|---|---|---|
| Toutes | 7 ★ | 31,96 (28,44) | 30,19 % | 32,00 (21,14) | 47,90 % | 29,50 (17,67) | 59,63 % |
| Toutes | 4 | 34,12 (24,41) | 29,66 % | 32,65 (19,67) | 49,46 % | 29,40 (16,27) | 61,10 % |
| Toutes | 11 | 30,15 (27,98) | 25,59 % | 30,07 (20,09) | 45,93 % | 28,30 (17,55) | 56,32 % |

### Borne minimale de q

| Tranche | Valeur | PL s/min | Gain PL | Quality s/min | Gain Quality | Best s/min | Gain Best |
|---|---|---|---|---|---|---|---|
| Toutes | 8 ★ | 31,96 (28,44) | 30,19 % | 32,00 (21,14) | 47,90 % | 29,50 (17,67) | 59,63 % |
| Toutes | 4 | 31,96 (28,44) | 30,19 % | 32,00 (21,14) | 47,90 % | 29,50 (17,67) | 59,63 % |
| Toutes | 12 | 31,49 (28,44) | 30,19 % | 33,22 (21,62) | 47,90 % | 29,50 (17,67) | 59,63 % |

### Borne maximale de q

| Tranche | Valeur | PL s/min | Gain PL | Quality s/min | Gain Quality | Best s/min | Gain Best |
|---|---|---|---|---|---|---|---|
| Toutes | 55 ★ | 31,96 (28,44) | 30,19 % | 32,00 (21,14) | 47,90 % | 29,50 (17,67) | 59,63 % |
| Toutes | 49 | 31,96 (28,44) | 30,19 % | 32,00 (21,14) | 47,80 % | 29,28 (17,50) | 59,85 % |
| Toutes | 59 | 31,96 (28,44) | 30,19 % | 32,00 (21,14) | 47,90 % | 29,46 (17,64) | 59,73 % |

### Nombre maximal d’essais

| Tranche | Valeur | PL s/min | Gain PL | Quality s/min | Gain Quality | Best s/min | Gain Best |
|---|---|---|---|---|---|---|---|
| Toutes | 4 ★ | 31,96 (28,44) | 30,19 % | 32,00 (21,14) | 47,90 % | 29,50 (17,67) | 59,63 % |
| Toutes | 2 | 29,48 (28,82) | 24,63 % | 29,23 (21,73) | 42,68 % | 25,90 (17,97) | 54,66 % |
| Toutes | 3 | 31,40 (28,50) | 29,21 % | 31,31 (21,15) | 47,45 % | 28,01 (17,12) | 58,52 % |
| Toutes | 5 | 32,02 (28,44) | 30,19 % | 32,14 (21,18) | 48,07 % | 29,53 (17,67) | 59,63 % |
| Toutes | 6 | 32,02 (28,44) | 30,19 % | 32,14 (21,18) | 48,07 % | 29,57 (17,67) | 59,63 % |

### Budget fixe C (s)

| Tranche | Valeur | PL s/min | Gain PL | Quality s/min | Gain Quality | Best s/min | Gain Best |
|---|---|---|---|---|---|---|---|
| Toutes | 10 ★ | 31,96 (28,44) | 30,19 % | 32,00 (21,14) | 47,90 % | 29,50 (17,67) | 59,63 % |
| Toutes | 5 | 31,96 (28,44) | 30,19 % | 32,00 (21,14) | 47,90 % | 29,50 (17,67) | 59,63 % |
| Toutes | 15 | 31,96 (28,44) | 30,19 % | 32,00 (21,14) | 47,90 % | 29,50 (17,67) | 59,63 % |
| Toutes | 20 | 31,96 (28,44) | 30,19 % | 32,00 (21,14) | 47,90 % | 29,50 (17,67) | 59,63 % |

### Pente S (s par 62 208 000 pixels)

| Tranche | Valeur | PL s/min | Gain PL | Quality s/min | Gain Quality | Best s/min | Gain Best |
|---|---|---|---|---|---|---|---|
| Toutes | 2 ★ | 31,96 (28,44) | 30,19 % | 32,00 (21,14) | 47,90 % | 29,50 (17,67) | 59,63 % |
| Toutes | 1 | 31,72 (28,44) | 30,19 % | 31,99 (21,14) | 47,90 % | 29,49 (17,67) | 59,63 % |
| Toutes | 1,50 | 31,95 (28,44) | 30,19 % | 31,99 (21,14) | 47,90 % | 29,49 (17,67) | 59,63 % |
| Toutes | 3 | 31,96 (28,44) | 30,19 % | 32,00 (21,14) | 47,90 % | 29,50 (17,67) | 59,63 % |

### Nombre d’extraits N

| Tranche | Valeur | PL s/min | Gain PL | Quality s/min | Gain Quality | Best s/min | Gain Best |
|---|---|---|---|---|---|---|---|
| 20–60 s | 4 ★ | 39,73 (33,16) | 30,29 % | 39,18 (26,30) | 47,93 % | 36,17 (21,18) | 60,79 % |
| 20–60 s | 2 | 31,01 (33,05) | 27,84 % | 33,00 (24,58) | 47,70 % | 29,41 (20,64) | 60,50 % |
| 20–60 s | 6 | 46,98 (31,74) | 27,86 % | 46,11 (24,04) | 50,28 % | 41,52 (20,28) | 62,51 % |
| 20–60 s | 8 | 51,61 (30,71) | 29,98 % | 52,48 (24,12) | 47,79 % | 47,18 (20,32) | 62,04 % |
| 1–5 min | 6 ★ | 8,98 (6,41) | 35,29 % | 11,41 (6,05) | 58,34 % | 10,10 (5,72) | 70,60 % |
| 1–5 min | 4 | 4,91 (4,72) | 19,97 % | 9,95 (6,28) | 52,92 % | 9,51 (5,99) | 63,10 % |
| 1–5 min | 8 | 9,48 (6,41) | 35,29 % | 12,16 (6,17) | 56,24 % | 10,76 (5,79) | 69,57 % |
| 1–5 min | 10 | 10,50 (6,41) | 35,29 % | 13,51 (6,33) | 47,70 % | 12,99 (6,05) | 58,34 % |
| 5–15 min | 8 ★ | 3,03 (6,34) | 22,55 % | 4,44 (4,94) | 33,75 % | 4,24 (4,74) | 36,14 % |
| 5–15 min | 6 | 2,94 (6,34) | 22,55 % | 4,73 (5,55) | 30,20 % | 3,80 (4,45) | 41,99 % |
| 5–15 min | 10 | 3,15 (6,34) | 22,55 % | 4,47 (4,94) | 33,75 % | 4,45 (4,94) | 33,75 % |
| 5–15 min | 12 | 3,24 (6,34) | 22,55 % | 4,65 (4,94) | 33,75 % | 4,45 (4,74) | 36,14 % |

### Durée utile L (s)

| Tranche | Valeur | PL s/min | Gain PL | Quality s/min | Gain Quality | Best s/min | Gain Best |
|---|---|---|---|---|---|---|---|
| 20–60 s | 1 ★ | 39,73 (33,16) | 30,29 % | 39,18 (26,30) | 47,93 % | 36,17 (21,18) | 60,79 % |
| 20–60 s | 0,50 | 35,07 (33,16) | 30,29 % | 34,92 (26,30) | 47,93 % | 32,25 (21,25) | 59,96 % |
| 20–60 s | 1,50 | 41,78 (31,10) | 30,79 % | 41,68 (26,30) | 47,93 % | 38,13 (21,15) | 60,77 % |
| 1–5 min | 1 ★ | 8,98 (6,41) | 35,29 % | 11,41 (6,05) | 58,34 % | 10,10 (5,72) | 70,60 % |
| 1–5 min | 0,50 | 7,19 (6,18) | 38,61 % | 10,13 (6,05) | 58,34 % | 9,17 (5,79) | 69,57 % |
| 1–5 min | 1,50 | 9,55 (6,41) | 35,29 % | 11,86 (6,05) | 58,34 % | 10,55 (5,79) | 69,57 % |
| 5–15 min | 1,50 ★ | 3,03 (6,34) | 22,55 % | 4,44 (4,94) | 33,75 % | 4,24 (4,74) | 36,14 % |
| 5–15 min | 1 | 2,89 (6,34) | 22,55 % | 4,28 (4,94) | 33,75 % | 3,63 (4,25) | 44,39 % |
| 5–15 min | 2 | 3,06 (6,34) | 22,55 % | 4,47 (4,94) | 33,75 % | 4,28 (4,74) | 36,14 % |

### Effort VP9 (cpu-used)

| Tranche | Valeur | PL s/min | Gain PL | Quality s/min | Gain Quality | Best s/min | Gain Best |
|---|---|---|---|---|---|---|---|
| Toutes | 6 ★ | 31,96 (28,44) | 30,19 % | 32,00 (21,14) | 47,90 % | 29,50 (17,67) | 59,63 % |
| Toutes | 5 | 41,62 (36,75) | 32,02 % | 38,19 (26,14) | 48,77 % | 35,16 (22,14) | 60,63 % |
| Toutes | 7 | 29,53 (25,83) | 29,03 % | 28,05 (18,03) | 47,87 % | 27,53 (16,36) | 58,37 % |
| Toutes | 8 | 23,73 (16,89) | 29,81 % | 24,75 (13,87) | 45,53 % | 22,59 (12,57) | 58,22 % |

### Deadline VP9

| Tranche | Valeur | PL s/min | Gain PL | Quality s/min | Gain Quality | Best s/min | Gain Best |
|---|---|---|---|---|---|---|---|
| Toutes | realtime ★ | 31,96 (28,44) | 30,19 % | 32,00 (21,14) | 47,90 % | 29,50 (17,67) | 59,63 % |
| Toutes | good | 227,94 (339,89) † | 17,77 % | 212,00 (234,47) † | 37,21 % | 176,44 (212,94) † | 47,78 % |

### VP9 row-mt

| Tranche | Valeur | PL s/min | Gain PL | Quality s/min | Gain Quality | Best s/min | Gain Best |
|---|---|---|---|---|---|---|---|
| Toutes | 1 ★ | 31,96 (28,44) | 30,19 % | 32,00 (21,14) | 47,90 % | 29,50 (17,67) | 59,63 % |
| Toutes | 0 | 52,63 (50,79) | 30,10 % | 48,51 (34,47) | 47,71 % | 46,47 (30,71) | 58,28 % |

### VP9 tile-columns

| Tranche | Valeur | PL s/min | Gain PL | Quality s/min | Gain Quality | Best s/min | Gain Best |
|---|---|---|---|---|---|---|---|
| Toutes | 1 ★ | 31,96 (28,44) | 30,19 % | 32,00 (21,14) | 47,90 % | 29,50 (17,67) | 59,63 % |
| Toutes | 0 | 34,43 (30,96) | 30,23 % | 33,04 (21,78) | 47,99 % | 31,99 (19,73) | 59,73 % |
| Toutes | 2 | 28,19 (24,10) | 29,14 % | 27,46 (17,18) | 47,81 % | 26,60 (15,59) | 59,52 % |

### VP9 lag-in-frames

| Tranche | Valeur | PL s/min | Gain PL | Quality s/min | Gain Quality | Best s/min | Gain Best |
|---|---|---|---|---|---|---|---|
| Toutes | 16 ★ | 31,96 (28,44) | 30,19 % | 32,00 (21,14) | 47,90 % | 29,50 (17,67) | 59,63 % |
| Toutes | 0 | 30,85 (27,40) | 30,18 % | 29,78 (19,30) | 47,88 % | 28,86 (17,48) | 59,45 % |
| Toutes | 8 | 30,93 (27,46) | 30,19 % | 29,84 (19,30) | 47,88 % | 28,93 (17,52) | 59,45 % |
| Toutes | 25 | 31,03 (27,43) | 30,19 % | 29,93 (19,31) | 47,90 % | 29,07 (17,55) | 58,96 % |

† Le temps moyen dépasse le budget dans au moins une tranche. ⚠ Une erreur a été comptée comme copie. Une fraction indique la progression et non une performance.
