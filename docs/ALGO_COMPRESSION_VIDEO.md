# Compression automatique des vidéos

PixSeek choisit un encodeur, ajuste sa qualité sur des extraits de l’original, puis conserve la vidéo réencodée si le gain est suffisant.

## 1. Choix du codec

| Encodage matériel AV1 | Encodage matériel HEVC | Codec retenu |
|---|---|---|
| Oui | Oui | **AV1** matériel |
| Oui | Non | **AV1** matériel |
| Non | Oui | **HEVC** matériel |
| Non | Non | **HEVC** ou **VP9** sur CPU, selon le tableau suivant |

## 2. Choix de l’encodeur FFmpeg

| Matériel disponible | AV1 | HEVC | VP9 |
|---|---|---|---|
| NVIDIA · NVENC | `av1_nvenc` | `hevc_nvenc` | — |
| Intel · Quick Sync | `av1_qsv` | `hevc_qsv` | — |
| AMD · AMF | `av1_amf` | `hevc_amf` | — |
| Linux · VA-API | `av1_vaapi` | `hevc_vaapi` | — |
| Android · MediaCodec matériel | `av1_mediacodec` | `hevc_mediacodec` | — |
| CPU | — | `libx265` | `libvpx-vp9` |


## 3. Paramètres fixes et variable de recherche

Pendant une vidéo, seul **`q`** varie. Plus `q` augmente, plus on cherche à compresser. Les options fixes restent identiques entre essais et encodage final.

| Encodeur | Options fixes à calibrer | Option fixes | Option ajustée |
|---|---|---|---|
| `av1_nvenc`, `hevc_nvenc` | `-preset` | `-rc vbr -tune hq -multipass disabled -b:v 0` | `-cq q` |
| `av1_qsv`, `hevc_qsv` | `-preset` | | `-global_quality q` |
| `av1_amf`, `hevc_amf` | `-quality` | `-rc qvbr`| `-qvbr_quality_level q` |
| `av1_vaapi` |  |équivalent de -rc vbr? | `-global_quality q` (indice AV1) |
| `hevc_vaapi` |  |équivalent de -rc vbr?| `-qp q` |
| `av1_mediacodec`, `hevc_mediacodec` |  |équivalent de -rc vbr?| `-global_quality Q(q)` |
| MediaCodec sans CQ |  |`-bitrate_mode vbr`| `-b:v R(q)` |
| `libx265` | `-preset  -x265-params pools` | | `-crf q` |
| `libvpx-vp9` | ` -deadline realtime -row-mt  -tile-columns -lag-in-frames`| `-b:v 0`| `-crf q` |


## 4. Budget de temps

Pour une durée `D` en secondes, `P = largeur × hauteur × FPS × D / 62 208 000` exprime le volume de pixels en secondes de 1080p à 30 i/s. Le budget **`B = C + S × P`** couvre détection, essais, encodage final et contrôles, hors temps VMAF.

| Codec et exécution | C | S |
|---|---|---|
| AV1 matériel | à déterminer | à déterminer |
| HEVC matériel | à déterminer | à déterminer |
| HEVC CPU | à déterminer | à déterminer |
| VP9 CPU | à déterminer | à déterminer |


## 5. Échantillonnage

| Durée D | Extraits N | Durée utile L |
|---|---:|---:|
| D ≤ 3 s | 1 | Vidéo entière |
| 3 s < D ≤ 20 s | à déterminer | à déterminer |
| 20 s < D ≤ 1 min | à déterminer |     à déterminer |
| 1 min < D ≤ 5 min | à déterminer |  à déterminer |
| 5 min < D ≤ 15 min | à déterminer | à déterminer |
| 15 min < D ≤ 30 min | à déterminer |  à déterminer |
| >30 min                    | formule de prolongement  (ou D est en  secondes)  |    à déterminer |


## 6. Qualité initiale

| Codec · encodeur | Perceptual Lossless | Quality | Best Compression | Bornes de q | Pas p |
|---|---:|---:|---:|---:|---:|
| AV1 · NVENC | à détermine | à détermine | à détermine | à détermine | à détermine |
| HEVC · NVENC | à détermine | à détermine | à détermine | à détermine | à détermine |
| AV1 ou HEVC · QSV | à détermine | à détermine | à détermine | à détermine | à détermine |
| AV1 ou HEVC · AMF | à détermine | à détermine | à détermine | à détermine | à détermine |
| AV1 · VA-API | à détermine | à détermine | à détermine | à détermine | à détermine |
| HEVC · VA-API | à détermine | à détermine | à détermine | à détermine | à détermine |
| AV1 ou HEVC · MediaCodec CQ | à détermine | à détermine | à détermine | à détermine | à détermine |
| AV1 ou HEVC · MediaCodec VBR | q = à détermine, b = à détermine | à détermine | à détermine | à détermine | à détermine |
| HEVC · x265 ultrafast | à détermine | à détermine | à détermine | à détermine | à détermine |
| VP9 · libvpx realtime 6 | à détermine | à détermine | à détermine | à détermine | à détermine |

## 7. Mesure visuelle

VMAF compare l'image obtenue à l'image originale correspondante et attribue une note comprise entre 0 et 100.
| Résolution | Modèle VMAF |
|---|---|
| Jusqu'à 1080p | `vmaf_v1.0.16_3d0h` |
| De 1080p à 2160p | `vmaf_v1.0.16_1d5h_2160` |
| 50 à 60 FPS | Variante HFR du modèle correspondant |

Pour chaque essai, réunir toutes les images utiles des extraits, hors marges. Calculer leur moyenne VMAF `Mglobal` et leur dixième percentile `P10global`.

**`S = 0,75 × Mglobal + 0,25 × P10global`**

| Critère | Perceptual Lossless | Quality | Best Compression |
|---|---:|---:|---:|
| S | **>=91** | **>=86** | **>=82** |
| Essais maximum | à déterminer | à déterminer | à déterminer |


## 8. Optimisation de la qualité

Encoder les mêmes `N` extraits à chaque essai. Pour la cible `T`, calculer `m = S − T` sans arrondi. L’essai est admissible si `m ≥ 0`. Garder un pas `p` constant.

| Situation après l’essai | Décision |
|---|---|
| Qualité insuffisante, aucun succès | Améliorer la qualité avec `qsuivant = max(qmin, q − p)`. |
| Qualité suffisante, aucun échec | Chercher plus de compression avec `qsuivant = min(qmax, q + p)`. |
| Seuil encadré | Arrêter dès qu’un succès et un échec encadrent la cible. |

**Arrêter dès qu’une condition est remplie.**

| Condition | Règle |
|---|---|
| Cible suffisamment proche | `0 ≤ m ≤ 0,5` point. |
| Convergence | Limite atteinte dans la direction cherchée ou même réglage natif déjà testé. |
| Gain marginal | Deux succès successifs avec `q` croissant, et moins de 1 % d’octets économisés sur les extraits par le second. |
| Budget ou essais épuisés | Le prochain essai entamerait la réserve finale ou le maximum de la section 7 est atteint. |

## 9. Sélection et intégrité

1. Sans essai admissible, garder l’original. Sinon retenir le moins d’octets vidéo utiles, puis la meilleure marge à égalité.
2. Estimer la taille en octets par `D × (octets vidéo utiles / secondes utiles + 12 000 × nombre de pistes audio)`. Si elle atteint ou dépasse la taille source, garder l’original sans encodage complet.
3. Encoder en Matroska avec le réglage retenu et chaque piste audio en Opus 96 kbit/s. Préserver les autres pistes et métadonnées compatibles. Réutiliser le flux testé si `D ≤ 3 s`. Aucun VMAF intégral.
4. Rouvrir le fichier temporaire et vérifier lecture, durée, synchronisation, pistes et format. Publier si le gain réel `100 × (1 − taille finale / taille source)` atteint le minimum ci-dessous. Sinon, ou en cas d’erreur, garder l’original et nettoyer le temporaire, au redémarrage si nécessaire.

Paramètre | Perceptual Lossless | Quality | Best Compression |
|---|---:|---:|---:|
| Gain relatif minimal | **5 %** | **10 %** | **15 %** |

