# Architecture et recherche

## Où intervenir

| Projet | Responsabilité |
|---|---|
| `PixSeek.Desktop` et `PixSeek` | Démarrage, diagnostics, injection de dépendances dans `AppServices`, vues Avalonia et modèles de vue. LibVLC assure la lecture vidéo. |
| `PixSeek.Android` et `src/PixSeek.Mobile` | Activité, autorisations, URI Android, lecteur système, galerie et export mobile. `IMobilePlatform` sépare l’interface des API Android. |
| `src/PixSeek.Core` | Contrats, types de médias, échantillonnage vidéo, tâches et moteur photo commun. |
| `src/PixSeek.Infrastructure` | Découverte, surveillance, réglages, SQLite, sqlite-vec et classement. |
| `src/PixSeek.Inference` | Manifestes des modèles, calcul vectoriel et détection des visages sur les deux plateformes. |
| `src/PixSeek.AI` | Indexation et inférence texte/image sur ordinateur. Le mobile utilise `MobileLibrary` et `MobileEmbeddingService`. |
| `src/PixSeek.Media` | Outils multimédias du bureau, miniatures, analyse, [compression et export](COMPRESSION.md). |

## Stockage et indexation

Sur ordinateur, `PlatformPaths` place `pixseek.db`, `settings.json`, `cache/` et `logs/` dans le dossier utilisateur. La variable `PIXSEEK_DATA_DIR` permet d’isoler une session.

| Système | Emplacement par défaut |
|---|---|
| Windows | `%LOCALAPPDATA%\PixSeek` |
| Linux | `$XDG_DATA_HOME/PixSeek` ou `~/.local/share/PixSeek` |
| macOS | `~/Library/Application Support/PixSeek` |
| Android | Stockage privé de l’application et cache Android pour les miniatures |

Le bureau lit les modèles dans `models/` à côté de l’exécutable. Android copie les ressources de l’APK vers son stockage privé et contrôle le SHA-256 lors de la copie. Les originaux restent dans les dossiers choisis ou accessibles par URI. L’accès mobile dépend des autorisations système.

`LibraryIndexer` compare l’état des fichiers à l’index. Un même média peut appartenir à plusieurs sources via `MediaSource`. La surveillance combine les événements du système de fichiers et une réconciliation périodique. Sur Android, l’indexation reprend à partir des états enregistrés après suspension.

Une photo produit un vecteur. Une vidéo en produit un par scène échantillonnée, avec l’horodatage et la miniature. [VideoSampling](../src/PixSeek.Core/VideoSampling.cs) répartit les prélèvements sur la durée, avec un intervalle configurable et un plafond. Le bureau propose par défaut 10 s et 120 images. Pour un seul prélèvement, le moteur vise le milieu de la vidéo.

## Recherche sémantique et noms de fichiers

Les deux encodeurs ONNX d’un même modèle projettent le texte et les pixels dans un espace commun. Les vecteurs sont normalisés. Les entrées image du bureau sont orientées, converties en sRGB et placées sur fond blanc pour traiter la transparence.

| Modèle | Entrée | Dimensions |
|---|---|---:|
| XLM-RoBERTa / ViT-B-32 | Image recadrée au centre en 224 × 224, normalisation CLIP, texte multilingue | 512 |
| SigLIP2 facultatif sur ordinateur | Redimensionnement direct en 224 × 224, canaux centrés et réduits par 0,5, texte normalisé | 768 |
| XLM-R mobile | Poids quantifiés int8 et tokenizer SentencePiece | 512 |

La version de l’index associe la révision du modèle au prétraitement. Quand la version ou la dimension change, `ConfigureVectorsAsync` invalide les vecteurs sémantiques et les scènes à réindexer. Les profils de visages ont leur propre version.

1. [LibraryDatabase](../src/PixSeek.Infrastructure/LibraryDatabase.cs) filtre les médias présents et indexés avant la recherche de voisins par distance cosinus. Pour une limite de N résultats, sqlite-vec lit jusqu’à `min(8 × N, 4096)` vecteurs. Le premier de chaque média conserve le meilleur horodatage et le score `1 − distance`.
2. [HybridRanking](../src/PixSeek.Infrastructure/HybridRanking.cs) ignore l’extension, les accents et la casse. Une égalité donne une confiance de 1, une séquence de mots entiers d’au moins trois caractères donne 0,95. La comparaison approximative exige au moins quatre caractères, des longueurs proches et une similarité de Levenshtein d’au moins 0,84.
3. Sans correspondance de nom, le rang reste la similarité sémantique. Sinon il vaut `1 + 0,8 × confiance + 0,1 × max(0, similarité)`. Les résultats de personnes précèdent cette liste. Le bureau dédoublonne par média et affiche au plus 240 résultats.

## Personnes

[FaceEmbeddingService](../src/PixSeek.Inference/FaceEmbeddingService.cs) traite les photos. YuNet reçoit une image de 640 × 640 avec marges. Le moteur retient les détections de score ≥ 0,85, élimine les recouvrements à partir de 0,30 et conserve au plus 100 visages. Cinq points de repère alignent chaque visage sur une image RGB de 112 × 112. SFace en tire un vecteur de 128 dimensions.

Les mots-clés du profil déclenchent la comparaison aux références. [PeopleRepository](../src/PixSeek.Infrastructure/PeopleRepository.cs) vérifie la version et l’état du fichier, puis retient les correspondances à partir d’une similarité de 0,45. Le tri privilégie le nombre de profils trouvés puis le meilleur score. Le filtre explicite limite aussi la recherche sémantique. Des confusions restent possibles, en particulier sur les visages petits, flous ou de profil.
