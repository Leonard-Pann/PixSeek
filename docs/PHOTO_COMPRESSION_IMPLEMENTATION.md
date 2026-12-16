# Compression photo C#

Le moteur automatique suit `ALGO.md`. La recherche et les constantes se trouvent dans `src/PixSeek.Core/PhotoCompression.cs`, partagés entre desktop et Android. La vidéo conserve son moteur précédent. Les encodeurs manuels desktop conservent leurs contrôles natifs.

## Politique

Priorité JXL, puis AVIF, puis HEIF/x265. Le moteur utilise les paramètres initiaux, pas, nombres d’essais et budgets du document. Il conserve les deux bornes de recherche, sans réutiliser un résultat déjà dégradé comme source. Une recherche sur régions s’arrête avant un nouvel essai lorsque 80 % du budget est consommé ; l’essai engagé et la validation finale peuvent dépasser ce budget. Une petite image est évaluée entière.

Les seuils du document sont volontairement distincts : recherche entière 88,5/81,15/69 ; recherche régionale 85,45/74,12/64,89 ; sélection régionale 85/75/65 ; validation finale entière 90/80/70 ou 84/74/64 après recherche régionale. Les deux gains minimaux sont obligatoires, même si « conserver uniquement les fichiers plus petits » est désactivé : cela fait partie de la politique automatique.

Chaque région est encodée à sa taille réelle, au plus 384 × 384 pixels. Seul son centre, au plus 320 × 320, est évalué ; les petits côtés sont découpés sans agrandissement. Le minimum des scores régionaux sert à la recherche. Une seule image entière est ensuite encodée avec le paramètre sélectionné. Les essais entiers déjà validés sont réutilisés sans réencodage. La piste JPEG→JXL réversible, supplémentaire en Perceptual Lossless, vérifie la reconstruction exacte du JPEG.

## Desktop Windows et Linux

`DesktopPhotoCompressionBackend` utilise les outils embarqués. La référence et les régions sont préparées une fois par photo ; les références de mesure sont réutilisées entre essais. Les images transparentes sont mesurées sur fonds noir et blanc, et leur alpha est vérifié séparément. La géométrie, la profondeur, les métadonnées descriptives et le profil ICC sont contrôlés avant publication. Les informations techniques propres au conteneur PNG ne sont pas assimilées à des champs descriptifs EXIF/XMP.

Le panneau Auto propose les trois modes photo. Les anciennes valeurs enregistrées du curseur sont rattachées au mode le plus proche : ≥82,5 Perceptual Lossless, ≥50 Quality, sinon Best Compression. Le réglage photo avancé est indépendant du réglage vidéo.

Sous Linux, `scripts/bootstrap-unix.ps1 -Rid linux-x64` prépare aussi SSIMULACRA2, ExifTool et son interpréteur Perl embarqué. Les dépendances et empreintes sont épinglées dans `tools/binaries/linux-x64.lock.json`. Aucun encodeur arbitraire du PATH n’est exécuté par l’application.

## Android

Le bouton « Compresser » de la sélection ouvre les trois modes et le sélecteur système du dossier de destination. Seules les photos sélectionnées sont traitées. Les sources `content://` sont lues dans un espace temporaire privé ; l’export crée un nouveau document SAF avec un nom unique et vérifie son SHA-256 après écriture. Une photo sans résultat validé est copiée à l’identique. Les erreurs d’export sont comptées et affichées. L’annulation conserve les exports déjà terminés.

`NativePhotoCompressionBackend` appelle `libpixseekphoto.so` dans le processus. La bibliothèque fournit JXL et SSIMULACRA2 ; la priorité JXL est donc toujours satisfaite sur Android. Aucun exécutable n’est lancé depuis le stockage de l’application. Une photo utilise un seul worker dédié ; les références et les régions sont réutilisées entre essais, puis leurs handles natifs sont libérés par `Dispose`, avec un finaliseur de secours.

La chaîne native accepte JPEG, PNG, JXL et PNM pris en charge par libjxl. Les autres entrées, les animations, les données HDR/auxiliaires et les métadonnées dont le transport n’est pas garanti sont conservées par copie. La limite native est de 32 mégapixels en 64 bits, 16 mégapixels en 32 bits ; les images qui dépassent cette limite sont également copiées. Il n’y a pas de réduction silencieuse de résolution ou de profondeur. Le bouton n’apparaît que si la bibliothèque native est disponible.

`scripts/prepare-photo-native.ps1` construit les quatre ABI Android à partir de la révision et des sous-modules épinglés dans `tools/binaries/photo-native.lock.json`. Il faut Git, CMake, Ninja et le NDK r30 ; Visual Studio CMake/Ninja sont détectés sur Windows. `scripts/prepare-android.ps1` appelle cette préparation et embarque les licences. Les binaires générés dans `runtimes/android` sont ignorés par Git.

## Validation

Les tests `PhotoCompressionTests.cs` couvrent les constantes des neuf profils, les bornes, la convergence, les seuils séparés, les budgets souples, la priorité des codecs, le JPEG réversible, les gains et l’annulation. Les tests natifs desktop exécutent les trois modes JXL, les replis AVIF/HEIF, la recherche régionale, les niveaux de gris et l’alpha en 16 bits.

Commande desktop :

```powershell
dotnet test tests/PixSeek.Tests/PixSeek.Tests.csproj --filter "FullyQualifiedName~PhotoCompression|FullyQualifiedName~MobileUiTests|FullyQualifiedName~CompressionTests|FullyQualifiedName~CompleteExport"
```

L’activité `PhotoCompressionSmokeActivity` est compilée seulement avec `-c Debug -p:PhotoCompressionSmoke=true`. Elle utilise exclusivement les fixtures synthétiques de `artifacts/photo-native/fixtures`, produit `cache/photo-smoke.json` dans l’émulateur et n’est pas incluse dans les distributions normales. Les essais n’équivalent pas à une nouvelle campagne exhaustive sur le dataset ; les budgets restent dépendants du matériel et de sa charge.

État de validation au 14 décembre 2026 : la dernière suite de régression a passé 75 tests de compression, politique, export et interface, sans échec ni test ignoré (`artifacts/photo-native/final-regression-tests.log`). La compilation Release Windows et la compilation Android normale réussissent. Les encodages JXL, SSIMULACRA2 et ExifTool Linux ont été exécutés sous WSL ; l’interface Linux n’a pas été testée. Les quatre variantes natives Android ont été compilées et leur alignement de 16 Kio vérifié.

La chaîne C# Android a exécuté les 15 combinaisons des trois modes avec JPEG, PNG RGB 8 bits, PNG RGB 16 bits, PNG transparent et PNG de 1,57 mégapixel déclenchant la recherche régionale. Les 15 sorties ont passé les critères de qualité, de gain et de validation technique ; les essais supplémentaires JPEG réversibles sont également exercés. Le rapport est enregistré dans `artifacts/photo-native/android-results.json`. L’APK normal a aussi été compilé sans avertissement ni erreur et lancé dans l’émulateur, sans plantage observé. Les fichiers embarqués sont copiés via le NDK avec vérification des empreintes ; les documents SAF utilisent des descripteurs de fichiers. Ces tests sur émulateur x86_64 ne valident pas encore l’export interactif SAF sur téléphone physique ni l’exécution sur les trois autres ABI.

Relancer les vérifications Android :

```powershell
.\scripts\prepare-photo-native.ps1
.\scripts\test-photo-android.ps1 -Device emulator-5580
```

Le script suppose un émulateur isolé déjà lancé et les prérequis Android préparés. La validation a utilisé le SDK .NET 10.0.402 et le workload Android 36.1.2 ; une installation privée de diagnostic est disponible dans `artifacts/photo-native/dotnet10`, sans modification du SDK système. Le paramètre `-Dotnet artifacts/photo-native/dotnet10/dotnet.exe` permet de la réutiliser. Les APK de diagnostic ne sont pas des distributions à publier.
