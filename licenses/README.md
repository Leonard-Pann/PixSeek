# Composants tiers

Le code PixSeek est sous licence MIT (fichier `LICENSE`). Les composants ci-dessous gardent leurs propres licences. Les versions et empreintes exactes figurent dans les verrous NuGet, `tools/binaries/` et `tools/models/` du dépôt.

## Interface, stockage et inférence

| Composants | Licence et origine |
|---|---|
| [.NET, Microsoft.Extensions, SQLite et ML.Tokenizers](https://github.com/dotnet), [Avalonia](https://github.com/AvaloniaUI/Avalonia), [SkiaSharp](https://github.com/mono/SkiaSharp), [CommunityToolkit.Mvvm](https://github.com/CommunityToolkit/dotnet) | MIT, avec les notices propres aux bibliothèques natives |
| Inter | SIL Open Font License 1.1 |
| [ONNX Runtime](https://github.com/microsoft/onnxruntime) | MIT, voir `onnxruntime-MIT.txt` et `onnxruntime-ThirdPartyNotices.txt` |
| [sqlite-vec](https://github.com/asg017/sqlite-vec/tree/v0.1.6) | MIT ou Apache-2.0, voir `sqlite-vec-LICENSE.txt` |
| [Tokenizers.HuggingFace](https://github.com/IgnaciodelaTorreArias/Tokenizers.HuggingFace.DotNet) | Apache-2.0 |
| [XLM-RoBERTa / ViT-B-32, LAION-5B](https://huggingface.co/immich-app/XLM-Roberta-Base-ViT-B-32__laion5b_s13b_b90k) | MIT, voir `openclip-LICENSE.txt` |
| [SigLIP2 ViT-B/16 WebLI](https://huggingface.co/timm/ViT-B-16-SigLIP2), [export ONNX](https://huggingface.co/immich-app/ViT-B-16-SigLIP2__webli) | Apache-2.0, modèle facultatif |
| [YuNet et SFace](https://github.com/opencv/opencv_zoo/tree/48b10fa505aeb51fbd127fc60a5c660040e823b7/models) | YuNet © Shiqi Yu, MIT (`YuNet-MIT.txt`). SFace sous Apache-2.0 |

Le texte Apache commun est dans `Apache-2.0.txt`. Les images de test et leurs crédits restent dans `tests/fixtures/` du dépôt.

## Multimédia et distribution

- [FFmpeg et FFprobe](https://ffmpeg.org/releases/ffmpeg-8.1.2.tar.xz) s’exécutent séparément. La variante GPL intègre notamment x264 et x265. Voir `FFmpeg-GPLv3.txt`, le README [Gyan](https://www.gyan.dev/ffmpeg/builds/) livré sous Windows et les recettes [conda-forge](https://github.com/conda-forge/ffmpeg-feedstock) sur Unix.
- [ImageMagick](https://github.com/ImageMagick/ImageMagick) et ses délégués sont décrits dans `ImageMagick-LICENSE.txt` et `ImageMagick-SBOM.json`. [libjxl](https://github.com/libjxl/libjxl) fournit cjxl, djxl et SSIMULACRA2. Le dossier `photo/` regroupe son texte BSD-3-Clause et ceux des composants du pont Android (Brotli, Highway, libjpeg-turbo, libpng, APNG, skcms et zlib).
- [LibVLCSharp](https://code.videolan.org/videolan/LibVLCSharp) et [LibVLC](https://code.videolan.org/videolan/vlc) utilisent la LGPL-2.1 ou ultérieure (`LGPL-2.1.txt`). Les bibliothèques et modules sont chargés dynamiquement. Sources pour [Windows](https://code.videolan.org/videolan/libvlc-nuget), [Debian](https://sources.debian.org/src/vlc/) et [macOS](https://download.videolan.org/pub/videolan/vlc/3.0.23/vlc-3.0.23.tar.xz).
- Windows embarque les redistribuables Visual C++ CRT et OpenMP sous Microsoft Software License Terms. Les outils complémentaires ont leurs notices dans le dossier natif. Sous Unix, ce dossier conserve aussi les licences des paquets conda-forge, Debian ou VideoLAN et, sous Linux, celles de la chaîne ExifTool/Perl.

Avant redistribution, vérifier les licences de chaque binaire et module retenu et préparer les sources correspondantes pour les composants GPL et LGPL.
