using PixSeek.Core;
using PixSeek.Media;
using Xunit;

namespace PixSeek.Tests;

public sealed class AdaptiveCompressionPolicyTests
{
    [Theory]
    [InlineData(CompressionPreset.PerceptualLossless, 90, 91, 5)]
    [InlineData(CompressionPreset.Quality, 65, 86, 10)]
    [InlineData(CompressionPreset.BestCompression, 35, 82, 15)]
    public void Presets_SelectPhotoModeAndVideoTargets(CompressionPreset preset, double quality, int target, int gain)
    {
        Assert.Equal(quality, AdaptiveCompressionPolicy.PresetQuality(preset));
        Assert.Equal(preset, PhotoCompressionPolicy.ModeForQuality(quality));
        var grid = VideoCalibration.For(new() { Id = "av1_nvenc", CodecId = "av1" }, preset, 30);
        Assert.Equal(target,grid.Target);
        Assert.True(VideoCalibration.EnoughGain(preset,100,100-gain));
        Assert.False(VideoCalibration.EnoughGain(preset,100,101-gain));
    }

    [Fact]
    public void MediaCodec_QualityAndBitrateDecreaseWithQWithinComponentLimits()
    {
        var source = new MediaMetadata(1920,1080,30000,"h264") { Technical = new() { AverageFrameRate = "30/1" } };
        var cq = new EncoderDescriptor { Id = "av1_mediacodec", CodecId = "av1", RateControl = "cq", NativeMin = 1, NativeMax = 100 };
        var vbr = cq with { RateControl = "vbr", NativeMin = 100000, NativeMax = 10000000 };
        Assert.Equal(100,CompressionProfileResolver.NativeSetting(cq,0,source));
        Assert.Equal(1,CompressionProfileResolver.NativeSetting(cq,63,source));
        Assert.Equal(4976640,CompressionProfileResolver.NativeSetting(vbr,38,source));
        Assert.Equal(2488320,CompressionProfileResolver.NativeSetting(vbr,44,source));
        Assert.Equal(10000000,CompressionProfileResolver.NativeSetting(vbr,4,source));
    }

    [Fact]
    public void Recovery_IgnoresActiveJobsAndUnknownFiles()
    {
        var root = Directory.CreateTempSubdirectory("video-recovery-");
        try
        {
            var name = ".pixseek-compression-" + Guid.NewGuid().ToString("N");
            var workspace = root.CreateSubdirectory(name);
            var marker = Path.Combine(root.CreateSubdirectory("video-work").FullName, name);
            File.WriteAllText(marker, workspace.FullName);
            var trial = Path.Combine(workspace.FullName, $"trial-{Guid.NewGuid():N}.mkv");
            var other = Path.Combine(workspace.FullName, "private.mkv");
            File.WriteAllText(trial,"trial");
            File.WriteAllText(other,"user");
            using (File.Open(marker, FileMode.Open, FileAccess.Read, FileShare.None))
                VideoWorkspace.Recover(root.FullName);
            Assert.True(File.Exists(trial));
            VideoWorkspace.Recover(root.FullName);
            Assert.False(File.Exists(trial));
            Assert.Equal("user",File.ReadAllText(other));
            File.Delete(other);
            VideoWorkspace.Recover(root.FullName);
            Assert.False(Directory.Exists(workspace.FullName));
            Assert.False(File.Exists(marker));
        }
        finally { root.Delete(true); }
    }

    [Fact]
    public void PixelBudgetAndSampling()
    {
        var av1 = new EncoderDescriptor { Id = "av1_nvenc", CodecId = "av1" };
        var grid = VideoCalibration.For(av1,CompressionPreset.Quality,40);
        var media = new MediaMetadata(1920,1080,40000,"h264") { Technical = new() { AverageFrameRate = "30/1" } };
        Assert.Equal(25,grid.Budget(media));
        Assert.Equal(85,grid.Budget(media with { Width=3840, Height=2160 }));
        Assert.Equal((6,1d,38,5,4,"p5"),(grid.Count,grid.Length,grid.Initial,grid.Step,grid.Limit,grid.Preset));
        Assert.Equal(1,VideoCalibration.For(av1,CompressionPreset.Quality,3).Count);
        Assert.Contains("_hfr_1d5h_2160",PerceptualQualityEvaluator.Model(media with {Width=3840,Height=2160,Technical=new(){ FrameRate="60000/1001" }}));
        Assert.Equal(520000,VideoCalibration.EstimateBytes(4000,4,40,1));
    }

    [Fact]
    public void FixedStepStopsOnBracketBudgetMarginAndNegligibleGain()
    {
        var grid = VideoCalibration.For(new(){Id="av1_nvenc",CodecId="av1"},CompressionPreset.Quality,40);
        var search = new VideoSearch(grid);
        Assert.True(search.Advance(100,84,1,0,1,10));
        Assert.Equal(33,search.Q);
        Assert.False(search.Advance(110,90,2,0,1,10));
        Assert.Equal(33,search.Best!.Q);
        search = new(grid);
        Assert.False(search.Advance(110,85.999,1,0,9,10));
        Assert.Null(search.Best);
        Assert.False(new VideoSearch(grid).Advance(100,86.5,1,0,1,10));
        search = new(grid);
        Assert.True(search.Advance(1000,90,1,0,1,10));
        Assert.False(search.Advance(991,88,2,0,1,10));
        Assert.Equal(43,search.Best!.Q);
    }

    [Fact]
    public void HardwareWinsBeforeSoftwareEvenForVp9()
    {
        EncoderDescriptor Make(string id,string codec,bool hardware=true) => new(){Id=id,CodecId=codec,Hardware=hardware,Available=true};
        var ordered=VideoCalibration.Candidates([Make("libvpx-vp9","vp9",false),Make("vp9_qsv","vp9"),Make("hevc_amf","hevc"),
            Make("libx265","hevc",false),Make("av1_nvenc","av1"),Make("av1_qsv","av1") with { Available=false }]);
        Assert.Equal(new[]{"av1_nvenc","hevc_amf","vp9_qsv","libx265","libvpx-vp9"},ordered.Select(e=>e.Id));
    }

    [Theory]
    [InlineData(1920, 1080, "1:1", 1920, 1080)]
    [InlineData(1080, 1920, "1:1", 1080, 1920)]
    [InlineData(3840, 2160, "1:1", 3840, 2160)]
    [InlineData(720, 576, "16:15", 1440, 1080)]
    public void EvaluationCanvas_PreservesDisplayAspectRatio(int width, int height, string sar, int expectedWidth, int expectedHeight)
    {
        var media = new MediaMetadata(width, height, 10_000, "h264") { Technical = new() { SampleAspectRatio = sar } };
        Assert.Equal((expectedWidth, expectedHeight), PerceptualQualityEvaluator.EvaluationSize(media));
    }

    [Fact]
    public void CandidateSelection_PrefersFeasibleSize_ThenSpeedWithinTwoPercent()
    {
        var smallest = Candidate("smallest", 1000, 8);
        var nearTie = Candidate("near-tie", 1020, 3);
        var tooLarge = Candidate("too-large", 1021, 1);
        var overBudget = Candidate("over-budget", 500, 30);
        Assert.Same(nearTie, CompressionCandidateSelection.Select([overBudget, tooLarge, smallest, nearTie], 10));
        Assert.Same(smallest, CompressionCandidateSelection.Select([tooLarge, smallest], 10));
        Assert.Same(smallest, CompressionCandidateSelection.Select([Candidate("same-time", 1010, 8), smallest], 10));
    }

    [Fact]
    public void CandidateSelection_SoftBudgetUsesFastestValidCandidate_AndRejectsFailedQuality()
    {
        var failed = Candidate("failed", 1, 1, passed: false);
        var skipped = Candidate("skipped", 1, 1, skipped: true);
        var fast = Candidate("fast", 2000, 11);
        var slow = Candidate("slow-small", 1000, 20);
        Assert.Same(fast, CompressionCandidateSelection.Select([failed, skipped, slow, fast], 10));
        Assert.Null(CompressionCandidateSelection.Select([failed, skipped], 10));
        Assert.Null(CompressionCandidateSelection.Select([], 10));
    }

    [Fact]
    public void AutomaticCandidateWithoutMeasurement_IsRejected_WhileManualCandidateDoesNotRequireMetric()
    {
        var unmeasured = Candidate("unmeasured", 1, 1) with { Plan = new() { IsAutomatic = true } };
        var measured = Candidate("measured", 1000, 2);
        Assert.Same(measured, CompressionCandidateSelection.Select([unmeasured, measured], 10));
        var manual = Candidate("manual", 1000, 2) with { Plan = new() { IsAutomatic = false } };
        Assert.Same(manual, CompressionCandidateSelection.Select([manual], 10));
    }

    [Theory]
    [InlineData("libx264", "h264", "crf", "-crf", 18)]
    [InlineData("libx265", "hevc", "crf", "-crf", 22)]
    [InlineData("libsvtav1", "av1", "crf", "-crf", 28)]
    [InlineData("libvpx-vp9", "vp9", "crf", "-crf", 31)]
    [InlineData("av1_nvenc", "av1", "cq", "-cq", 25)]
    [InlineData("hevc_qsv", "hevc", "icq", "-global_quality", 23)]
    [InlineData("h264_amf", "h264", "cqp", "-qp_p", 24)]
    [InlineData("hevc_vaapi", "hevc", "cqp", "-qp", 24)]
    [InlineData("av1_vaapi", "av1", "cqp", "-global_quality", 112)]
    [InlineData("hevc_videotoolbox", "hevc", "quality", "-q:v", 65)]
    public void NativeBackendControls_AreNotInterpretedAsOneUniversalCrf(string id, string codec, string rateControl, string argument, double quality)
    {
        var encoder = new EncoderDescriptor { Id = id, CodecId = codec, RateControl = rateControl, Maximum = 255 };
        foreach (var args in new[] { CompressionProfileResolver.VideoQualityArguments(encoder, quality), EncoderCapabilityService.QualityArguments(encoder, quality) })
        {
            Assert.Equal(quality.ToString(System.Globalization.CultureInfo.InvariantCulture), ArgumentValue(args, argument));
            if (argument != "-crf") Assert.DoesNotContain("-crf", args);
            if (id.EndsWith("_videotoolbox", StringComparison.Ordinal)) Assert.Equal("0", ArgumentValue(args, "-allow_sw"));
        }
    }

    [Fact]
    public void PixelFormatSelection_PreservesDepthAndChroma_OrRefusesTheBackend()
    {
        var source = new MediaMetadata(1920, 1080, 10_000, "h264")
        { Technical = new() { PixelFormat = "yuv444p10le", BitDepth = 10, ChromaSubsampling = "444" } };
        var exact = new EncoderDescriptor { Id = "test", PixelFormats = ["yuv420p", "yuv444p10le"] };
        Assert.Equal("yuv444p10le", CompressionProfileResolver.SelectPixelFormat(exact, source));
        Assert.Throws<NotSupportedException>(() => CompressionProfileResolver.SelectPixelFormat(exact with { PixelFormats = ["yuv420p10le"] }, source));
        var tenBit420 = source with { Technical = source.Technical with { PixelFormat = "yuv420p10le", ChromaSubsampling = "420" } };
        Assert.Throws<NotSupportedException>(() => CompressionProfileResolver.SelectPixelFormat(exact with { PixelFormats = ["nv12"] }, tenBit420));
        Assert.Equal("p010le", CompressionProfileResolver.SelectPixelFormat(exact with { PixelFormats = ["nv12", "p010le"] }, tenBit420));
    }

    [Theory]
    [InlineData(12, "yuv444p12le", "444", "yuv444p10le")]
    [InlineData(16, "yuv420p16le", "420", "p010le")]
    public void PixelFormatSelection_NeverSilentlyReducesTwelveOrSixteenBitSources(int depth, string input, string chroma, string supported)
    {
        var source = new MediaMetadata(1920, 1080, 10_000, "hevc")
        { Technical = new() { PixelFormat = input, BitDepth = depth, ChromaSubsampling = chroma } };
        var encoder = new EncoderDescriptor { Id = "insufficient-depth", PixelFormats = [supported] };
        Assert.Throws<NotSupportedException>(() => CompressionProfileResolver.SelectPixelFormat(encoder, source));
    }

    [Fact]
    public void GlobalVmafWeightsFramesAndUsesNearestRankP10()
    {
        var frames=Enumerable.Repeat(100d,19).Append(80d);
        Assert.Equal((99d,100d,99.25d),VideoCalibration.Measure(frames));
        Assert.Equal((98d,80d,93.5d),VideoCalibration.Measure(Enumerable.Repeat(100d,9).Append(80d)));
        Assert.Throws<InvalidDataException>(()=>VideoCalibration.Measure([]));
        Assert.Throws<InvalidDataException>(()=>VideoCalibration.Measure([double.NaN]));
    }

    private static CompressionCandidate Candidate(string id, long bytes, double seconds, bool passed = true, bool skipped = false) => new(new()
    {
        IsAutomatic = true,
        Command = skipped ? CompressionProfileResolver.Skip("not supported") : new(".mkv", "ffmpeg", [], false, false) { EncoderId = id },
        QualityReport = new() { Passed = passed, Score = passed ? 98 : 0 }
    }, bytes, seconds);

    private static string ArgumentValue(IReadOnlyList<string> arguments, string name)
    {
        var index = arguments.ToList().IndexOf(name);
        Assert.InRange(index, 0, arguments.Count - 2);
        return arguments[index + 1];
    }
}
