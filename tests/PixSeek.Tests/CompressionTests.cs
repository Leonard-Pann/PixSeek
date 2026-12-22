using PixSeek.Core;
using PixSeek.Media;
using Xunit;

namespace PixSeek.Tests;
public sealed class CompressionTests(TestEnvironment e) : IClassFixture<TestEnvironment>
{
    [Fact]
    public async Task SameStem_ReencodesBothImages_WithNumberedNames_AndReservesOriginalNames()
    {
        var input = Path.Combine(e.Work, "collisions", "input"); var output = Path.Combine(e.Work, "collisions", "output");
        Directory.CreateDirectory(input);
        foreach (var ext in new[] { ".bmp", ".jpg" })
            await e.Images.RunAsync(["-size", "120x80", "gradient:navy-orange", Path.Combine(input, "image" + ext)]);
        await File.WriteAllTextAsync(Path.Combine(input, "image.jxl"), "Undecodable original to copy");
        await File.WriteAllTextAsync(Path.Combine(input, "image (2).jxl"), "Another original to copy");
        var service = new MediaCompressionService(e.Db, e.Encoder);
        using var control = new JobControl();
        var report = await service.RunAsync(input, new() { ImageCodec = "jxl", ImageNativeQuality = 0, KeepOnlySmaller = false }, control,
            new ImmediateProgress<WorkProgress>(_ => { }), destinationDirectory: output);
        Assert.True(report.IsComplete, report.CompletionIssue);
        Assert.Equal(2, report.ConvertedCount); Assert.Equal(2, report.CopiedCount);
        Assert.Equal(new[] { "image (3).jxl", "image (4).jxl" }, report.Items.Where(i => i.Status == "Converti").Select(i => Path.GetFileName(i.DestinationPath)).Order().ToArray());
        Assert.Equal("Undecodable original to copy", await File.ReadAllTextAsync(Path.Combine(output, "image.jxl")));
        Assert.Equal("Another original to copy", await File.ReadAllTextAsync(Path.Combine(output, "image (2).jxl")));
        Assert.Equal(4, Directory.GetFiles(output).Length);
        foreach (var item in report.Items) Assert.True(await OriginalMediaExporter.IsVerifiedAsync(item));
    }

    [Theory]
    [InlineData(CompressionPreset.PerceptualLossless)]
    [InlineData(CompressionPreset.Quality)]
    [InlineData(CompressionPreset.BestCompression)]
    public async Task EveryPreset_ExportsCompleteMixedFolder_WithRealNativeTools(CompressionPreset preset)
    {
        var input = Path.Combine(e.Work, preset.ToString(), "input"); var output = Path.Combine(e.Work, preset.ToString(), "output");
        Directory.CreateDirectory(Path.Combine(input, "nested"));
        foreach (var ext in new[] { ".bmp", ".png", ".jpg" })
            await e.Images.RunAsync(["-size", "160x120", "gradient:navy-orange", Path.Combine(input, "image" + ext)]);
        await File.WriteAllTextAsync(Path.Combine(input, "image.jxl"), "Corrupt source is still valuable");
        await File.WriteAllTextAsync(Path.Combine(input, "image.xmp"), "Metadata sidecar");
        await File.WriteAllTextAsync(Path.Combine(input, "nested", "unknown.media"), "Unknown camera format");
        await e.Runner.CheckedAsync(e.Tools.PathFor("ffmpeg"), ["-nostdin", "-v", "error", "-f", "lavfi", "-i", "testsrc2=size=128x96:rate=4", "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000", "-t", "1", "-c:v", "libx264", "-threads", "2", "-c:a", "aac", Path.Combine(input, "nested", "video.mp4")]);
        var sources = Directory.GetFiles(input, "*", SearchOption.AllDirectories);
        var hashes = new Dictionary<string, string>();
        foreach (var file in sources) hashes[file] = await OriginalMediaExporter.HashAsync(file);
        var service = new MediaCompressionService(e.Db, e.Encoder);
        using var control = new JobControl(); var quality = AdaptiveCompressionPolicy.PresetQuality(preset);
        var report = await service.RunAsync(input, new() { Preset = preset, ImageAutoQuality = quality, VideoAutoQuality = quality }, control,
            new ImmediateProgress<WorkProgress>(_ => { }), destinationDirectory: output);
        Assert.True(report.IsComplete, report.CompletionIssue);
        Assert.Equal(sources.Length, report.Items.Count);
        Assert.Equal(sources.Length, report.ConvertedCount + report.CopiedCount);
        Assert.Equal(sources.Length, report.Items.Select(i => i.DestinationPath).Distinct().Count());
        Assert.Equal(sources.Length, Directory.GetFiles(output, "*", SearchOption.AllDirectories).Length);
        Assert.True(report.ConvertedCount > 0, "At least the BMP must exercise actual compression.");
        Assert.Equal(report.Items.Where(i => i.Status == "Converti").Sum(i => i.OriginalBytes - i.OutputBytes), report.SavedBytes);
        foreach (var item in report.Items)
        {
            Assert.Null(item.Error); Assert.True(await OriginalMediaExporter.IsVerifiedAsync(item));
            Assert.Equal(hashes[item.SourcePath], await OriginalMediaExporter.HashAsync(item.SourcePath));
            if (item.Status == "Copié") Assert.Equal(hashes[item.SourcePath], await OriginalMediaExporter.HashAsync(item.DestinationPath!));
        }
    }

    [Fact]
    public async Task InvalidatedConversion_IsReplacedWithOriginal_AndSavingsAreRecomputed()
    {
        var input = Path.Combine(e.Work, "repair-conversion", "input"); var output = Path.Combine(e.Work, "repair-conversion", "output");
        Directory.CreateDirectory(input);
        await e.Images.RunAsync(["-size", "120x80", "gradient:navy-orange", Path.Combine(input, "a.bmp")]);
        await File.WriteAllTextAsync(Path.Combine(input, "b.jpg"), "Corrupt source");
        var service = new MediaCompressionService(e.Db, e.Encoder);
        using var control = new JobControl(); var deleted = false;
        var report = await service.RunAsync(input, new() { ImageCodec = "jxl", ImageNativeQuality = 0, KeepOnlySmaller = false }, control,
            new ImmediateProgress<WorkProgress>(p =>
            {
                if (p.Completed == 1 && !deleted) { Assert.True(File.Exists(Path.Combine(output, "a.jxl"))); File.Delete(Path.Combine(output, "a.jxl")); deleted = true; }
            }), destinationDirectory: output);
        Assert.True(deleted); Assert.True(report.IsComplete, report.CompletionIssue);
        Assert.Equal(0, report.ConvertedCount); Assert.Equal(2, report.CopiedCount); Assert.Equal(0, report.SavedBytes);
        Assert.Equal(await File.ReadAllBytesAsync(Path.Combine(input, "a.bmp")), await File.ReadAllBytesAsync(Path.Combine(output, "a.bmp")));
        await using var c = await e.Db.OpenAsync(); using var query = c.CreateCommand();
        query.CommandText = "SELECT Status || ':' || SavedBytes FROM CompressionJob WHERE Id=$id";
        query.Parameters.AddWithValue("$id", report.JobId);
        Assert.Equal("Terminé:0", await query.ExecuteScalarAsync());
    }

    private sealed class ImmediateProgress<T>(Action<T> report) : IProgress<T> { public void Report(T value) => report(value); }

    [Theory]
    [InlineData(".png", false)]
    [InlineData(".jpg", true)]
    public async Task JpegXl_LosslessIsActuallyVerified_AndSourceSurvives(string ext, bool reversible)
    {
        var file = await e.ImageAsync("préservation " + Guid.NewGuid() + ext);
        var before = await File.ReadAllBytesAsync(file);
        var meta = await e.Images.IdentifyAsync(file);
        var request = new EncodingRequest(file, file + ".jxl", MediaType.Image, meta, new() { ImageCodec = "jxl", ImageNativeQuality = 0, Preset = CompressionPreset.Preserve, KeepOnlySmaller = false });
        var result = await e.Encoder.EncodeAsync(request, new Progress<EncodingProgress>(), default);
        Assert.True(result.IsExported, result.Error);
        Assert.True(File.Exists(result.DestinationPath));
        Assert.Equal(before, await File.ReadAllBytesAsync(file));
        if (result.Status == "Copié")
            Assert.Equal(before, await File.ReadAllBytesAsync(result.DestinationPath!));
        else if (reversible)
            Assert.Contains("octet", result.Verification);
        else
            Assert.Contains("Pixels décodés identiques", result.Verification);
    }

    [Fact]
    public async Task Video_Av1RetainsAudioAndOriginal()
    {
        var file = Path.Combine(e.Work, "vidéo avec son é.mp4");
        await e.Runner.CheckedAsync(e.Tools.PathFor("ffmpeg"), ["-nostdin", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=size=320x240:rate=12", "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000", "-t", "2", "-c:v", "libx264", "-crf", "16", "-c:a", "aac", file]);
        var original = await File.ReadAllBytesAsync(file);
        var meta = await e.Probe.ProbeAsync(file);
        var result = await e.Encoder.EncodeAsync(new(file, file + ".mkv", MediaType.Video, meta, new() { VideoCodec = "av1", VideoEncoderId = "libsvtav1", VideoNativeQuality = 30, KeepOnlySmaller = false, Speed = 12 }), new Progress<EncodingProgress>(), default);
        Assert.True(result.Status == "Converti", result.Error ?? result.Verification);
        var output = await e.Probe.ProbeAsync(result.DestinationPath!);
        Assert.Equal("av1", output.Codec);
        Assert.Equal(meta.AudioStreams, output.AudioStreams);
        Assert.Equal(original, await File.ReadAllBytesAsync(file));
    }

    [Fact]
    public async Task AutomaticShortVideo_ReusesAnAdmissibleTrialWithBothAudioTracks()
    {
        var file = Path.Combine(e.Work, "original court.mkv");
        await e.Runner.CheckedAsync(e.Tools.PathFor("ffmpeg"),
            ["-nostdin", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=size=640x360:rate=24",
             "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000", "-t", "2",
             "-map", "0:v", "-map", "1:a", "-map", "1:a", "-c:v", "ffv1", "-c:a", "pcm_s16le", file]);
        var original = await File.ReadAllBytesAsync(file);
        var result = await e.Encoder.EncodeAsync(new(file, file + ".mkv", MediaType.Video,
            await e.Probe.ProbeAsync(file), new() { Preset = CompressionPreset.Quality }), new Progress<EncodingProgress>(), default);
        Assert.True(result.Status == "Converti", result.Decision?.Reason ?? result.Error);
        Assert.True(result.Decision?.Quality is { Passed: true, Sampled: false, Score: >= 86, Percentile10: not null });
        Assert.True(result.OutputBytes <= result.OriginalBytes * .9);
        var output = await e.Probe.ProbeAsync(result.DestinationPath!);
        Assert.Equal(2, output.AudioStreams);
        Assert.All(output.Technical.Streams.Where(s => s.CodecType == "audio"), stream => Assert.Equal("opus", stream.Codec));
        Assert.Equal(original, await File.ReadAllBytesAsync(file));
    }

    [Fact]
    public async Task UnsupportedVideo_IsExportedAsOriginal()
    {
        var file = await e.ImageAsync();
        var result = await e.Encoder.EncodeAsync(new(file, file + ".mkv", MediaType.Video, new(320, 240, 1000, "h264"), new() { Preset = CompressionPreset.Preserve }), new Progress<EncodingProgress>(), default);
        Assert.Equal("Copié", result.Status);
        Assert.NotNull(result.DestinationPath);
        Assert.Equal(await File.ReadAllBytesAsync(file), await File.ReadAllBytesAsync(result.DestinationPath));
    }

    [Fact]
    public async Task BiggerOutput_IsDiscarded()
    {
        var file = await e.ImageAsync("tiny.png");
        var request = new EncodingRequest(file, file + ".jxl", MediaType.Image, await e.Images.IdentifyAsync(file), new() { Preset = CompressionPreset.Preserve });
        var result = await e.Encoder.EncodeAsync(request, new Progress<EncodingProgress>(), default);
        Assert.True(result.IsExported, result.Error);
        if (result.Status == "Copié")
            Assert.Equal(await File.ReadAllBytesAsync(file), await File.ReadAllBytesAsync(result.DestinationPath!));
        Assert.True(File.Exists(file));
    }

    [Fact]
    public async Task Cancellation_KillsProcessTree()
    {
        using var cts = new CancellationTokenSource(TimeSpan.FromMilliseconds(500));
        await Assert.ThrowsAnyAsync<OperationCanceledException>(() => e.Runner.RunAsync(e.Tools.PathFor("ffmpeg"), ["-nostdin", "-v", "error", "-re", "-f", "lavfi", "-i", "testsrc2=size=128x128:rate=1", "-f", "null", "-"], cts.Token));
    }

    [Fact]
    public async Task InvalidInput_IsReported_AndNeverDeleted()
    {
        var file = Path.Combine(e.Work, "corrompu.jpg");
        await File.WriteAllTextAsync(file, "not an image");
        var result = await e.Encoder.EncodeAsync(new(file, file + ".jxl", MediaType.Image, new(10, 10, 0, "JPEG"), new()), new Progress<EncodingProgress>(), default);
        Assert.Equal("Copié", result.Status);
        Assert.True(File.Exists(file));
        Assert.False(File.Exists(file + ".jxl"));
        Assert.Equal(await File.ReadAllBytesAsync(file), await File.ReadAllBytesAsync(result.DestinationPath!));
    }

    [Fact]
    public async Task Avif_EncodesAndPreservesAlpha_AndLargerOutputsAreDiscarded()
    {
        var file = Path.Combine(e.Work, "alpha.png");
        await e.Images.RunAsync(["-size", "256x256", "xc:none", "-fill", "#FF3300AA", "-draw", "circle 128,128 100,20", "-strip", file]);
        var meta = await e.Images.IdentifyAsync(file);
        Assert.True(meta.HasAlpha);
        var r = await e.Encoder.EncodeAsync(new(file, file + ".avif", MediaType.Image, meta, new() { ImageCodec = "AVIF", KeepOnlySmaller = false, KeepMetadata = false }), new Progress<EncodingProgress>(), default);
        Assert.True(r.IsExported, r.Error);
        Assert.True((await e.Images.IdentifyAsync(r.DestinationPath!)).HasAlpha);
        var tiny = Path.Combine(e.Work, "onepixel.png");
        await e.Images.RunAsync(["-size", "1x1", "xc:red", "-strip", tiny]);
        var bigger = await e.Encoder.EncodeAsync(new(tiny, tiny + ".avif", MediaType.Image, await e.Images.IdentifyAsync(tiny), new() { ImageCodec = "AVIF", KeepMetadata = false }), new Progress<EncodingProgress>(), default);
        Assert.Equal("Copié", bigger.Status);
        Assert.Equal(bigger.OutputBytes, bigger.OriginalBytes);
        Assert.Equal(await File.ReadAllBytesAsync(tiny), await File.ReadAllBytesAsync(bigger.DestinationPath!));
        Assert.Equal(0, bigger.SavedBytes);
        Assert.False(File.Exists(tiny + ".avif"));
    }

    [Fact]
    public async Task JpegXl_HighQualityAndLosslessAlphaIcc_AreDecodable()
    {
        var file = Path.Combine(e.Work, "alpha avec profil.png");
        await e.Images.RunAsync(["-size", "128x128", "xc:none", "-fill", "#33AAFF99", "-draw", "rectangle 20,20 100,100", "-profile", Path.Combine(e.Tools.Capabilities!.NativeDirectory, "sRGB.icc"), "-define", "png:include-chunk=iCCP", "-define", "png:exclude-chunk=sRGB", file]);
        Assert.NotEmpty((await e.Images.CriticalMetadataAsync(file, default))["iccHash"]);
        var meta = await e.Images.IdentifyAsync(file);
        foreach (var preset in new[]
        {
            CompressionPreset.Preserve,
            CompressionPreset.HighQuality
        }

        )
        {
            var output = file + preset + ".jxl";
            var r = await e.Encoder.EncodeAsync(new(file, output, MediaType.Image, meta, new() { Preset = preset, KeepOnlySmaller = false }), new Progress<EncodingProgress>(), default);
            Assert.True(r.IsExported, r.Error);
            var decoded = await e.Images.IdentifyAsync(r.DestinationPath!);
            Assert.True(decoded.HasAlpha);
        }
    }
}
