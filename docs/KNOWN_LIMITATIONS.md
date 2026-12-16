# Limites connues

Cette page décrit les limites visibles dans le code et les validations documentées, sans supposer que les anciens résultats de test s'appliquent automatiquement à la version courante. Voir [TESTING.md](TESTING.md) pour les campagnes datées.

## Recherche et bibliothèque

- La recherche sémantique locale et la reconnaissance faciale ont été exercées sur de petits corpus publics, pas évaluées sur toutes les collections ou populations. Les scores ne sont pas des probabilités d'identité ; faux positifs et omissions restent possibles.
- Les filtres de type, dossier et personne sont appliqués avant le KNN ; la recherche renvoie au plus 240 médias. La galerie sans recherche est paginée. Les scènes vidéo sont échantillonnées : une scène entre deux images peut être manquée et seule la meilleure scène trouvée est mise en avant.
- Les visages sont indexés dans les photos, pas dans les frames vidéo. Les petits visages, profils, flous ou occlusions sont particulièrement difficiles. Voir [PEOPLE.md](PEOPLE.md).
- Le suivi des fichiers repose sur taille, date et version. Un déplacement est traité comme disparition et nouvel ajout ; les doublons ne sont pas fusionnés. Un disque déconnecté n'est pas purgé. Les dates de tri correspondent à la modification du fichier, pas à une chronologie EXIF complète.
- L'inférence des modèles sémantiques et faciaux utilise le CPU. Les modèles et leur chargement demandent de l'espace disque et de la mémoire. L'indexation et la réindexation peuvent durer longtemps sur de grandes bibliothèques.

## Lecture, export et interface

- La visionneuse desktop limite l'aperçu photo à 4 096 pixels, sans tuilage pleine résolution ni édition. Les formats rares et supports lents peuvent nécessiter un décodage de secours plus long. Le rendu vidéo LibVLC est borné à 1 920 × 1 080 ; les performances 4K/HDR, tous les codecs et toutes les pistes ne sont pas garantis.
- L'export desktop essaie des conversions ou copie l'original quand une voie vérifiable n'est pas disponible. La qualité mesurée sur des fenêtres et les vérifications de métadonnées ne prouvent pas la fidélité de tous les médias possibles. HDR et autres données auxiliaires non validées entraînent un repli. Le mode automatique Meilleure compression vidéo peut réduire la résolution ; la compression photo conserve ses dimensions. Voir [COMPRESSION.md](COMPRESSION.md).
- La pause d'un export intervient entre fichiers ; il n'y a pas de reprise au milieu d'un encodage. La reprise du job et les copies sont vérifiées, mais une erreur de lecture/copie ou une modification de la source peut rendre l'export incomplet.
- Les sélecteurs natifs, périphériques audio, interactions réelles de presse-papier et formats rares ne sont pas entièrement couverts par les tests Headless. Les erreurs d'outils externes peuvent rester dans leur langue d'origine. Le cache ne dispose pas d'une interface complète de quota automatique.

## Plateformes et distribution

- Windows x64 est la plateforme des validations locales documentées ; la publication n'a pas été documentée comme testée sur une VM vierge. Linux x64 et macOS ARM64/x64 ont fait l'objet de compilations croisées et de contrôles statiques historiques, pas d'une validation native complète attestée ici. Voir [CROSS_PLATFORM.md](CROSS_PLATFORM.md).
- Android propose la compression des photos sélectionnées, avec export SAF et conservation des originaux. Les formats d’entrée non pris en charge par le décodeur natif sont copiés à l’identique ; les validations documentées ne remplacent pas des essais sur téléphones réels. Voir [ANDROID.md](ANDROID.md). Aucun projet iOS ou navigateur opérationnel n’est décrit ici.
- Les bundles macOS issus de Windows ne sont ni signés Developer ID ni notarisés. Il n'y a pas d'installateur ou de mise à jour automatique documentés ; les conditions des modèles et binaires tiers restent à vérifier avant redistribution.
