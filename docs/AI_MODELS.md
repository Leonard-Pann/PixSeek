# Modèle IA local

## Choix vérifié

[LAION CLIP ViT-B-32 XLM-RoBERTa Base LAION-5B](https://huggingface.co/laion/CLIP-ViT-B-32-xlm-roberta-base-laion5B-s13B-b90k), poids MIT d'après la carte du modèle. Il est entraîné sur LAION-5B avec un encodeur texte XLM-RoBERTa et possède une capacité multilingue documentée. Ce choix permet des requêtes françaises sans traduction cloud. Ce n'est pas le CLIP anglais OpenAI par défaut.

[Export ONNX Immich](https://huggingface.co/immich-app/XLM-Roberta-Base-ViT-B-32__laion5b_s13b_b90k), révision fixe `111f6ddca817bb6cd8343c3e3dc5ce39d9ba54b0`.

| Fichier | Taille | SHA-256 |
|---|---:|---|
| `textual/model.onnx` | 1 113 269 728 octets | ca4a815f14666700479ced66ee21cf7ab8878715ba71d144f18bc9571ef152cd |
| `visual/model.onnx` | 351 613 724 octets | 07a431b489757821d9e7460d5e98ecc03aa682f47ffb364b99879e1d6613a54b |
| `textual/tokenizer.json` | 17 082 734 octets | 3a56def25aa40facc030ea8b0b87f3688e4b3c39eb8b45d5702b3a1300fe2a20 |

Les configurations, URLs, tailles et tous les hashes sont dans `tools/models/manifest.json`. Aucune exportation Python n'est nécessaire : les deux graphes distribués ont été chargés et exécutés en C# sous Windows.

## Entrées validées

- Image : `image`, float32 `[1,3,224,224]`.
- Texte : `text`, int32 `[1,77]`.
- Sorties : un vecteur de 512 float32 par encodeur, normalisé L2 après inférence.
- Tokenizer : JSON Hugging Face XLM-RoBERTa Unigram, avec son normaliseur, prétraitement et post-traitement exacts. Aucun découpage artisanal par mots.
- Padding ID 1, BOS 0, EOS 2, maximum 77 tokens ; les tokens sont tronqués en gardant EOS. Le type entier est choisi d'après les métadonnées ONNX.

## Prétraitement image sur desktop

ImageMagick décode la première frame, corrige l'orientation, convertit en sRGB, compose l'alpha sur blanc pour l'IA seulement, redimensionne le côté court à 224 en bicubique Catrom puis crop central 224 × 224. Les octets RGB sont convertis en float32 NCHW :

```text
mean = [0.48145466, 0.4578275, 0.40821073]
std  = [0.26862954, 0.26130258, 0.27577711]
pixel = (byte / 255 - mean[channel]) / std[channel]
```

Les paramètres viennent de `visual/preprocess_cfg.json`. Catrom est l'approximation bicubique utilisée par ce pipeline ImageMagick ; elle peut présenter de petites différences d'arrondi par rapport au resize Pillow de référence. Les tests valident la recherche sur corpus réel, pas une identité bit à bit avec l'implémentation Python d'Immich.

## Installation et état sur desktop

Le bouton Paramètres télécharge en streaming avec progression, fichier `.partial`, contrôle SHA-256 et renommage après validation. Il permet de recommencer après erreur et d'annuler. Un fichier présent mais corrompu n'est pas chargé. La présence et la taille servent seulement à afficher « poids présents » ; le chargement vérifie les hashes. Deux sessions CPU sont réutilisées. Le parallélisme interne est borné à huit threads maximum. Prévoir plusieurs Go de RAM libre (les poids seuls représentent environ 1,48 Go).

`dotnet build` et `dotnet publish` préparent automatiquement XLM-R/ViT-B/32 et les modèles faciaux, puis les copient dans `models/xlmr` et `models/faces` à côté de l'exécutable. La tâche SDK `build/ModelAssets.targets` utilise les mêmes manifestes, tailles et SHA-256. Les poids sources sont dans `models/` à la racine du dépôt, ignorés par Git. La compilation des tests prépare aussi SigLIP2, nécessaire aux tests de changement de modèle ; il reste exclu de la publication desktop par défaut.

`scripts/install-model.ps1` peut aussi préparer `models/xlmr`, ou `models/siglip2` avec `-Model siglip2`. `-Destination` accepte un autre dossier explicite. À l'exécution, les paramètres téléchargent uniquement dans `<exécutable>/models/<id>` ; aucun poids n'est placé dans AppData. Le fonctionnement hors ligne ne tente aucun accès cloud d'inférence.

## Recherche sqlite-vec

Syntaxe effectivement testée avec **0.1.6** :

```sql
CREATE VIRTUAL TABLE MediaVector USING vec0(embedding float[512] distance_metric=cosine);
SELECT rowid, distance FROM MediaVector WHERE embedding MATCH $vector AND k=$k;
```

Les paramètres sont des BLOB float32. Le score UI est `1 - distance`. Il s'agit d'une similarité, pas d'une probabilité ni d'une certitude. Les résultats sont ordonnés par distance croissante puis dédupliqués par média. Les filtres type, dossier et personne sont appliqués avant le KNN ; les résultats sémantiques restent limités à 240 médias.

Le test réel retrouve en tête le chat, le café et l'astronaute pour trois requêtes françaises. Le test de pipeline indexe aussi une vidéo à deux scènes et retrouve un timestamp dans la partie astronaute. Ce petit corpus valide le câblage et quelques cas ; ce n'est pas une évaluation exhaustive de qualité sur une photothèque personnelle.

GPU : abstraction présente, seule l'exécution **CPU** est implémentée et testée. Aucun backend GPU fictif n'est proposé.

## SigLIP2 alternatif (0.2.0)

Couple concret : [Immich ViT-B-16-SigLIP2 WebLI ONNX](https://huggingface.co/immich-app/ViT-B-16-SigLIP2__webli), révision 5f3fc29104ebcf51e9d893af57604badd51a3ea6. Poids amont [timm/ViT-B-16-SigLIP2](https://huggingface.co/timm/ViT-B-16-SigLIP2), Apache-2.0, modèle multilingue SigLIP2. Le manifeste complet est tools/models/siglip2.json ; les sept actifs sont épinglés par taille, SHA-256 et URL de révision. Environ 1,54 Go.

Image : RGB float32 NCHW [1,3,224,224], resize squash bicubique (pas de crop), moyenne et écart type 0,5 par canal. Texte : tokenizer Hugging Face fourni, nettoyage canonique OpenCLIP (minuscules, espaces et ponctuation ASCII), contexte 64, padding 0, EOS 1. Le JSON du tokenizer assure la segmentation exacte. Sortie commune 768 dimensions, normalisée L2 ; cosine dans sqlite-vec.

L'inférence réelle et trois recherches françaises ont été exécutées. Le test bascule ensuite vers XLM-R (512D) et reconstruit l'index. Ce test est une validation fonctionnelle sur un petit corpus, pas un classement comparatif de qualité.

Installation : Settings → AI model, Download à côté de SigLIP2. Pour les tests : pwsh -File scripts/install-model.ps1 -Model siglip2. Sur desktop, les fichiers alternatifs sont stockés sous `<exécutable>/models/siglip2`. XLM-R/ViT-B32 reste le choix initial et est préinstallé dans la publication Windows ; SigLIP2 reste optionnel.

## Modèles faciaux 0.3.0

YuNet 2023mar + SFace 2021dec, fichiers OpenCV Zoo épinglés et vérifiés dans tools/models/faces.json. Ces modèles sont indépendants du couple multimodal actif. SFace produit 128 dimensions normalisées après alignement sur cinq points. Voir [PEOPLE](PEOPLE.md) pour les paramètres exacts, l'installation, le classement et les limites.

## Android

Android utilise un modèle XLM-R quantifié et un tokenizer SentencePiece préparés dans les assets, ainsi que YuNet/SFace. Les modèles sont copiés dans le stockage privé de l'application et vérifiés au démarrage ; les images sont décodées par les adaptateurs Android. Le choix et le téléchargement desktop de SigLIP2 ne décrivent pas le parcours mobile. Voir [ANDROID.md](ANDROID.md).
