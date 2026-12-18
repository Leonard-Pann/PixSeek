namespace PixSeek.Core;

public enum PhotoCodec { Jxl, Avif, Heif }
public readonly record struct PhotoRectangle(int X, int Y, int Width, int Height);
public sealed record PhotoRegion(PhotoRectangle Encoded, PhotoRectangle Evaluated);

/// <summary>The search uses the same score as selection. Regional estimates are checked again on the whole image.</summary>
public sealed record PhotoCompressionSettings(PhotoCodec Codec, CompressionPreset Mode, double Initial, double Step,
    int MaxAttempts, TimeSpan Budget, string Chroma, double WholeSearchScore, double RegionSearchScore,
    double RegionSelectionScore, double WholeFinalScore, double RegionFinalScore, double MinimumGain, long MinimumBytes);

public static class PhotoCompressionPolicy
{
    public const string Version = "photo-regions-v2";
    public const int RegionSize = 384, EvaluationSize = 320;
    public const double SearchBudgetFraction = .8, MinimumDistance = .05, MaximumDistance = 8, DistanceTolerance = .05;
    public static CompressionPreset ModeForQuality(double quality) => quality >= 82.5 ? CompressionPreset.PerceptualLossless
        : quality >= 50 ? CompressionPreset.Quality : CompressionPreset.BestCompression;

    public static PhotoCompressionSettings Settings(PhotoCodec codec, CompressionPreset mode)
    {
        var index = (int)mode;
        if (index is < 0 or > 2) throw new ArgumentOutOfRangeException(nameof(mode));
        ReadOnlySpan<double> initial = codec switch
        {
            PhotoCodec.Jxl => [1, 2, 3], PhotoCodec.Avif => [85, 70, 60], PhotoCodec.Heif => [65, 50, 45],
            _ => throw new ArgumentOutOfRangeException(nameof(codec))
        };
        ReadOnlySpan<double> budgets = codec switch
        {
            PhotoCodec.Jxl => [18, 18, 20], PhotoCodec.Avif => [18, 13.5, 9], _ => [9, 9, 18]
        };
        var (whole, region, final) = index switch { 0 => (88, 84, 83), 1 => (79, 74, 73), _ => (67, 62, 61) };
        // A stronger mode must not lose a valid saving simply because the input is small.
        return new(codec, mode, initial[index], codec == PhotoCodec.Jxl ? 1.5 : 8, index == 2 ? 5 : 4,
            TimeSpan.FromSeconds(budgets[index]), index == 0 ? "444" : "420",
            whole, region, region, whole, final, .05, 4 * 1024);
    }

    public static int RegionCount(int width, int height)
    {
        if (width <= 0 || height <= 0) throw new ArgumentOutOfRangeException(nameof(width));
        var pixels = (long)width * height;
        return pixels switch { <= 1_000_000 => 1, <= 3_000_000 => 2, <= 6_000_000 => 4, <= 9_000_000 => 6,
            _ => checked((int)Math.Floor(1 + Math.Pow(pixels / 1_000_000d, .83))) };
    }

    public static IReadOnlyList<PhotoRegion> Regions(int width, int height)
    {
        var count = RegionCount(width, height);
        if (count == 1) return [new(new(0, 0, width, height), new(0, 0, width, height))];
        var blocks = new List<PhotoRectangle>(count);
        if (count is 2 or 4 or 6)
        {
            var major = count == 6 ? 3 : 2;
            var minor = count == 2 ? 1 : 2;
            var nx = width >= height ? major : minor;
            var ny = width >= height ? minor : major;
            for (var y = 0; y < ny; y++)
                for (var x = 0; x < nx; x++)
                {
                    var left = (int)((long)x * width / nx); var top = (int)((long)y * height / ny);
                    blocks.Add(new(left, top, (int)((long)(x + 1) * width / nx) - left, (int)((long)(y + 1) * height / ny) - top));
                }
        }
        else Split(new(0, 0, width, height), count);
        return blocks.Select(b =>
        {
            var w = Math.Min(RegionSize, b.Width); var h = Math.Min(RegionSize, b.Height);
            var ew = Math.Min(EvaluationSize, w); var eh = Math.Min(EvaluationSize, h);
            return new PhotoRegion(new(b.X + (b.Width - w) / 2, b.Y + (b.Height - h) / 2, w, h),
                new((w - ew) / 2, (h - eh) / 2, ew, eh));
        }).ToArray();

        void Split(PhotoRectangle b, int n)
        {
            if (n == 1) { blocks.Add(b); return; }
            var a = n / 2;
            if (b.Width >= b.Height)
            {
                var cut = Math.Clamp((int)Math.Round(b.Width * (double)a / n), 1, b.Width - 1);
                Split(b with { Width = cut }, a); Split(b with { X = b.X + cut, Width = b.Width - cut }, n - a);
            }
            else
            {
                var cut = Math.Clamp((int)Math.Round(b.Height * (double)a / n), 1, b.Height - 1);
                Split(b with { Height = cut }, a); Split(b with { Y = b.Y + cut, Height = b.Height - cut }, n - a);
            }
        }
    }

    public static bool EnoughGain(long original, long encoded, PhotoCompressionSettings settings) => original > 0 && encoded > 0 &&
        original - encoded >= settings.MinimumBytes && (original - encoded) / (double)original >= settings.MinimumGain;
}

/// <summary>Retains the best passing and failing bounds across consecutive bisections.</summary>
public sealed class PhotoParameterSearch(PhotoCompressionSettings settings)
{
    public double? Passing { get; private set; }
    public double? Failing { get; private set; }
    public (double? Next, string? Stop) Observe(double value, bool passes)
    {
        double next;
        if (settings.Codec == PhotoCodec.Jxl)
        {
            if (passes) Passing = Math.Max(Passing ?? value, value);
            else Failing = Math.Min(Failing ?? value, value);
            next = Passing is { } ok && Failing is { } ko ? Math.Sqrt(ok * ko)
                : passes ? Math.Min(PhotoCompressionPolicy.MaximumDistance, value * settings.Step)
                : Math.Max(PhotoCompressionPolicy.MinimumDistance, value / settings.Step);
            if (Math.Abs(1 - next / value) <= PhotoCompressionPolicy.DistanceTolerance)
                return (null, Passing != null ? "converged" : "parameter_limit");
        }
        else
        {
            if (passes) Passing = Math.Min(Passing ?? value, value);
            else Failing = Math.Max(Failing ?? value, value);
            if (Passing is { } ok && Failing is { } ko)
            {
                if (ok - ko <= 1) return (null, "converged");
                next = Math.Ceiling((ok + ko) * .5);
            }
            else next = passes ? Math.Max(1, value - settings.Step) : Math.Min(settings.Codec == PhotoCodec.Avif ? 99 : 100, value + settings.Step);
            if (next == value) return (null, passes ? "converged" : "parameter_limit");
        }
        return (next, null);
    }
}

public sealed record PhotoSourceInfo(int Width, int Height, long Bytes, bool IsJpeg, string? UnsupportedReason = null);
public sealed record PhotoEncodedCandidate(string Path, PhotoCodec Codec, double Parameter, double Score, long Bytes,
    bool TechnicalValidationPassed, bool ReversibleJpeg = false, string? ValidationIssue = null);
public sealed record PhotoTrialResult(double Score, PhotoEncodedCandidate? Candidate = null);
public sealed record PhotoSearchTrial(double Parameter, double Score, TimeSpan Elapsed);
public sealed record PhotoSearchProgress(int Attempt, int Maximum, TimeSpan Elapsed, TimeSpan Budget, bool Final = false);
public sealed record PhotoCompressionOutcome(PhotoEncodedCandidate? Candidate, PhotoCodec? PrimaryCodec,
    IReadOnlyList<PhotoSearchTrial> Trials, int RegionCount, string StopReason, TimeSpan Elapsed, IReadOnlyList<string> Issues);

public interface IPhotoCompressionBackend
{
    Task<IPhotoCompressionSession> OpenAsync(string source, string workspace, CancellationToken ct);
}

/// <summary>Platform adapters cache the decoded reference/regions and own transient buffers, never the source file.</summary>
public interface IPhotoCompressionSession : IAsyncDisposable
{
    PhotoSourceInfo Source { get; }
    IReadOnlyList<PhotoCodec> AvailableCodecs { get; }
    Task PrepareRegionsAsync(IReadOnlyList<PhotoRegion> regions, CancellationToken ct);
    Task<PhotoTrialResult> EncodeAndMeasureAsync(PhotoCompressionSettings settings, double parameter,
        bool regions, bool reversibleJpeg, CancellationToken ct);
}

/// <summary>Shared Windows/Linux/Android policy. Budgets are soft and an atomic trial always finishes.</summary>
public sealed class PhotoCompressionEngine(TimeProvider? timeProvider = null)
{
    private readonly TimeProvider time = timeProvider ?? TimeProvider.System;
    public async Task<PhotoCompressionOutcome> CompressAsync(IPhotoCompressionBackend backend, string source, string workspace,
        CompressionPreset mode, IProgress<PhotoSearchProgress>? progress, CancellationToken ct,
        Func<CancellationToken, Task>? checkpoint = null)
    {
        var start = time.GetTimestamp();
        TimeSpan Elapsed() => time.GetElapsedTime(start);
        await using var session = await backend.OpenAsync(source, workspace, ct).ConfigureAwait(false);
        var issues = new List<string>();
        var trials = new List<PhotoSearchTrial>();
        if (session.Source.UnsupportedReason is { } unsupported) return new(null, null, trials, 0, unsupported, Elapsed(), issues);
        PhotoCodec? codec = null;
        var available = session.AvailableCodecs;
        for (var i = 0; i < available.Count; i++)
        {
            var candidate = available[i];
            if (candidate is >= PhotoCodec.Jxl and <= PhotoCodec.Heif && (codec == null || candidate < codec.Value)) codec = candidate;
        }
        if (codec == null) throw new NotSupportedException("Aucun encodeur compatible n'a été trouvé.");
        var settings = PhotoCompressionPolicy.Settings(codec.Value, mode);
        var regions = PhotoCompressionPolicy.Regions(session.Source.Width, session.Source.Height);
        var sampled = regions.Count > 1;
        await session.PrepareRegionsAsync(regions, ct).ConfigureAwait(false);
        var candidates = new List<PhotoEncodedCandidate>();
        var threshold = sampled ? settings.RegionFinalScore : settings.WholeFinalScore;
        var search = new PhotoParameterSearch(settings);
        var value = settings.Initial;
        var reason = "max_attempts";
        for (var i = 0; i < settings.MaxAttempts; i++)
        {
            await Checkpoint().ConfigureAwait(false);
            if (sampled && i > 0 && Elapsed() >= settings.Budget * PhotoCompressionPolicy.SearchBudgetFraction) { reason = "region_time_budget"; break; }
            progress?.Report(new(i + 1, settings.MaxAttempts, Elapsed(), settings.Budget));
            try
            {
                var trial = await session.EncodeAndMeasureAsync(settings, value, sampled, false, ct).ConfigureAwait(false);
                if (!double.IsFinite(trial.Score)) throw new InvalidDataException("SSIMULACRA2 n'a pas produit un score fini.");
                trials.Add(new(value, trial.Score, Elapsed()));
                if (trial.Candidate is { } candidate) AddCandidate(candidate);
                var (next, stop) = search.Observe(value, trial.Score >= (sampled ? settings.RegionSearchScore : settings.WholeSearchScore));
                if (stop != null) { reason = stop; break; }
                value = next!.Value;
            }
            catch (Exception e) when (Recoverable(e)) { issues.Add(e.Message); reason = "trial_error"; break; }
        }
        if (sampled)
        {
            var eligible = trials.Where(t => t.Score >= settings.RegionSelectionScore)
                .OrderBy(t => codec == PhotoCodec.Jxl ? -t.Parameter : t.Parameter).Take(2);
            foreach (var trial in eligible)
            {
                await Checkpoint().ConfigureAwait(false);
                progress?.Report(new(trials.Count, settings.MaxAttempts, Elapsed(), settings.Budget, true));
                try
                {
                    var full = await session.EncodeAndMeasureAsync(settings, trial.Parameter, false, false, ct).ConfigureAwait(false);
                    if (full.Candidate is { } candidate) AddCandidate(candidate);
                    // A region may be more forgiving than the full frame. Retry once
                    // with the next passing setting, only for a quality miss.
                    if (full.Score >= threshold || full.Candidate is { TechnicalValidationPassed: false }) break;
                }
                catch (Exception e) when (Recoverable(e)) { issues.Add(e.Message); break; }
            }
        }
        // Evaluate this independent candidate after the search so it never consumes
        // the regional search budget. Every preset can benefit from exact JPEG reconstruction.
        if (session.Source.IsJpeg && codec == PhotoCodec.Jxl)
        {
            await Checkpoint().ConfigureAwait(false);
            try
            {
                var lossless = await session.EncodeAndMeasureAsync(settings, 0, false, true, ct).ConfigureAwait(false);
                if (lossless.Candidate is { } candidate) AddCandidate(candidate);
            }
            catch (Exception e) when (Recoverable(e)) { issues.Add("JPEG→JXL : " + e.Message); }
        }
        ct.ThrowIfCancellationRequested();
        var chosen = candidates.Where(c => c.TechnicalValidationPassed && double.IsFinite(c.Score) && c.Score >= threshold &&
            PhotoCompressionPolicy.EnoughGain(session.Source.Bytes, c.Bytes, settings)).MinBy(c => c.Bytes);
        if (chosen == null && issues.Count == 0)
        {
            var best = candidates.Where(c => c.TechnicalValidationPassed && c.Score >= threshold).MinBy(c => c.Bytes);
            if (best != null)
                issues.Add($"Gain insuffisant ({session.Source.Bytes - best.Bytes} octets sur {session.Source.Bytes}, minimum {settings.MinimumGain:P0} et {settings.MinimumBytes} octets).");
            else if (candidates.Count > 0)
                issues.Add($"SSIMULACRA2 de l'image entière insuffisant (maximum {candidates.Max(c => c.Score):0.##}, minimum {threshold}).");
            else if (trials.Count > 0)
                issues.Add($"SSIMULACRA2 des régions insuffisant (maximum {trials.Max(t => t.Score):0.##}, minimum {settings.RegionSelectionScore}).");
        }
        return new(chosen, codec, trials, regions.Count, reason, Elapsed(), issues.Distinct().ToArray());

        void AddCandidate(PhotoEncodedCandidate candidate)
        {
            candidates.Add(candidate);
            if (!candidate.TechnicalValidationPassed && candidate.ValidationIssue is { } issue) issues.Add(issue);
        }
        async Task Checkpoint() { ct.ThrowIfCancellationRequested(); if (checkpoint != null) await checkpoint(ct).ConfigureAwait(false); }
    }
    private static bool Recoverable(Exception e) => e is IOException or InvalidDataException or InvalidOperationException or NotSupportedException or TimeoutException;
}
