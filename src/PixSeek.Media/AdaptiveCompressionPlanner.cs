using System.Diagnostics;
using PixSeek.Core;

namespace PixSeek.Media;

/// <summary>Bounded independent trials from the source; never a chain of lossy generations.</summary>
public sealed class AdaptiveCompressionPlanner(
    NativeTools tools, ProcessRunner runner, ImageMagickService images,
    PhotoMetadataService metadata, PerceptualQualityEvaluator evaluator, EncodingPerformanceEstimator performance)
{
    public async Task<PreparedCompressionPlan> PrepareAsync(EncodingRequest request, string workspace,
        IProgress<EncodingProgress> progress, CancellationToken ct, Func<CancellationToken, Task>? checkpoint = null, double elapsedSeconds = 0)
    {
        var codec = CompressionCodecs.Normalize(request.MediaType == MediaType.Image ? request.Options.ImageCodec : request.Options.VideoCodec);
        if (codec == "original") return Skipped(request, "Keep original : aucune transformation, y compris audio et métadonnées.");
        if (UnsupportedReason(request.Metadata, request.MediaType) is { } unsupported) return Skipped(request, unsupported);
        _ = tools.Capabilities ?? throw new InvalidOperationException("Diagnostics des encodeurs requis.");
        Directory.CreateDirectory(workspace);
        return request.MediaType == MediaType.Image
            ? await PhotoAsync(request, codec, workspace, progress, ct, checkpoint)
            : await VideoAsync(request, codec, workspace, progress, ct, checkpoint, elapsedSeconds);
    }

    public static string? UnsupportedReason(MediaMetadata media, MediaType type)
    {
        if (media.Width <= 0 || media.Height <= 0) return "Dimensions source invalides.";
        if (media.Hdr || media.Technical.HasDynamicHdr || media.Technical.HasGainMap || media.Technical.HasAuxiliaryImages)
            return "HDR, gain map ou données auxiliaires conservés : chaîne complète non validée.";
        if (type == MediaType.Image && media.FrameCount > 1) return "Image animée ou multipage conservée intégralement.";
        if (type == MediaType.Video && media.Technical.Interlaced) return "Vidéo entrelacée conservée : transformation des champs non validée.";
        if (type == MediaType.Video && media.HasAlpha) return "Vidéo avec alpha conservée : encodage alpha non validé.";
        if (type == MediaType.Video && media.Technical.Streams.Count(s => s.CodecType == "video" && !s.AttachedPicture) != 1)
            return "Nombre de flux vidéo principaux non pris en charge par la chaîne de vérification.";
        if (type == MediaType.Video && media.Technical.Streams.Any(s => s.CodecType is not ("video" or "audio" or "subtitle" or "attachment")))
            return "Flux auxiliaire non transportable par le conteneur MKV validé ; original conservé.";
        if (type == MediaType.Video && media.DurationMilliseconds <= 0) return "Durée vidéo inconnue : échantillonnage et synchronisation non vérifiables.";
        return null;
    }

    private async Task<PreparedCompressionPlan> PhotoAsync(EncodingRequest r, string codec, string workspace, IProgress<EncodingProgress> progress,
        CancellationToken ct, Func<CancellationToken, Task>? checkpoint)
    {
        if (codec != "auto") return await ManualPhotoAsync(r, codec, workspace, ct);
        var backend = new DesktopPhotoCompressionBackend(r, tools, runner, images, metadata);
        var mode = PhotoCompressionPolicy.ModeForQuality(r.Options.ImageAutoQuality);
        var outcome = await new PhotoCompressionEngine().CompressAsync(backend, r.SourcePath, workspace, mode,
            new Progress<PhotoSearchProgress>(p => progress.Report(new(.06 + .24 * p.Attempt / p.Maximum,
                p.Final ? "Encodage et validation de la photo entière" : $"Recherche de qualité · essai {p.Attempt}/{p.Maximum}")
                { Phase = p.Final ? "Quality" : "Search", EstimatedRemaining = TimeSpan.FromSeconds(Math.Max(0, (p.Budget - p.Elapsed).TotalSeconds)) })), ct, checkpoint);
        if (outcome.Candidate is not { } candidate)
            return Skipped(r, outcome.Issues.Count == 0 ? outcome.StopReason
                : $"Original conservé ({outcome.Trials.Count} essai(s), {outcome.StopReason}). " + string.Join(" · ", outcome.Issues));
        var command = backend.Command(candidate);
        return new()
        {
            Command = command, IsAutomatic = true, SourceMetadata = r.Metadata, CandidatePath = candidate.Path,
            ReferencePath = Path.Combine(workspace, "photo-reference.png"), EstimatedSeconds = outcome.Elapsed.TotalSeconds,
            QualityReport = new()
            {
                Metric = "SSIMULACRA2", Version = PhotoCompressionPolicy.Version, Passed = true, Score = candidate.Score,
                MinimumWindowScore = candidate.Score, Sampled = false,
                Details = $"Image entière validée ; {outcome.RegionCount} région(s), {outcome.Trials.Count} essai(s), arrêt : {outcome.StopReason}."
            },
            Reason = candidate.ReversibleJpeg ? "JPEG→JXL avec reconstruction exacte vérifiée." : "Plus petit candidat satisfaisant la qualité et les deux gains minimaux."
        };
    }

    private async Task<PreparedCompressionPlan> ManualPhotoAsync(EncodingRequest r, string codec, string workspace, CancellationToken ct)
    {
        var encoder = tools.Capabilities!.Encoders.FirstOrDefault(e => e.Available && e.CodecId == codec &&
            (r.Options.ImageEncoderId == null || e.Id == r.Options.ImageEncoderId));
        if (encoder == null) return Skipped(r, "Encodeur photo demandé indisponible : " + (r.Options.ImageEncoderId ?? codec));
        if (r.Options.ImageRateControl is { } rate && rate != encoder.RateControl)
            return Skipped(r, "Le contrôle de qualité enregistré ne correspond pas au backend ; reconfigurez le réglage natif.");
        var q = r.Options.ImageNativeQuality ?? (codec == "jxl" ? r.Options.Distance : r.Options.ImageQuality) ?? encoder.DefaultQuality;
        var reversible = codec == "jxl" && q == 0 && r.Options.KeepMetadata && r.Metadata.Codec.Equals("JPEG", StringComparison.OrdinalIgnoreCase);
        var reference = reversible ? r.SourcePath : Path.Combine(workspace, "reference.png");
        if (!reversible) await images.RunAsync([r.SourcePath, "-auto-orient", "-depth", r.Metadata.Technical.BitDepth <= 8 ? "8" : "16", reference], ct);
        var normalized = reversible ? r.Metadata : await images.IdentifyAsync(reference, ct);
        var command = CompressionProfileResolver.Create(r, encoder, q, normalized.Width, normalized.Height,
            codec == "png" || (codec == "jxl" && q == 0), reversible);
        var output = Path.Combine(workspace, "photo-manual" + command.Extension);
        await RunAsync(command, reference, output, ct);
        await metadata.ApplyAsync(r with { DestinationPath = output }, command, ct);
        return new() { Command = command, CandidatePath = output, ReferencePath = reference, SourceMetadata = r.Metadata,
            Reason = "Codec, backend et qualité native imposés." };
    }

    private async Task<PreparedCompressionPlan> VideoAsync(EncodingRequest r, string codec, string workspace,
        IProgress<EncodingProgress> progress, CancellationToken ct, Func<CancellationToken, Task>? checkpoint, double elapsedSeconds)
    {
        var clock = Stopwatch.StartNew();
        var caps = tools.Capabilities!;
        var media = r.Metadata;
        if (codec != "auto")
        {
            var e = caps.Encoders.Where(e => e.Available && e.Tool == "ffmpeg" && e.CodecId == codec &&
                    (r.Options.VideoEncoderId == null || e.Id == r.Options.VideoEncoderId) && Compatible(e,media))
                .OrderByDescending(e => e.Hardware).FirstOrDefault();
            if (e == null) return Skipped(r, "Codec/backend demandé absent ou incompatible avec la profondeur et la chroma source.");
            if (r.Options.VideoRateControl is { } mode && mode != e.RateControl) return Skipped(r, "Le contrôle natif enregistré ne correspond pas au backend.");
            var command = CompressionProfileResolver.Create(r, e, r.Options.VideoNativeQuality ?? r.Options.Crf ?? e.DefaultQuality, media.Width, media.Height);
            return new() { Command = command, SourceMetadata = media, Reason = "Codec, backend et qualité native imposés.",
                EstimatedSeconds = performance.Estimate(e, media, MediaType.Video, command.Width, command.Height, caps.Fingerprint) };
        }

        if (!caps.VideoMetrics) return Skipped(r,"VMAF v1 indisponible.");
        var duration = media.DurationMilliseconds / 1000d;
        var errors = new List<string>();
        var (width,height) = PerceptualQualityEvaluator.EvaluationSize(media);
        var model = PerceptualQualityEvaluator.Model(media);
        var sampleRequest = r with { Metadata = media with { Technical = media.Technical with { Streams = [] } } };
        double metricTime = 0;
        double Spent() => elapsedSeconds + clock.Elapsed.TotalSeconds - metricTime;

        foreach (var e in VideoCalibration.Candidates(caps.Encoders).Where(e => Compatible(e,media)))
        {
            var grid = VideoCalibration.For(e,r.Options.Preset,duration);
            var budget = grid.Budget(media);
            var search = new VideoSearch(grid);
            var tried = new HashSet<double>();
            var samples = await VideoSamples.ExtractAsync(tools,runner,r,grid,workspace,ct);
            var initial = Spent();
            double encodeTime = 0, reserve = 0;
            PreparedCompressionPlan? best = null;
            while (true)
            {
                ct.ThrowIfCancellationRequested();
                if (checkpoint != null) await checkpoint(ct);
                var native = CompressionProfileResolver.NativeSetting(e,search.Q,media);
                if (!tried.Add(native)) break;
                progress.Report(new(.06 + .24 * search.Attempts / grid.Limit,
                    $"{e.Id} · q={search.Q} · {search.Attempts+1}/{grid.Limit}") { Phase = "Search" });
                var output = Path.Combine(workspace,$"trial-{Guid.NewGuid():N}.mkv");
                var command = CompressionProfileResolver.Create(samples.Entire ? r : sampleRequest,e,native,
                    media.Width,media.Height,calibration:grid,windowFrames:samples.Entire ? 0 : samples.Width);
                long bytes;
                try
                {
                    var start = clock.Elapsed.TotalSeconds;
                    await RunAsync(command,samples.Entire ? r.SourcePath : samples.Path,output,ct);
                    encodeTime += clock.Elapsed.TotalSeconds - start;
                    bytes = await samples.UsefulBytesAsync(tools,runner,output,ct);
                }
                catch (Exception ex) when (search.Attempts == 0 && ex is InvalidOperationException or InvalidDataException or TimeoutException)
                {
                    // A valid 720p probe does not imply support at the source's resolution/depth.
                    errors.Add(e.Id + ": " + ex.Message);
                    break;
                }
                var metricStart = clock.Elapsed.TotalSeconds;
                var scores = await evaluator.ScoresAsync(samples.Path,output,workspace,model,width,height,samples.Frames,ct);
                metricTime += clock.Elapsed.TotalSeconds - metricStart;
                var measurement = VideoCalibration.Measure(scores.Where((_,i) => samples.Includes(i)));
                reserve = samples.Entire ? 0 : 1.15 * duration * encodeTime / ((search.Attempts + 1) * samples.Seconds)
                    + 1 + .02 * duration * media.AudioStreams;
                var q = search.Q;
                var more = search.Advance(bytes,measurement.Score,Spent(),initial,reserve,budget);
                if (search.Best?.Q == q)
                {
                    best = new()
                    {
                        Command = samples.Entire ? command : CompressionProfileResolver.Create(r,e,native,media.Width,media.Height,calibration:grid),
                        CandidatePath = samples.Entire ? output : null, IsAutomatic = true, SourceMetadata = media,
                        QualityReport = new()
                        {
                            Passed = true, Score = measurement.Score, Percentile10 = measurement.P10,
                            Sampled = !samples.Entire, Version = model, Metric = "VMAF",
                            MinimumWindowScore = Enumerable.Range(0,samples.Count).Min(i =>
                                scores.Skip(i*samples.Width + samples.Left).Take(samples.Useful).Average()),
                            Details = $"M={measurement.Mean:F2} · P10={measurement.P10:F2} · cible {grid.Target} · {samples.Count} extrait(s)"
                        }
                    };
                }
                if (!more) break;
            }
            if (search.Attempts == 0) continue;
            if (best == null) return Skipped(r,$"{e.Id} : cible {grid.Target} non atteinte en {search.Attempts} essai(s).");
            var estimate = VideoCalibration.EstimateBytes(search.Best!.Bytes,samples.UsefulSeconds,duration,media.AudioStreams);
            if (!samples.Entire && estimate >= new FileInfo(r.SourcePath).Length)
                return Skipped(r,"La taille estimée atteint ou dépasse la taille source.");
            return best with
            {
                EstimatedSeconds = clock.Elapsed.TotalSeconds + elapsedSeconds + reserve,
                Reason = $"{e.Id} · {search.Attempts} essai(s) · VMAF {best.QualityReport!.Score:F2}/{grid.Target} · budget {budget:F1} s"
            };
        }
        return Skipped(r,"Aucun encodeur compatible. " + string.Join(" ; ",errors));
    }
    private static bool Compatible(EncoderDescriptor encoder, MediaMetadata media)
    {
        try { _ = CompressionProfileResolver.SelectPixelFormat(encoder, media); return true; }
        catch (NotSupportedException) { return false; }
    }
    private Task<string> RunAsync(CompressionPlan plan, string input, string output, CancellationToken ct) => runner.CheckedAsync(tools.PathFor(plan.Tool), CompressionProfileResolver.Bind(plan, input, output).Arguments, ct);
    private static PreparedCompressionPlan Skipped(EncodingRequest request, string reason) => new() { Command = CompressionProfileResolver.Skip(reason), SourceMetadata = request.Metadata, IsAutomatic = CompressionCodecs.Normalize(request.MediaType == MediaType.Image ? request.Options.ImageCodec : request.Options.VideoCodec) == "auto", Reason = reason };
}
