# PixSeek

PixSeek indexe des photos et des vidéos sur la machine. La recherche combine une description en langage naturel, les noms de fichiers et des profils de personnes. Pour une vidéo, le résultat pointe vers la scène la plus proche de la requête.

1. Ajoutez un dossier ou un album et laissez l’indexation démarrer.
2. Cherchez par exemple « chat sur un canapé » ou filtrez par source, type et personne.
3. Pour réduire le poids des fichiers, choisissez une destination séparée. PixSeek conserve les originaux et copie les fichiers qu’il ne peut pas convertir de façon sûre. Vérifiez le bilan d’export avant de gérer les sources.

Le bureau propose la compression photo et vidéo. Android utilise les sélecteurs système et compresse les photos sélectionnées. L’inférence est locale. La préparation initiale et l’installation de modèles optionnels peuvent nécessiter Internet.

## Démarrage sous Windows x64

Avec le SDK .NET 10, PowerShell 7 et les [prérequis natifs](docs/BUILD.md) installés, lancez depuis la racine du dépôt les commandes suivantes.

```powershell
./scripts/bootstrap-windows.ps1
dotnet run --project PixSeek.Desktop -c Release
```

Si les outils Windows sont déjà présents dans `runtimes/win-x64`, seule la seconde commande est nécessaire. Le premier build prépare et vérifie les modèles.

## Documentation

- [Compiler, tester, publier et nettoyer](docs/BUILD.md) sous Windows, Linux, macOS et Android.
- [Architecture, données locales, recherche et visages](docs/ARCHITECTURE.md).
- [Compression et export](docs/COMPRESSION.md), dont [l’algorithme photo](docs/ALGO.md).

[Licence MIT](LICENSE) · [Composants tiers](licenses/README.md)
