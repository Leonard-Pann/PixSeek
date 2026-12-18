using System.Globalization;
using System.Security.Cryptography;
using PixSeek.Core;

namespace PixSeek.Media;

/// <summary>CLI adapters for the staged Windows/Linux tools; the search itself lives in PixSeek.Core.</summary>
public sealed class DesktopPhotoCompressionBackend(EncodingRequest request, NativeTools tools, ProcessRunner runner,
    ImageMagickService images, PhotoMetadataService metadata) : IPhotoCompressionBackend
{
    public async Task<IPhotoCompressionSession> OpenAsync(string source, string workspace, CancellationToken ct)
    {
        if (tools.Capabilities?.ImageMetrics != true) throw new NotSupportedException("SSIMULACRA2 requis pour la compression automatique des photos.");
        var session = new Session(request, tools, runner, images, metadata, workspace);
        await session.InitializeAsync(ct);
        return session;
    }

    public CompressionPlan Command(PhotoEncodedCandidate candidate)
    {
        var encoder = Encoder(candidate.Codec);
        var mode = PhotoCompressionPolicy.ModeForQuality(request.Options.ImageAutoQuality);
        var swap = !candidate.ReversibleJpeg && request.Metadata.Technical.Orientation is >= 5 and <= 8;
        return CompressionProfileResolver.CreateAutomaticPhoto(request, encoder, candidate.Parameter,
            swap ? request.Metadata.Height : request.Metadata.Width, swap ? request.Metadata.Width : request.Metadata.Height,
            PhotoCompressionPolicy.Settings(candidate.Codec, mode), candidate.ReversibleJpeg);
    }

    private EncoderDescriptor Encoder(PhotoCodec codec) => tools.Capabilities!.Encoders.First(e => e.Available && e.Id == EncoderId(codec));
    internal static string EncoderId(PhotoCodec codec) => codec switch { PhotoCodec.Jxl => "cjxl", PhotoCodec.Avif => "avifenc", _ => "heif-enc" };
    internal static string CodecId(PhotoCodec codec) => codec switch { PhotoCodec.Jxl => "jxl", PhotoCodec.Avif => "avif", _ => "heic" };

    private sealed class Session(EncodingRequest request, NativeTools tools, ProcessRunner runner, ImageMagickService images,
        PhotoMetadataService metadata, string workspace) : IPhotoCompressionSession
    {
        private readonly string reference = Path.Combine(workspace, "photo-reference.png");
        private readonly List<(string Input, string[] References, PhotoRectangle Evaluation)> samples = [];
        private string[] fullReferences = [];
        private PhotoMetadataSnapshot snapshot = new();
        private MediaMetadata normalized = request.Metadata;
        private string? alphaSignature;
        private int sequence;
        public PhotoSourceInfo Source { get; private set; } = new(0, 0, 0, false);
        public IReadOnlyList<PhotoCodec> AvailableCodecs { get; private set; } = [];
        public async Task InitializeAsync(CancellationToken ct)
        {
            Directory.CreateDirectory(workspace);
            snapshot = await metadata.ReadAsync(request.SourcePath, ct);
            AvailableCodecs = new[] { PhotoCodec.Jxl, PhotoCodec.Avif, PhotoCodec.Heif }
                .Where(c => tools.Capabilities!.Encoders.Any(e => e.Available && e.Id == EncoderId(c))).ToArray();
            var unsupported = request.Metadata.Technical.BitDepth is < 1 or > 16 ||
                (AvailableCodecs.Contains(PhotoCodec.Jxl) && request.Metadata.Technical.BitDepth is not (8 or 16))
                ? "Profondeur source non prise en charge par la référence PNG : original conservé."
                : request.Metadata.Technical.ColorSpace.ToLowerInvariant() is not ("srgb" or "rgb" or "gray" or "") ? "Espace couleur source non pris en charge : original conservé." : null;
            if (unsupported != null)
            {
                Source = new(request.Metadata.Width, request.Metadata.Height, new FileInfo(request.SourcePath).Length, IsJpeg(), unsupported);
                return;
            }
            // ImageMagick may otherwise turn opaque RGBA into grayscale, or retain an
            // obsolete EXIF rotation on a raster whose pixels are already oriented.
            var gray = request.Metadata.Technical.ColorSpace.Equals("gray", StringComparison.OrdinalIgnoreCase);
            // JXL's ping result can say RGB for a grayscale ICC. For images without
            // alpha let the fully decoded pixels determine the PNG colour type.
            string[] preserveAlpha = request.Metadata.HasAlpha
                ? ["-define", gray ? "png:color-type=4" : "png:color-type=6"] : [];
            await images.RunAsync(["-limit", "memory", "256MiB", "-limit", "map", "512MiB", request.SourcePath,
                "-auto-orient", "+profile", "exif,xmp", "-depth", Depth, .. preserveAlpha,
                "-define", "png:compression-level=1", "-define", "png:exclude-chunks=date,time", reference], ct);
            normalized = await images.IdentifyAsync(reference, ct);
            // JPEG reconstruction preserves the original EXIF orientation. Some JXL
            // viewers ignore it, so only offer that candidate for upright JPEGs.
            Source = new(normalized.Width, normalized.Height, new FileInfo(request.SourcePath).Length,
                IsJpeg() && snapshot.Orientation == 1);
            if (request.Metadata.HasAlpha) alphaSignature = await images.AlphaSignatureAsync(reference, false, ct);
        }
        private string Depth => request.Metadata.Technical.BitDepth <= 8 ? "8" : "16";
        private bool IsJpeg() => request.Metadata.Codec.Equals("jpeg", StringComparison.OrdinalIgnoreCase) || request.Metadata.Codec.Equals("jpg", StringComparison.OrdinalIgnoreCase);

        public async Task PrepareRegionsAsync(IReadOnlyList<PhotoRegion> regions, CancellationToken ct)
        {
            fullReferences = await MetricReferencesAsync(reference, "full", ct);
            if (regions.Count == 1) return;
            // Read the full raster once for all crops. Subsequent trials reuse the prepared regions.
            var args = new List<string> { reference, "-depth", Depth, "-define", "png:compression-level=1" };
            for (var i = 0; i < regions.Count; i++)
            {
                var input = Path.Combine(workspace, $"photo-region-{i}.png");
                var metric = Path.Combine(workspace, $"photo-region-{i}-metric.png");
                args.AddRange(["(", "+clone", "-crop", Geometry(regions[i].Encoded), "+repage", "-write", input,
                    "-crop", Geometry(regions[i].Evaluated), "+repage", "-write", metric, "+delete", ")"]);
                samples.Add((input, [metric], regions[i].Evaluated));
            }
            args.Add("null:");
            await images.RunAsync(args, ct);
            for (var i = 0; i < samples.Count; i++)
            {
                var sample = samples[i];
                samples[i] = (sample.Input, await MetricReferencesAsync(sample.References[0], "region-" + i, ct), sample.Evaluation);
            }
        }

        public async Task<PhotoTrialResult> EncodeAndMeasureAsync(PhotoCompressionSettings settings, double parameter,
            bool regions, bool reversibleJpeg, CancellationToken ct)
        {
            if (settings.Codec != PhotoCodec.Jxl && request.Metadata.Technical.BitDepth > (settings.Codec == PhotoCodec.Avif ? 12 : 8))
                throw new NotSupportedException("La profondeur source ne peut pas être conservée par cet encodeur.");
            var encoder = tools.Capabilities!.Encoders.First(e => e.Available && e.Id == EncoderId(settings.Codec));
            if (!reversibleJpeg && PhotoMetadataService.PreservationIssue(snapshot, encoder.CodecId) is { } issue)
                throw new InvalidDataException(issue);
            if (regions)
            {
                var minimum = double.PositiveInfinity;
                foreach (var sample in samples)
                {
                    ct.ThrowIfCancellationRequested();
                    var stem = Path.Combine(workspace, "photo-trial-" + sequence++);
                    var encoded = stem + CompressionProfileResolver.Extension(encoder.CodecId);
                    var decoded = stem + ".png";
                    try
                    {
                        var plan = CompressionProfileResolver.CreateAutomaticPhoto(request, encoder, parameter, PhotoCompressionPolicy.RegionSize, PhotoCompressionPolicy.RegionSize, settings);
                        await EncodeAsync(plan, sample.Input, encoded, ct);
                        await DecodeAsync(encoded, decoded, sample.Evaluation, ct);
                        minimum = Math.Min(minimum, await ScoreAsync(sample.References, decoded, stem, ct));
                    }
                    finally { File.Delete(encoded); File.Delete(decoded); }
                }
                return new(minimum);
            }
            var finalStem = Path.Combine(workspace, "photo-candidate-" + sequence++);
            var output = finalStem + CompressionProfileResolver.Extension(encoder.CodecId);
            var fullDecoded = finalStem + ".png";
            var command = CompressionProfileResolver.CreateAutomaticPhoto(request, encoder, parameter,
                reversibleJpeg ? request.Metadata.Width : normalized.Width, reversibleJpeg ? request.Metadata.Height : normalized.Height, settings, reversibleJpeg);
            await EncodeAsync(command, reversibleJpeg ? request.SourcePath : reference, output, ct);
            if (reversibleJpeg) await VerifyJpegAsync(output, finalStem + ".jpg", ct);
            else await metadata.ApplyAsync(request with { DestinationPath = output }, command, ct, snapshot);
            await DecodeAsync(output, fullDecoded, null, ct);
            var score = await ScoreAsync(fullReferences, fullDecoded, finalStem, ct);
            string? validationIssue = null;
            try
            {
                if (!reversibleJpeg)
                {
                    var info = await images.IdentifyAsync(output, ct);
                    CompressionVerificationService.ValidatePhotoMetadata(request.Metadata, info, command);
                    if (info.Technical.BitDepth != request.Metadata.Technical.BitDepth) throw new InvalidDataException("Profondeur de couleur modifiée.");
                    if (!string.Equals(info.Technical.ColorSpace, normalized.Technical.ColorSpace, StringComparison.OrdinalIgnoreCase))
                    {
                        var type = (await images.RunAsync([fullDecoded, "-format", "%[type]", "info:"], ct)).Trim();
                        if (!normalized.Technical.ColorSpace.Equals("gray", StringComparison.OrdinalIgnoreCase) || !type.Contains("gray", StringComparison.OrdinalIgnoreCase))
                            throw new InvalidDataException("Modèle de couleur modifié.");
                    }
                    if (alphaSignature != null && alphaSignature != await images.AlphaSignatureAsync(fullDecoded, false, ct))
                        throw new InvalidDataException("Canal alpha modifié.");
                    await metadata.VerifyAsync(request with { DestinationPath = output }, command, ct, snapshot);
                }
            }
            catch (InvalidDataException e) { validationIssue = e.Message; }
            finally { File.Delete(fullDecoded); }
            return new(score, new(output, settings.Codec, parameter, score, new FileInfo(output).Length, validationIssue == null, reversibleJpeg, validationIssue));
        }

        private Task EncodeAsync(CompressionPlan plan, string input, string output, CancellationToken ct) =>
            runner.CheckedAsync(tools.PathFor(plan.Tool), CompressionProfileResolver.Bind(plan, input, output).Arguments, ct);
        private Task DecodeAsync(string input, string output, PhotoRectangle? crop, CancellationToken ct)
        {
            var args = new List<string> { input, "-auto-orient" };
            if (crop is { } rectangle) args.AddRange(["-crop", Geometry(rectangle), "+repage"]);
            args.AddRange(["-depth", Depth, "-define", "png:compression-level=1", output]);
            return images.RunAsync(args, ct);
        }
        private async Task<string[]> MetricReferencesAsync(string input, string name, CancellationToken ct)
        {
            if (!request.Metadata.HasAlpha) return [input];
            var black = Path.Combine(workspace, "photo-metric-" + name + "-black.png");
            var white = Path.Combine(workspace, "photo-metric-" + name + "-white.png");
            await RenderAsync(input, black, white, ct);
            return [black, white];
        }
        private Task RenderAsync(string input, string black, string white, CancellationToken ct) => images.RunAsync([input,
            "(", "+clone", "-background", "black", "-alpha", "remove", "-alpha", "off", "-write", black, "+delete", ")",
            "-background", "white", "-alpha", "remove", "-alpha", "off", white], ct);
        private async Task<double> ScoreAsync(string[] references, string decoded, string stem, CancellationToken ct)
        {
            string[] rendered = [decoded];
            if (references.Length == 2)
            {
                rendered = [stem + "-black.png", stem + "-white.png"];
                await RenderAsync(decoded, rendered[0], rendered[1], ct);
            }
            var score = double.PositiveInfinity;
            try
            {
                for (var i = 0; i < references.Length; i++)
                {
                    var value = (await runner.CheckedAsync(tools.PathFor("ssimulacra2"), [references[i], rendered[i]], ct, timeout: TimeSpan.FromMinutes(2))).Trim();
                    if (!double.TryParse(value, NumberStyles.Float, CultureInfo.InvariantCulture, out var metric) || !double.IsFinite(metric))
                        throw new InvalidDataException("Score SSIMULACRA2 invalide : " + value);
                    score = Math.Min(score, metric);
                }
                return score;
            }
            finally { if (rendered.Length == 2) foreach (var path in rendered) File.Delete(path); }
        }
        private async Task VerifyJpegAsync(string encoded, string reconstructed, CancellationToken ct)
        {
            try
            {
                await runner.CheckedAsync(tools.PathFor("djxl"), [encoded, reconstructed], ct, timeout: TimeSpan.FromMinutes(2));
                await using var a = File.OpenRead(request.SourcePath); await using var b = File.OpenRead(reconstructed);
                var before = await SHA256.HashDataAsync(a, ct);
                var after = await SHA256.HashDataAsync(b, ct);
                if (!before.AsSpan().SequenceEqual(after))
                    throw new InvalidDataException("Reconstruction JPEG différente de l'original.");
            }
            finally { File.Delete(reconstructed); }
        }
        private static string Geometry(PhotoRectangle r) => FormattableString.Invariant($"{r.Width}x{r.Height}+{r.X}+{r.Y}");
        public ValueTask DisposeAsync() => ValueTask.CompletedTask;
    }
}
