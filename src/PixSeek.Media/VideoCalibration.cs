using PixSeek.Core;

namespace PixSeek.Media;

/// <summary>One-factor estimates in docs/ALGO_COMPRESSION_VIDEO_CALIBRATION_HYPERPARAMETRES.md.
/// Ties retain the reference. Unmeasured hardware starts with its codec's grid.</summary>
public sealed record VideoCalibration(int Target, int MinimumGain, int Initial, int Step, int Lower,
    int Upper, int Limit, double FixedSeconds, double Slope, int Count, double Length, string Preset, int Tiles)
{
    public const string Version = "video-global-p10-v1";
    public static double Fps(MediaMetadata media)
    {
        foreach (var value in new[] { media.Technical.AverageFrameRate, media.Technical.FrameRate })
            if (FfprobeService.Rational(value) is > 0 and <= 240 and var rate) return rate;
        throw new InvalidDataException("Cadence vidéo inconnue ou non prise en charge.");
    }

    public double Budget(MediaMetadata media) => FixedSeconds + Slope *
        (media.Width * (double)media.Height * Fps(media) * (media.DurationMilliseconds / 1000d) / 62_208_000);

    public static VideoCalibration For(EncoderDescriptor encoder, CompressionPreset mode, double seconds)
    {
        T Pick<T>(T pl, T quality, T best) => mode switch
        {
            CompressionPreset.PerceptualLossless => pl, CompressionPreset.BestCompression => best, _ => quality
        };
        var target = Pick(91,86,82);
        var gain = Gain(mode);
        var grid = encoder.Id switch
        {
            "libx265" => new VideoCalibration(target,gain,Pick(20,23,28),3,14,45,Pick(3,3,2),10,1,
                seconds <= 60 ? Pick(2,6,4) : seconds <= 300 ? Pick(6,8,6) : Pick(8,6,6),
                seconds <= 60 ? Pick(.5,.5,1) : seconds <= 300 ? .5 : 1, "superfast",0),
            _ when encoder.CodecId == "vp9" => new VideoCalibration(target,gain,Pick(30,37,37),Pick(7,4,4),
                Pick(12,8,8),Pick(55,49,49),4,Pick(5,10,10),1,
                seconds <= 60 ? Pick(4,6,6) : seconds <= 300 ? 6 : Pick(6,8,6),
                seconds <= 300 ? Pick(.5,.5,1) : 1,"realtime",Pick(1,2,2)),
            _ when encoder.CodecId == "hevc" => new VideoCalibration(target,gain,Pick(26,32,36),Pick(4,2,4),
                Pick(14,10,10),Pick(45,39,39),Pick(4,4,3),5,.5,
                seconds <= 60 ? 4 : seconds <= 300 ? 6 : Pick(8,6,6),
                seconds <= 60 ? Pick(1,1.5,1) : seconds <= 300 ? .5 : Pick(1,1,2),"p5",0),
            _ when encoder.CodecId == "av1" => new VideoCalibration(target,gain,Pick(31,38,43),Pick(5,5,3),
                Pick(14,10,10),Pick(52,46,56),Pick(5,4,4),5,.5,
                seconds <= 300 ? 6 : Pick(8,6,6),
                seconds <= 60 ? Pick(1,1,.5) : seconds <= 300 ? .5 : 1,Pick("p2","p5","p5"),0),
            _ => throw new NotSupportedException(encoder.Id)
        };
        // Unobserved bands: shorten very short samples, then grow logarithmically beyond 15 min.
        if (seconds <= 3) return grid with { Count = 1, Length = seconds };
        if (seconds <= 20) return grid with { Count = Math.Min(3, (int)(seconds / 1.75)), Length = Math.Min(1,grid.Length) };
        if (seconds > 900) return grid with { Count = Math.Min(16, grid.Count + 2 * (int)Math.Ceiling(Math.Log2(seconds / 900))) };
        return grid;
    }

    public static IEnumerable<EncoderDescriptor> Candidates(IEnumerable<EncoderDescriptor> encoders) =>
        encoders.Where(e => e.Available && e.Tool == "ffmpeg" &&
                (e.Hardware && e.CodecId is "av1" or "hevc" or "vp9" || e.Id is "libx265" or "libvpx-vp9"))
            .OrderBy(e => e.Hardware ? e.CodecId switch { "av1" => 0, "hevc" => 1, _ => 2 }
                : e.Id == "libx265" ? 3 : 4);

    public static (double Mean, double P10, double Score) Measure(IEnumerable<double> frames)
    {
        var sorted = frames.Order().ToArray();
        if (sorted.Length == 0 || sorted.Any(v => !double.IsFinite(v))) throw new InvalidDataException("Mesures VMAF invalides.");
        var mean = sorted.Average();
        var p10 = sorted[(sorted.Length - 1) / 10];
        return (mean, p10, .75 * mean + .25 * p10);
    }

    public static double EstimateBytes(long bytes, double usefulSeconds, double duration, int audio) =>
        duration * (bytes / usefulSeconds + 12_000d * audio);

    public static int Gain(CompressionPreset mode) => mode switch
    {
        CompressionPreset.PerceptualLossless => 5, CompressionPreset.BestCompression => 15, _ => 10
    };
    public static bool EnoughGain(CompressionPreset mode, long source, long result) => source > 0 && result > 0 &&
        (decimal)result * 100 <= (decimal)source * (100 - Gain(mode));
}

public sealed record VideoTrial(int Q, long Bytes, double Score);
public sealed class VideoSearch(VideoCalibration grid)
{
    public VideoTrial? Best { get; private set; }
    public int Q { get; private set; } = grid.Initial;
    public int Attempts { get; private set; }
    private VideoTrial? previous;

    // A soft budget always allows one measurement. Only VMAF itself is off the clock.
    public bool Advance(long bytes, double score, double spent, double initial, double reserve, double budget)
    {
        Attempts++;
        var passed = score >= grid.Target;
        if (passed && (Best == null || bytes < Best.Bytes || bytes == Best.Bytes && score > Best.Score))
            Best = new(Q, bytes, score);
        var next = Math.Clamp(Q + (passed ? grid.Step : -grid.Step), grid.Lower, grid.Upper);
        if (Attempts >= grid.Limit || next == Q || passed && score <= grid.Target + .5 ||
            previous != null && (passed != (previous.Score >= grid.Target) ||
                passed && Q > previous.Q && bytes > previous.Bytes * .99) ||
            spent + (spent - initial) / Attempts + reserve > budget) return false;
        previous = new(Q,bytes,score);
        Q = next;
        return true;
    }
}
