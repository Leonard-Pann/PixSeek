# Compression et export complet sur desktop

La compression crée un export distinct : elle ne modifie, ne déplace ni ne supprime les sources. Pour un dossier `Photos`, la destination proposée est le dossier voisin `Photos - PixSeek Optimized`. Une destination égale à la source ou située dans celle-ci est refusée, y compris au travers de liens. L'export d'un dossier parcourt ses sous-dossiers et copie aussi les fichiers non reconnus, y compris ceux des anciens exports qui s'y trouvent ; une sélection inclut également ses fichiers compagnons reconnus. Les erreurs de lecture ou de copie ne sont pas masquées.

Les sous-dossiers sont reproduits et les collisions résolues sans écrasement, avec un suffixe numérique si nécessaire. Une sortie convertie prend l'extension du format cible ; une copie conserve le nom et l'extension de la source. Un fichier temporaire est vérifié avant publication. Le gain affiché compare les tailles réellement exportées ; il ne représente pas de place libérée puisque les originaux restent présents.

## Réglages et choix adaptatif

L’algorithme photo Auto suit désormais [ALGO.md](ALGO.md), avec un moteur C# partagé entre desktop et Android. Les constantes, les seuils séparés et la validation finale sont détaillés dans [PHOTO_COMPRESSION_IMPLEMENTATION.md](PHOTO_COMPRESSION_IMPLEMENTATION.md). Le codec suit la priorité JXL → AVIF → HEIF/x265. Les paragraphes concernant la vidéo ci-dessous décrivent son moteur existant.

Le panneau desktop accepte un dossier ou une sélection, une destination et trois modes : Sans perte perceptible, Qualité et Meilleure compression. Pour les photos Auto, les seuils et budgets sont définis dans `PhotoCompressionPolicy.cs`. La recherche utilise SSIMULACRA2, conserve la résolution et valide séparément la profondeur, l’alpha et les métadonnées. Les anciennes valeurs 90, 65 et 35 du curseur servent à retrouver le mode enregistré.

La vidéo conserve ses objectifs internes de fidélité dans `AdaptiveCompressionPolicy.cs`, ses mesures VMAF par fenêtres et ses encodeurs AV1, HEVC, H.264 ou VP9, y compris les backends matériels disponibles. Le planificateur vidéo peut essayer une résolution réduite dans certaines conditions en mode Meilleure compression. En mode avancé, le choix explicite d’un codec photo ou vidéo conserve ses contrôles natifs. PNG reste disponible manuellement ; le moteur photo Auto suit la priorité JXL, AVIF, HEIF/x265.

Pour une vidéo, le moteur peut copier le flux vidéo et optimiser l'audio ou réencoder la vidéo. Certaines pistes audio admissibles sont converties en Opus ; les autres sont copiées, notamment lorsque la disposition ou des extensions doivent être préservées. Les flux sont mappés explicitement dans un conteneur MKV ; sous-titres, pièces jointes, dispositions et métadonnées sont soumis aux contrôles de conservation. Une métrique sur des fenêtres n'est pas une garantie de qualité sur chaque image ou de fidélité audio subjective.

## Vérification et repli

La préservation des métadonnées est imposée à l'export, même si d'anciens paramètres demandent leur suppression. ExifTool et FFprobe participent à l'inventaire et à la vérification des informations selon le type de média ; les sorties, pistes et données auxiliaires sont contrôlées par `CompressionVerificationService` et `PhotoMetadataService`. Les chemins non pris en charge ou dont la conservation ne peut être vérifiée conduisent à une copie de l'original. Les cas HDR, images animées ou multipages, fichiers illisibles, outils absents, échec de conversion ou de vérification et absence de gain lorsque l'option correspondante est active peuvent notamment déclencher ce repli. La copie est vérifiée par SHA-256 ; une erreur de copie produit un échec, pas un succès fictif.

Les statuts `Converti` et `Copié` représentent des exports réussis. Une source modifiée, un nouvel élément détecté pendant un export de dossier, ou un fichier non exporté rend le bilan incomplet. Les fichiers associés reconnus, par exemple XMP, AAE ou sous-titres externes, sont eux aussi exportés. La vérification réduit les risques de perte de données mais ne remplace pas un contrôle sur les formats rares et les fichiers importants.

## Progression, annulation et reprise

La progression vidéo exploite les informations de FFmpeg ; les traitements image n'exposent pas nécessairement de progression interne. La pause prend effet entre les fichiers et l'annulation arrête les processus enfants et nettoie les temporaires. Les travaux et résultats sont enregistrés dans SQLite, sans nouveau rapport JSON dans la destination.

Relancer une opération interrompue avec la même source, destination, sélection et les mêmes options permet de reprendre les éléments validés. Avant leur réutilisation, les empreintes SHA-256 de la source et de la sortie sont à nouveau contrôlées. Les résultats anciens sans correspondance ne sont pas écrasés.

Pour les limites de validation, voir [TESTING.md](TESTING.md) et [KNOWN_LIMITATIONS.md](KNOWN_LIMITATIONS.md). Le [rapport du 4 décembre](rapport-best-compression-2026-12-04.md) est une étude historique et une proposition, pas une spécification de l'algorithme actuel. Les licences et obligations des outils sont décrites dans [DEPENDENCIES.md](../DEPENDENCIES.md) et [THIRD_PARTY_NOTICES.md](../THIRD_PARTY_NOTICES.md).
