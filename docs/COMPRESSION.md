# Compression et export

## Garanties de l’export sur ordinateur

Un dossier conserve son arborescence et tous ses fichiers, y compris les formats inconnus. Une sélection inclut ses compagnons reconnus, par exemple XMP, AAE et sous-titres. La destination proposée pour `Photos` est `Photos - PixSeek Optimized`, à côté du dossier source. Le moteur refuse la source elle-même et ses descendants, y compris via un lien.

[MediaCompressionService](../src/PixSeek.Media/MediaCompressionService.cs) inventorie les fichiers et enregistre la tâche dans SQLite. [MediaEncoder](../src/PixSeek.Media/MediaEncoder.cs) écrit dans un fichier temporaire, vérifie le résultat et l’état de la source, puis publie sous un nom disponible. Les collisions ajoutent un suffixe numérique.

- **Converti** signifie que la conversion a passé les contrôles. Le bilan compare les tailles exportées aux tailles initiales. Les originaux restent sur disque.
- **Copié** conserve les octets et l’extension d’origine. La copie est contrôlée par SHA-256. Ce repli couvre notamment les entrées incompatibles, les outils absents, une qualité insuffisante et les métadonnées impossibles à préserver.
- **Incomplet** signale entre autres une copie impossible, un changement de source ou un nouveau fichier détecté en fin de parcours. Vérifier le détail avant toute suppression manuelle.

La pause agit aux points de contrôle. L’annulation interrompt les processus enfants et conserve les sorties déjà publiées. Pour reprendre, relancer la même sélection avec les mêmes options, les mêmes outils et la même destination. Une modification de l’empreinte des outils crée une nouvelle tâche. Les empreintes de la source et de la sortie sont revérifiées.

## Outils et modes

[EncoderCapabilityService](../src/PixSeek.Media/EncoderCapabilityService.cs) teste les encodeurs par encodage et décodage. Le cache disque dure six heures, sous réserve d’une empreinte compatible. Le premier accès peut donc prendre plus de temps.

Les [photos automatiques](ALGO.md) utilisent le même moteur de recherche sur ordinateur et Android. Sur ordinateur, les réglages avancés imposent le codec et la qualité native, y compris PNG en manuel. Le mode « Conserver l’original » désactive aussi la transformation audio. L’export complet impose la préservation des métadonnées.

## Vidéos automatiques

[AdaptiveCompressionPlanner](../src/PixSeek.Media/AdaptiveCompressionPlanner.cs) compare les encodeurs FFmpeg disponibles pour AV1, HEVC, H.264 et VP9. Les formats de pixels doivent respecter profondeur et chroma. Les sources entrelacées, avec alpha, HDR ou plusieurs flux vidéo principaux sont conservées.

1. Le budget indicatif vaut le maximum de 5 s et de 30 % de la durée. La recherche vise 10 % de ce budget avec un minimum de 2 s. Les temps déjà observés servent à classer les encodeurs. Le planificateur retient jusqu’à deux codecs et effectue au plus six essais, copie vidéo comprise.
2. Pour une vidéo de six secondes ou moins, la mesure porte sur tout le film. Au-delà, les essais utilisent des fenêtres de deux secondes vers 10, 50 et 90 % de la durée. Les chevauchements sont fusionnés.
3. Chaque fenêtre doit atteindre les deux seuils VMAF v1. Le contrôle final examine jusqu’à six fenêtres, ou douze en mode perceptuellement sans perte. Il ne garantit pas la qualité de chaque image.

| Mode | Curseur | Moyenne minimale | 5ᵉ percentile minimal |
|---|---:|---:|---:|
| Perceptual Lossless | 90 | 98 | 95 |
| Quality | 65 | 95 | 90 |
| Best Compression | 35 | 90 | 82 |

Les seuils sont interpolés entre les points de [la politique vidéo](../src/PixSeek.Media/AdaptiveCompressionPolicy.cs). Sans VMAF, le moteur peut encore copier le flux vidéo et optimiser l’audio.

Parmi les candidats validés dans le budget, le plus rapide à moins de 2 % de la plus petite taille estimée gagne. Si tous dépassent le budget, la vitesse prime. Best Compression peut essayer deux définitions inférieures, sans agrandissement. Une réduction doit économiser au moins 10 % de plus que le candidat natif.

La sortie MKV conserve les flux annexes. Les pistes compatibles peuvent passer en Opus VBR à 64, 92, 256 ou 320 kbit/s selon la disposition. Les configurations particulières, les extensions à préserver et les pistes Opus déjà adaptées sont copiées. Le contrôle couvre le décodage, les pistes, la synchronisation, les chapitres et les métadonnées. Une copie du flux vidéo fait aussi l’objet d’un contrôle d’intégrité.
