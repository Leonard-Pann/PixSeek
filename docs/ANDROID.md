# PixSeek sur Android

Le dépôt contient une application Android distincte du desktop : `PixSeek.Android` et `src/PixSeek.Mobile`. Le projet cible Android 9 (API 28) et ultérieur ; son numéro d'affichage est 0.3.2, tandis que la version commune desktop est définie séparément dans `Directory.Build.props`. Les ABI prévues sont arm64-v8a, armeabi-v7a, x86_64 et x86.

## Fonctionnement

L'application accède aux albums et fichiers autorisés par Android, ou à une sélection de photos/vidéos ou de dossier via les sélecteurs système. Les URI `content://` restent sous le contrôle des autorisations de la plateforme : les originaux sont lus sans être déplacés ni modifiés. Le modèle XLM-R mobile quantifié et les modèles faciaux sont fournis dans les assets ; leur copie locale est vérifiée au démarrage. L'inférence locale utilise ONNX Runtime CPU et un tokenizer SentencePiece. Les données, modèles et logs sont dans le stockage privé de l'application ; les miniatures sont dans son cache.

La bibliothèque mobile dispose d'une galerie, de filtres et d'une recherche hybride sémantique/nom/personne. Les photos et les scènes vidéo sont indexées ; la reconnaissance faciale concerne les photos. La visionneuse utilise le lecteur vidéo Android et propose le partage par le système. Les thèmes, langues et paramètres d'échantillonnage sont persistés. L'indexation est liée au cycle de vie de l'application et s'arrête lorsqu'elle est suspendue ; elle reprend à la réouverture. Le lecteur et les miniatures Android ne dépendent pas de LibVLC desktop.

La sélection de photos propose désormais la compression avec les trois modes de [ALGO.md](ALGO.md), puis l’export dans un dossier choisi avec le sélecteur système. Le moteur partagé utilise JXL natif et SSIMULACRA2. Les entrées non prises en charge ou sans gain validé sont copiées intactes. Voir [PHOTO_COMPRESSION_IMPLEMENTATION.md](PHOTO_COMPRESSION_IMPLEMENTATION.md) pour les formats acceptés et les limites de mémoire. Les vidéos conservent leur traitement existant ; aucun export de compression vidéo n’est ajouté au mobile. Les tests Headless et les compilations ne suffisent pas à établir le comportement sur tous les téléphones.

## Préparer et publier depuis Windows

Installer le SDK .NET 10 avec le workload Android, PowerShell 7, Python pour la préparation des modèles, le SDK Android avec build-tools 36.0.0 et un JDK 21. Les téléchargements et dépendances de préparation sont pilotés par `scripts/prepare-android.ps1` et les fichiers de verrouillage sous `tools/`. La préparation construit sqlite-vec pour les quatre ABI et génère/vérifie les modèles mobiles ; elle nécessite les modèles sources et peut télécharger des outils.

```powershell
pwsh -File scripts/prepare-android.ps1
pwsh -File scripts/publish-android.ps1 -SkipPrepare
```

La publication crée ou réutilise un keystore sous `artifacts/android/signing`, signe et vérifie l'APK, puis écrit `artifacts/releases/PixSeek-0.3.2-android.apk` et son SHA-256. Conserver soigneusement le keystore et son mot de passe si l'APK doit pouvoir être mis à jour avec la même identité. `-EmulatorOnly` produit un APK de test x64 ; `-SkipPrepare` suppose que les assets et bibliothèques nécessaires ont déjà été préparés. Les paramètres du script permettent de préciser les chemins du SDK, du JDK et de la signature.

Les tests `AndroidCoreTests` et `MobileUiTests` couvrent des composants partagés ; ils ne remplacent pas une campagne sur appareil physique. Une compilation Android x64 a été rapportée lors d'une validation antérieure, sans essai sur appareil pour cette révision : voir [TESTING.md](TESTING.md). Aucune validation native supplémentaire n'est revendiquée par cette documentation.
