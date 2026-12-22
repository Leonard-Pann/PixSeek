# Compression automatique des photos

[PhotoCompressionEngine](../src/PixSeek.Core/PhotoCompression.cs) partage la politique `photo-regions-v2` entre ordinateur et Android. Il choisit le premier codec compatible dans l’ordre **JXL, AVIF, HEIF/x265**. Chaque essai repart de la source. Seuls les fichiers qui passent les contrôles techniques, visuels et de taille peuvent remplacer une copie de l’original dans l’export.

## Réglages

Pour chaque codec, le tableau donne la valeur initiale et le budget indicatif. JXL utilise une distance, AVIF et HEIF une qualité entière.

| Mode | JXL | AVIF | HEIF | Chroma AVIF | Essais max. |
|---|---:|---:|---:|---|---:|
| Perceptual Lossless | 1 · 18 s | 85 · 18 s | 65 · 9 s | 4:4:4 | 4 |
| Quality | 2 · 18 s | 70 · 13,5 s | 50 · 9 s | 4:2:0 | 4 |
| Best Compression | 3 · 20 s | 60 · 9 s | 45 · 18 s | 4:2:0 | 5 |

Le curseur enregistré sélectionne Perceptual Lossless à partir de 82,5, Quality à partir de 50 et Best Compression en dessous. AVIF utilise 4:0:0 pour une source en niveaux de gris.

## Échantillonnage et seuils

| Surface en millions de pixels | Zones | Découpe |
|---|---:|---|
| Jusqu’à 1 | 1 | Image entière |
| Plus de 1 à 3 | 2 | En deux sur le grand axe |
| Plus de 3 à 6 | 4 | 2 × 2 |
| Plus de 6 à 9 | 6 | 3 sur le grand axe et 2 sur le petit |
| Au-delà de 9 | `floor(1 + p^0.83)` | Partage récursif sur le grand axe, avec p en millions de pixels |

Pour plusieurs zones, le moteur encode au centre de chaque bloc jusqu’à 384 × 384 pixels et mesure les 320 × 320 pixels centraux au maximum. Il retient le plus faible score SSIMULACRA2. Pour une photo transparente, il compare aussi les rendus sur fonds noir et blanc et contrôle l’alpha séparément.

| Score minimal inclus | Perceptual Lossless | Quality | Best Compression |
|---|---:|---:|---:|
| Image entière jusqu’à 1 MP | 88 | 79 | 67 |
| Recherche et sélection sur les régions | 84 | 74 | 62 |
| Validation globale après la recherche régionale | 83 | 73 | 61 |

## Recherche

Le moteur retient les bornes admissible et insuffisante les plus proches du seuil. Un essai mesure un réglage sur toutes les zones.

- **JXL** multiplie la distance par 1,5 après un succès et la divise par 1,5 après un échec, entre 0,05 et 8. Avec deux bornes, il prend la moyenne géométrique. Une variation relative d’au plus 5 % termine la recherche.
- **AVIF et HEIF** retirent 8 points après un succès et en ajoutent 8 après un échec, entre 1 et 99 pour AVIF et 1 et 100 pour HEIF. Avec deux bornes, la moyenne est arrondie à l’entier supérieur. Un écart d’un point ou une limite du codec arrête la recherche.

Après le premier essai régional, le moteur ne lance plus d’essai à partir de 80 % du budget. Un essai engagé, la validation globale et la reconstruction JPEG peuvent dépasser cette durée. Pour une petite image, la convergence et le nombre d’essais limitent le travail.

## Sélection et intégrité

1. Jusqu’à 1 MP, réutiliser les fichiers entiers déjà mesurés. Au-delà, valider en pleine résolution le réglage admissible le plus compressant. Si seule la qualité globale échoue, essayer une fois le réglage admissible suivant.
2. Pour un JPEG traité en JXL, évaluer aussi la reconstruction réversible hors budget de recherche. Vérifier la restitution du JPEG à l’octet près et mesurer le rendu.
3. Garder le plus petit candidat valide qui économise **au moins 5 % et 4 096 octets**. Sinon, copier l’original. Perceptual Lossless peut produire un encodage avec pertes.

Sur [ordinateur](../src/PixSeek.Media/DesktopPhotoCompressionBackend.cs), le moteur réutilise la référence et les régions. Il contrôle géométrie, profondeur, orientation, couleur, alpha et métadonnées. [PhotoMetadataService](../src/PixSeek.Media/PhotoMetadataService.cs) distingue les en-têtes du conteneur des champs descriptifs et vérifie notamment le profil ICC, la résolution physique et les dates. Une animation, du HDR, une gain map ou des données impossibles à préserver peuvent imposer la copie.

Sur [Android](../src/PixSeek.Mobile/NativePhotoCompressionBackend.cs), `libpixseekphoto.so` fournit JXL et SSIMULACRA2. Le pont natif traite les JPEG, PNG, JXL et PNM compatibles, jusqu’à 32 MP en 64 bits et 16 MP en 32 bits. Le sélecteur système crée un nouveau document pour chaque photo sélectionnée. L’export vérifie son SHA-256 et conserve les fichiers déjà terminés en cas d’annulation.
