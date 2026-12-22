using PixSeek.Core;

namespace PixSeek.Media;

public static class AdaptiveCompressionPolicy
{
    public const string Version = VideoCalibration.Version;
    public static double PresetQuality(CompressionPreset preset) => (int)preset switch { 0 => 90, 2 => 35, _ => 65 };
}
public sealed record AudioEncodingPlan(int InputIndex, int OutputIndex, string Codec, int? TargetBitRate, int Channels, string ChannelLayout, bool Copy, string Reason);
public sealed record PreparedCompressionPlan
{
    public CompressionPlan Command { get; init; } = new("", "", [], false, false);
    public string CodecId => Command.CodecId;
    public string EncoderId => Command.EncoderId;
    public int Width => Command.Width;
    public int Height => Command.Height;
    public double Quality => Command.NativeQuality;
    public bool IsVideoCopy => Command.IsVideoCopy;
    public bool IsAutomatic { get; init; }
    public MediaMetadata SourceMetadata { get; init; } = new(0, 0, 0, "");
    public PerceptualQualityReport? QualityReport { get; init; }
    public IReadOnlyList<AudioEncodingPlan> AudioPlans => Command.AudioPlans;
    public string? CandidatePath { get; init; }
    public string? ReferencePath { get; init; }
    public string Reason { get; init; } = "";
    public double EstimatedSeconds { get; init; }
    public string? SkipReason => Command.SkipReason;
}
public sealed record CompressionCandidate(PreparedCompressionPlan Plan, long EstimatedBytes, double EstimatedSeconds);
public static class CompressionCandidateSelection
{
    public static CompressionCandidate? Select(IReadOnlyList<CompressionCandidate> candidates, double budgetSeconds)
    {
        var valid = candidates.Where(c => c.Plan.SkipReason == null && (!c.Plan.IsAutomatic || c.Plan.QualityReport?.Passed == true)).ToArray();
        if (valid.Length == 0) return null;
        var fast = valid.Where(c => c.EstimatedSeconds <= budgetSeconds).ToArray();
        if (fast.Length == 0) return valid.OrderBy(c => c.EstimatedSeconds).ThenBy(c => c.EstimatedBytes).First();
        var smallest = fast.Min(c => c.EstimatedBytes);
        return fast.Where(c => c.EstimatedBytes <= smallest * 1.02).OrderBy(c => c.EstimatedSeconds).ThenBy(c => c.EstimatedBytes).First();
    }
}
