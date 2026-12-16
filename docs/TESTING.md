# Tests et validation

Les résultats chiffrés ci-dessous décrivent des campagnes datées, sur l'arbre et la machine de l'époque. Ils ne constituent pas une validation du code actuel. Les rapports dans `artifacts/` et `TestResults/` sont générés et peuvent avoir été nettoyés. Pour la couverture actuelle, consulter les fichiers de `tests/PixSeek.Tests` et relancer les tests nécessaires.

La suite comprend aussi `AndroidCoreTests` et `MobileUiTests` pour les composants mobiles partagés. Ces tests et une compilation Android ne remplacent pas des essais sur téléphone ; les instructions de préparation figurent dans [ANDROID.md](ANDROID.md). Les tests de compression incluent l'export complet, ses copies et la conservation des données : voir [COMPRESSION.md](COMPRESSION.md).

## Exécuter les tests actuels

Depuis la racine du dépôt, après installation du SDK .NET 10 et préparation des dépendances natives Windows :

```powershell
pwsh -File scripts/bootstrap-windows.ps1
dotnet restore PixSeek.slnx
dotnet test tests/PixSeek.Tests/PixSeek.Tests.csproj -c Release --logger trx
```

La compilation des tests prépare les modèles requis ; des téléchargements peuvent être nécessaires. Les tests d'intégration utilisent notamment les modèles et les outils natifs réels. Utiliser `--filter` pour cibler une suite lorsque seule une partie est concernée.

## Campagnes historiques

Le 30 octobre 2026, `FastStartup_DisplaysCachedPhoto_BeforeStartingCodecProbes` vérifie que la miniature publique mise en cache est utilisable avant tout lancement de détection des codecs, puis qu'une annulation du panneau de compression est respectée après la fin de la détection. `CapabilityCacheTests` vérifie qu'un cache issu de vrais essais évite tout lancement d'outil lors de sa relecture. Les tests d'ouverture de compression attendent désormais `PendingCompressionOpen`. Le filtre démarrage/cache/options générales passe avec **9 tests réussis**. La mesure Headless isolée donne environ **104 ms** du début d'`InitializeAsync` à la miniature utilisable ; elle exclut le lancement du processus et ne garantit pas le temps de démarrage d'une installation Windows. Rapport : `artifacts/fast-startup-results/startup-fast-targeted.trx`, mesure : `artifacts/startup-first-viewport.json`.

Une instance utilisateur verrouillant les sorties habituelles, la compilation Release a été validée sans l'arrêter avec `dotnet build PixSeek.slnx -c Release --no-restore -m:1 -p:OutputPath=artifacts/fast-startup-bin/` (sans avertissement). Les tests sont exécutés directement sur `tests/PixSeek.Tests/artifacts/fast-startup-bin/PixSeek.Tests.dll`. L'exécutable correspondant se trouve dans `PixSeek.Desktop/artifacts/fast-startup-bin/PixSeek.exe`. Les plateformes Linux, macOS et Android ne sont pas revalidées dans cette campagne.

La passe complète finale donne **118 réussites et 7 échecs sur 125 tests**, rapport `artifacts/fast-startup-results/startup-fast-full-final.trx`. Les sept échecs sont les mêmes cas de compression déjà constatés le 25 octobre (ExifTool, ICC/métadonnées, attente AV1). Les tests de démarrage/cache passent aussi dans cette suite ; la dernière mesure Headless est d'environ 100 ms. Le test des codecs par défaut réinitialise ses paramètres isolés pour ne pas dépendre des choix manuels persistés par un autre test ; le test de capture attend le décodage effectif si ses captures ont consommé la borne du loader.

`InitialLoadingUiTests.cs` couvre le panneau de démarrage desktop avec des données isolées dans `artifacts/startup-ui` : affichage pendant une vraie tâche en attente après SQL, dispatcher disponible, captures clair/sombre, décodage d'une miniature publique, virtualisation, bibliothèque vide, erreur SQLite, miniatures absentes/corrompues, attente bornée et annulation à la fermeture. Un dossier de test déconnecté conserve ses fiches. Les rafraîchissements de fond et rechargements ne doivent pas réafficher le panneau. Les captures sont `artifacts/pixseek-startup-Light.png` et `artifacts/pixseek-startup-Dark.png`. Ces tests Headless ne constituent pas une validation native sur Linux, macOS ou Android.

Validation du 25 octobre 2026 : restauration et build Release de la solution réussis, sans avertissement. Les six tests ciblés du panneau passent. La suite complète donne **116 réussites et 7 échecs sur 123 tests** ; les échecs concernent la compression (ExifTool et encodage des noms, conservation ICC/métadonnées, attente AV1 face à H.264). Les sources de compression n'ont pas été modifiées pour cette tâche ; deux échecs de jobs sont également reproduits sans exécuter l'UI de démarrage. Le panneau français natif Windows a été observé pendant un verrou SQLite réel dans un profil isolé, puis la galerie vide après libération du verrou ; une fermeture normale a également été vérifiée. Aucun test sur appareil Android ni lancement Linux/macOS pour cette révision.

Prérequis d'intégration Windows : SDK .NET 10 et `scripts/bootstrap-windows.ps1`. La compilation des tests prépare automatiquement XLM-R/ViT-B/32, YuNet/SFace et SigLIP2 dans les sorties locales `models/`, avec validation SHA-256. La suite utilise xUnit **3.2.2** et Avalonia Headless **12.1.1**, alignés sur Avalonia 12.

```powershell
dotnet restore
dotnet build
dotnet test --logger trx
```

Les tests CPU ONNX et codecs sont de vrais tests d'intégration, non substitués par des réponses programmées. Les modèles/binaries absents entraînent un échec explicite. Le petit corpus public est versionné dans `tests/fixtures` ; les fichiers générés et bases isolées restent dans `artifacts/tests`.

## Couverture

- Schéma et migrations idempotentes, insertion/mise à jour, KNN sqlite-vec, dimensions invalides, changement de modèle et retrait de bibliothèque.
- Normalisation RGB/NCHW, deux sessions ONNX, vecteurs finis/normalisés, répétabilité d'une image, vrai classement texte français sur chat/café/astronaute.
- Pipeline complet scan → métadonnées → cache → ONNX → sqlite-vec, vidéo de deux scènes réellement encodée puis échantillonnée, timestamp retrouvé, fichier corrompu, modification, réouverture, absence de recalcul et dossier déconnecté.
- PNG → JPEG XL lossless avec signatures des pixels ; JPEG → JXL réversible avec JPEG reconstruit au SHA-256 identique ; H.264+AAC → AV1 avec audio et décodage intégral ; erreurs, noms accentués, conservation des originaux et annulation de processus.
- AVIF avec alpha, JPEG XL perceptuel, profil ICC réellement présent et comparé au SHA-256, rejet déterministe d'un AVIF plus gros que son PNG d'origine, reprise d'un job interrompu sans écrasement et collision JPEG/PNG de même nom.
- Rendu réel Skia de la photothèque, de la recherche, des paramètres et du panneau superposé de compression, thème sombre et contrôle du nombre de lignes effectivement réalisées par le panneau virtualisé. Les lignes synthétiques de ce test servent seulement au test d'affichage ; elles ne sont pas des résultats sémantiques.
- Filtres type/dossier automatiques, absence de sélection des lignes, conservation des instances de cartes/lignes/miniatures et de la sélection pendant les rafraîchissements d'indexation, sans remise à zéro des collections.
- Clic droit sur une sélection, panneau dans le même TopLevel, modes et curseurs effectivement liés aux paramètres, conversion JPEG XL depuis le ViewModel avec destination personnalisée et sources conservées.
- Le comportement historique des destinations a évolué : la destination actuelle doit être indépendante de la source ; voir [COMPRESSION.md](COMPRESSION.md). La progression d'indexation est testée avec un total fixe et des étapes par frame vidéo.

Les tests Headless écrivent `artifacts/pixseek-page-*.png`, `pixseek-gallery-dark.png` et `pixseek-compression-*.png`. Ils ne prouvent pas à eux seuls le bon fonctionnement du sélecteur natif de dossiers ou d'un lecteur vidéo avec sortie audio.

Le test exécute ensuite le vrai scan et la requête « un chat » via les ViewModels. `artifacts/pixseek-real-french-search.png` montre le chat réellement classé avant le café et l'astronaute. Les rapports TRX restent dans `tests/PixSeek.Tests/TestResults`.

## Test manuel Windows

1. Démarrer `dotnet run --project PixSeek.Desktop`.
2. Télécharger le modèle depuis Paramètres si nécessaire ; vérifier les diagnostics.
3. Ajouter `tests/fixtures`, attendre le scan ; rechercher « un chat » puis « une tasse de café ».
4. Ouvrir une image, zoomer, naviguer au clavier, ouvrir son emplacement.
5. Ajouter une vraie vidéo ; rechercher une scène puis ouvrir le résultat dans la visionneuse vidéo intégrée au timestamp.
6. Depuis Compresser, choisir un dossier de copies de test et une sortie distincte ; lancer Équilibré. Répéter depuis un clic droit sur une sélection et vérifier que l'entrée n'est pas demandée. Tester JPEG XL sans perte via Paramètres avancés.
7. Vérifier les résultats dans le panneau, la présence des sources et l'absence d'écrasement ; aucun nouveau JSON n'est écrit dans la sortie.
8. Interrompre le traitement puis relancer avec les mêmes options ; vérifier les éléments réutilisés.
9. Fermer/rouvrir et rescanner un dossier inchangé ; les miniatures et embeddings doivent être réutilisés.

## Publication

`publish-windows.ps1` produit `artifacts/publish/win-x64`. Le lancement natif et `PixSeek.exe --diagnostics <rapport.json>` ont été exécutés sur la machine de développement. Une VM Windows vierge, les interactions manuelles exhaustives et les systèmes macOS/Linux ne sont pas validés ici. Le rapport de développement distingue ces limites.

## Validation de la révision 0.2.0

Installer les deux couples avant la suite complète :
pwsh -File scripts/install-model.ps1
pwsh -File scripts/install-model.ps1 -Model siglip2

Les tests supplémentaires couvrent les règles du classement hybride, le vrai SigLIP2 français, le changement de dimensions 768/512, la sélection exclusive et persistée du modèle, les cinq traductions en direct, l'auto-enregistrement, la création/suppression suivie par FileSystemWatcher et le vidage des caches.

Le test de visionneuse ouvre deux vraies images dans le même TopLevel, simule une molette et une flèche clavier, vérifie le point d'ancrage et la réutilisation du bitmap, puis lit une vraie vidéo H.264+AAC avec LibVLC, contrôle des frames rendues, pause, seek, volume et mute. Les captures pixseek-viewer-photo.png, pixseek-viewer-video.png et pixseek-settings-en.png sont produites. preview-performance.json mesure l'ouverture froide et le cache du petit média du test ; ne pas extrapoler à tous les médias.

La couverture des dates de filtrage a été retirée de l'UI conformément à la demande ; les filtres type/dossier et le retour à Tous les dossiers sont testés. Le sélecteur natif de fichiers, les périphériques audio et les codecs rares nécessitent toujours une campagne sur un corpus plus varié.

## Validation 0.2.1

La suite comporte 34 tests. Les nouveaux tests couvrent 3 200 fiches/vecteurs, les filtres avant pagination/KNN, le défilement infini, les colonnes de la grille, le fond noir immédiat, rotation/SAR vidéo, fin/replay/seek après fin, choix de codec centralisé et miniatures indépendantes de l'initialisation ONNX réelle. Le changement de modèle est également exercé pendant une indexation réelle en pause. Rapport : tests/PixSeek.Tests/TestResults/pixseek-0.2.1.trx. Détails : [BUGFIXES_0.2.1](BUGFIXES_0.2.1.md).

## Validation 0.3.0

Installer aussi scripts/install-face-models.ps1 (YuNet/SFace, environ 39 Mo). La suite contient 38 tests et inclut deux vrais portraits, une image de groupe générée, la persistance/recherche/suppression des personnes, la survie du presse-papier après fermeture/cache, les flèches fixes, le démarrage vidéo, le champ de recherche et les choix de codec/dossier effectivement affichés. Rapport : tests/PixSeek.Tests/TestResults/pixseek-0.3.0.trx. Voir RELEASE_0.3.0.md et PEOPLE.md. Les tests de recherche/défilement n'accèdent pas aux médias privés.

## Validation 0.3.1

La suite ajoute la sélection globale sur 3200 fiches, la pagination de 260 correspondances faciales, le survol individuel et le chargement d'icône, les réservations de bitmaps lors d'annulations/vidages concurrents, le préchargement bloqué n'empêchant pas une autre ouverture, le plafond effectif de 4096 pixels pour les PNG et le partage du runtime vidéo. Le pipeline exécute YuNet/SFace sans profil pendant que l'initialisation sémantique réelle est volontairement bloquée, puis confirme que les signatures évitent un nouveau calcul.

Commande : dotnet test tests/PixSeek.Tests/PixSeek.Tests.csproj --logger "trx;LogFileName=pixseek-0.3.1.trx"

Le test OpeningBenchmark produit artifacts/opening-performance-0.3.1.json sur JPEG/PNG/WebP/JPEG XL de 12 MP et vidéo H.264 locale. Ce n'est pas une mesure de tout le corpus privé ; les durées varient selon le stockage et la charge. Voir RELEASE_0.3.1.md pour les résultats observés.

## Packaging Unix

Les publications linux-x64, osx-arm64 et osx-x64 sont compilées depuis Windows et inspectées (ELF/Mach-O, architecture, dépendances requises, modèles SHA-256, absence de PDB/EXE Windows). Les tests du packager vérifient permissions Unix, déduplication et sécurité des chemins ; les tar finaux sont relus. La suite Windows Release reste verte : 44 tests, rapport unix-packaging-regression.trx. Aucun lancement Linux/Mac n'est revendiqué. Voir UNIX_RELEASES_0.3.1.md.

## Démarrage, cache et sélection (23 octobre 2026)

`StartupPerformanceTests.cs` ajoute trois régressions :

- Le lecteur LibVLC est préparé en arrière-plan au démarrage, avec décodage réel d'un clip H.264/AAC muet. Les ouvertures simultanées partagent cette préparation et la même instance native. Le test mesure ensuite le délai jusqu'à la première frame d'une vidéo générée, dans `artifacts/video-startup-performance.json`. Ce délai ne garantit pas les performances de tous les codecs et supports de stockage. Une ouverture avant la fin de la préparation attend cette tâche sans bloquer le thread UI.
- Une base est fermée/réouverte avec une miniature photo et une miniature vidéo déjà générées. Le scan doit retrouver les mêmes fichiers, sans modifier leur date, sans outils natifs disponibles et sans initialiser ONNX. Une référence manquante en base est réparée à partir du cache disque. Les fichiers source modifiés ou les miniatures absentes continuent d'être recalculés.
- Ctrl+A sélectionne les 1 001 photos d'une bibliothèque filtrée, y compris les résultats non chargés dans la grille ; un deuxième appui désélectionne tout. Dans le champ de recherche, il sélectionne le texte. Cmd+A est également reconnu sur macOS. Les dialogues et la visionneuse conservent leurs raccourcis.

Les miniatures persistent sous `%LOCALAPPDATA%/PixSeek/cache` sous Windows, `$XDG_DATA_HOME/PixSeek/cache` (sinon `~/.local/share/PixSeek/cache`) sous Linux et `~/Library/Application Support/PixSeek/cache` sous macOS. Leur clé combine chemin, taille, date de modification et version du traitement. Le scan n'initialise plus le modèle sémantique lorsqu'aucun média ne nécessite une analyse. Le bouton de vidage des caches reste une action explicite qui entraîne leur régénération.

L'asset `PixSeek/Assets/PlaybackWarmup.mp4` (2 340 octets) contient uniquement une mire noire et du silence, générés localement ; aucun média personnel ni contenu tiers n'y figure. Il est embarqué dans l'assembly desktop puis extrait dans `cache/player`. Sa génération est reproductible avec FFmpeg :

```powershell
./runtimes/win-x64/native/ffmpeg.exe -nostdin -v error -y -f lavfi -i color=c=black:s=16x16:r=10:d=0.4 -f lavfi -i anullsrc=r=44100:cl=mono -t 0.4 -c:v libx264 -profile:v baseline -pix_fmt yuv420p -c:a aac -b:a 16k -movflags +faststart PixSeek/Assets/PlaybackWarmup.mp4
```

Android utilise son propre lecteur natif et ses propres services de miniatures ; le runtime LibVLC et cet asset desktop ne sont pas référencés par le projet Android.

Validation effectuée sous Windows : **56 tests Release réussis**, rapport `tests/PixSeek.Tests/TestResults/startup-cache-selection.trx`. Le clip H.264 du test affiche sa première frame en environ **106 ms après préparation** ; lors d'un premier processus de test à froid, la préparation native a pris environ **11,3 secondes** en arrière-plan. Il s'agit de mesures sur les médias générés du test, pas d'une garantie pour chaque fichier de la bibliothèque.

Compilations Release réussies sans avertissement pour `win-x64`, `linux-x64`, `osx-arm64`, `osx-x64` et `android-x64`. Android nécessite la préparation des références partagées avec le RID, comme dans `scripts/publish-android.ps1`, puis la compilation Android avec `--no-restore`. Aucune exécution sur un appareil Android, Linux ou macOS n'a été réalisée pour cette révision.

## Export complet des médias (30 octobre 2026)

Validation Windows : **94 tests réussis**, zéro échec, rapport `tests/PixSeek.Tests/TestResults/complete-export-validation.trx`. La compilation des projets et du XAML Avalonia réussit sans erreur ni avertissement. Les outils natifs déjà installés ont été utilisés ; la préparation des modèles IA a été désactivée pendant cette compilation de validation.

```powershell
dotnet test tests/PixSeek.Tests/PixSeek.Tests.csproj --no-build --no-restore --filter 'FullyQualifiedName~CompleteExportTests|FullyQualifiedName~MultiTrackExportTests|FullyQualifiedName~CompressionTests|FullyQualifiedName~JobTests|FullyQualifiedName~AdaptiveMediaIntegrity|FullyQualifiedName~CompressionSettings|FullyQualifiedName~AdaptiveCompressionPolicyTests|FullyQualifiedName~UiTests.Compression' --logger 'trx;LogFileName=complete-export-validation.trx'
```

`CompleteExportTests` vérifie la copie sans outils natifs, les erreurs d'encodage et de copie, l'absence d'écrasement, les sous-dossiers et noms identiques, les fichiers RAW et formats non réencodables, les annexes XMP/JSON/sous-titres, les anciens exports dans la source, l'annulation, la reprise et la détection de corruption malgré une taille/date inchangées. Un média ajouté pendant le traitement doit rendre l'export incomplet.

`MultiTrackExportTests` produit de vrais clips avec deux pistes audio, deux pistes de sous-titres, leurs langues/titres/dispositions, des chapitres et une pièce jointe. Les réencodages H.264, HEVC, AV1 et VP9 doivent réellement réussir, puis passer les contrôles de pistes et de métadonnées. Les pertes de métadonnées PNG ou XMP dans MP4 doivent au contraire provoquer une copie SHA-256 identique de l'original. Les tests d'intégrité couvrent aussi alpha, ICC, orientation, données auxiliaires et pièces jointes altérées. Les tests d'interface vérifient l'export d'une sélection et la préservation obligatoire des métadonnées.

Les noms accentués passent par des fichiers d'arguments UTF-8 pour ExifTool, conformément à sa [documentation Windows Unicode](https://exiftool.org/faq.html#Q18). Une métadonnée inconnue ou ambiguë non vérifiable impose une copie de l'original. Les informations techniques régénérées par le nouveau codec ou conteneur (index de paquets, tailles, contrôle d'encodeur) sont distinguées des métadonnées descriptives à conserver.

Ces essais utilisent de petits médias synthétiques locaux. Ils ne constituent pas une validation exhaustive des appareils photo, conteneurs propriétaires ou fichiers longs, ni une exécution sur Linux/macOS.
