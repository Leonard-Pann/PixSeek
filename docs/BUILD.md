# Compiler, tester et publier

Exécuter les commandes depuis la racine du dépôt avec PowerShell 7 et un SDK compatible .NET 10. Les solutions sont séparées pour que le bureau et les tests puissent être compilés sans le workload Android.

Les versions NuGet sont centralisées dans [Directory.Packages.props](../Directory.Packages.props). Garder les fichiers `packages.lock.json` avec leurs projets. Les versions et SHA-256 des outils natifs se trouvent dans [tools/binaries](../tools/binaries).

## Publication rapide

Sur un poste déjà préparé, lancer une commande à la fois avec PowerShell 7. Les scripts fonctionnent aussi depuis leur propre dossier avec `./Build.ps1`.

| Plateforme | Commande depuis la racine | Résultat |
|---|---|---|
| Android | `./build/android/Build.ps1` | `build/androidbuild/PixSeek.apk` et `PixSeek-Signed.apk` |
| Linux x64 | `./build/linux/Build.ps1` | `build/linuxbuild/PixSeek-<version>-linux-x64.tar.gz` et son SHA-256 |
| Windows x64 | `./build/windows/Build.ps1` | `build/windowsbuild/PixSeek-win-x64.zip` |

Installer l’APK signé. Le script Android utilise directement `build/android/assets/` et les fichiers locaux `build/android/signing/pixseek-release.keystore` et `build/android/signing/password.txt`. Conserver une sauvegarde privée de ces fichiers, exclus de Git. Les archives de bureau sont autonomes. Extraire leur contenu avant de lancer PixSeek.

Les scripts réutilisent les dépendances natives et les modèles présents sur le poste. Pour préparer une nouvelle machine, suivre les sections ci-dessous.

## Windows x64

Le premier amorçage utilise `curl.exe`, `tar` compatible 7z et les redistribuables Visual C++ de Visual Studio indiqués dans [le verrou MSVC](../tools/binaries/msvc-win-x64.lock.json). Si la détection échoue, `stage-windows-crt.ps1 -RedistPath` accepte le répertoire de cette version.

```powershell
./scripts/bootstrap-windows.ps1
./scripts/build-windows.ps1
dotnet run --project PixSeek.Desktop -c Release --no-build
```

Le bootstrap installe les outils de base. Avant un nouvel amorçage, `./scripts/verify-dependencies.ps1` permet de contrôler une installation existante. Les outils avancés présents localement peuvent dépasser le contenu du verrou Windows. En particulier, AVIF, HEIF et ExifTool ne sont pas tous fournis par ce script. Les conserver dans `runtimes/win-x64/native/`. La disponibilité réelle dépend des essais effectués par PixSeek.

La cible [ModelAssets.targets](../tools/PixSeek.Build/ModelAssets.targets) télécharge les fichiers manquants de XLM-R, YuNet et SFace dans `models/` puis vérifie taille et SHA-256. Les tests ajoutent SigLIP2. Les manifestes sont dans [tools/models](../tools/models). Pour préparer un modèle séparément, utiliser `./scripts/install-model.ps1 -Model siglip2` (ou `xlmr`, `faces`).

Fermer la version Release en cours avant de reconstruire son exécutable. Pour publier la version autonome et vérifier ses modèles et notices, lancer `./scripts/publish-windows.ps1`. Le résultat se trouve dans `artifacts/publish/win-x64/`.

## Dépendances de compression vidéo

Les quatre modèles VMAF v1 sont intégrés dans PixSeek.Media. Windows utilise le filtre libvmaf de FFmpeg. Sous Linux x64, FFmpeg assure l’encodage et un second exécutable local, `ffmpeg-vmaf`, mesure les extraits. Android utilise FFmpeg et FFprobe compilés avec le NDK r29, MediaCodec, libvpx, dav1d, Opus et libvmaf.

Les scripts de publication Linux et Android appellent `prepare-video-native.ps1`. À la première compilation des outils, installer Docker avec des conteneurs Linux x64. Le script vérifie les archives par SHA-256. Pour reconstruire après une modification de `native/video/`, lancer la commande de la plateforme concernée.

```powershell
./scripts/prepare-video-native.ps1 -Target linux-x64 -Force
./scripts/prepare-video-native.ps1 -Target android -Force
```

La commande Linux s’exécute après `bootstrap-unix.ps1`. La commande Android produit les deux exécutables de chacune des quatre ABI dans `runtimes/android-video/`. Pour tester la compression sans modifier l’application installée, compiler en Debug avec `-p:VideoCompressionSmoke=true -r android-x64 -p:RuntimeIdentifiers=android-x64`, installer l’APK de test signé, puis lancer sur l’émulateur sélectionné.

```powershell
adb shell am start -n app.pixseek.videotest/app.pixseek.videotest.VideoCompressionSmokeActivity
adb shell run-as app.pixseek.videotest cat no_backup/video-test.json
```

Le résultat apparaît à la fin du test. L’activité utilise le fichier privé `no_backup/input.mp4` s’il existe, sinon elle crée une séquence de six secondes.

## Linux et macOS

Installer 7-Zip (`7zz` ou `7z`). Depuis Windows, lancer d’abord `./scripts/prepare-packaging-tools.ps1`. La [CI Unix](../.github/workflows/unix-release.yml) précise les prérequis par hôte.

```powershell
./scripts/publish-unix.ps1 -Rid linux-x64
./scripts/publish-unix.ps1 -Rid osx-arm64
./scripts/publish-unix.ps1 -Rid osx-x64
```

Choisir la commande correspondant à la cible. Chaque publication prépare le runtime depuis son verrou, contrôle les dépendances natives et produit une archive et son SHA-256 dans `artifacts/releases/`. La vérification croisée ne lance pas l’application cible. Sur macOS, la signature locale ad hoc ne vaut pas notarisation.

## Android depuis Windows

Les scripts de publication Android embarquent par défaut les poids FP32 de XLM-R et ViT-B/32 présents dans `models/xlmr/`. Le script [android-fp32.py](../tools/models/android-fp32.py) utilise ONNX 1.19.1 dans l’environnement de préparation, via `uv` ou avec le Python local. Il prépare une copie dans `artifacts/android-fp32/assets/`. Le téléphone lit dans `words.f32` les seules lignes du vocabulaire nécessaires à la requête.

Sur un poste préparé avant la version 0.3.3, exécuter une fois `./scripts/prepare-photo-native.ps1` avant la publication rapide. Cette commande ajoute le décodeur JPEG XL aux quatre bibliothèques Android. La préparation complète ci-dessous inclut cette étape.

Les tests Android utilisent les modèles INT8 et FP32 préparés ainsi que les images publiques `astronaut.png`, `chelsea.png` et `coffee.png` de scikit-image. Placer ces images dans `tests/fixtures/` ou `artifacts/android/fixtures/`, puis exécuter `dotnet test tests/PixSeek.Tests -c Release --filter "FullyQualifiedName~MobileUiTests|FullyQualifiedName~AndroidCoreTests"`.

L’APK universel FP32 pèse environ 1,76 Go. Prévoir aussi 1,51 Go pour ses ressources extraites, puis de la place pour l’index et les miniatures. Lors du changement de précision, la bibliothèque est réindexée à l’ouverture. Les originaux et la sélection Android sont conservés. Pour les appareils à mémoire ou stockage limités, `./build/android/Build.ps1 -Compact` ou `./scripts/publish-android.ps1 -SkipPrepare -Compact` conserve le modèle INT8.

Utiliser le workload Android, le SDK Android avec build-tools 36.0.0, un JDK 21, Git, CMake, Ninja et Python 3.11 ou plus récent compatible avec [les paquets de quantification](../tools/models/android-build-requirements.txt). Le script récupère le NDK r30. L’application cible Android 9+ et quatre ABI (arm64-v8a, armeabi-v7a, x86_64 et x86).

```powershell
./scripts/prepare-android.ps1
./scripts/publish-android.ps1 -SkipPrepare
```

La préparation construit sqlite-vec et [le pont photo](../native/photo), vérifie le tokenizer, quantifie XLM-R et indexe les ressources de l’APK. Avec les bibliothèques et modèles déjà préparés, `./scripts/prepare-android.ps1 -SkipNativeBuild -SkipModelGeneration` rafraîchit les licences et l’index sans compiler les bibliothèques ni recalculer les poids.

La publication vérifie la signature et l’alignement de l’APK dans `artifacts/releases/`. Sauvegarder séparément le keystore et son mot de passe, utilisés par défaut dans `artifacts/android/signing/`. Ils servent aux mises à jour de la même application.

## Tests et nettoyage

```powershell
dotnet test tests/PixSeek.Tests -c Release
./scripts/clean-workspace.ps1 -WhatIf
./scripts/clean-workspace.ps1
```

La suite complète requiert aussi les modèles mobiles préparés dans `artifacts/android/assets/models/`. Les tests C# utilisent [les images publiques](../tests/fixtures/README.md), des médias synthétiques et les outils natifs locaux. Ils couvrent notamment recherche, interface Avalonia sans écran, compression, intégrité des exports et reprise. Le test Android `./scripts/test-photo-android.ps1 -Device emulator-5580` installe une version Debug dédiée sur un émulateur x64 isolé.

Le nettoyage retire les compilations, caches de préparation, résultats de tests et publications locales. Sauvegarder les livrables à conserver avant son lancement. Le script préserve les modèles, les runtimes, les ressources et la signature Android ainsi que `TestDataset/`. Fermer PixSeek pour libérer aussi son répertoire actif.
