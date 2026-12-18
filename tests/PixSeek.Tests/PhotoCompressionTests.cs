using PixSeek.Core;
using PixSeek.Media;
using Xunit;

namespace PixSeek.Tests;

public sealed class PhotoCompressionPolicyTests
{
    [Fact]
    public void TiffFloatResolutionAllowsOnlyRoundingNoise()
    {
        var source = PhotoMetadataService.ParseExifToolJson("""[{"File:FileType":"TIFF","IFD0:ResolutionUnit":3,"IFD0:XResolution":28.34000016,"IFD0:YResolution":28.34000016}]""");
        var result = PhotoMetadataService.ParseExifToolJson("""[{"IFD0:ResolutionUnit":3,"IFD0:XResolution":28.34,"IFD0:YResolution":28.34}]""");
        PhotoMetadataService.ValidateSnapshot(source, result, "jxl", true);
        var changed = result.Values.ToDictionary();
        changed["IFD0:XResolution"] = "28.33";
        Assert.Throws<InvalidDataException>(() => PhotoMetadataService.ValidateSnapshot(source, result with { Values = changed }, "jxl", true));
    }
    [Fact]
    public void ContainerColourFieldsDoNotHideDescriptiveGammaMetadata()
    {
        var source = PhotoMetadataService.ParseExifToolJson("[{\"PNG:Gamma\":0.45455,\"PNG:WhitePointX\":0.3127}]");
        PhotoMetadataService.ValidateSnapshot(source, PhotoMetadataService.ParseExifToolJson("[{}]"), "jxl", true);
        var descriptive = PhotoMetadataService.ParseExifToolJson("[{\"XMP-crs:Gamma\":2.2}]");
        Assert.Throws<InvalidDataException>(() => PhotoMetadataService.ValidateSnapshot(descriptive, PhotoMetadataService.ParseExifToolJson("[{}]"), "jxl", true));
    }
    [Theory]
    [InlineData(PhotoCodec.Jxl, CompressionPreset.PerceptualLossless, 1, 18, 4)]
    [InlineData(PhotoCodec.Jxl, CompressionPreset.Quality, 2, 18, 4)]
    [InlineData(PhotoCodec.Jxl, CompressionPreset.BestCompression, 3, 20, 5)]
    [InlineData(PhotoCodec.Avif, CompressionPreset.PerceptualLossless, 85, 18, 4)]
    [InlineData(PhotoCodec.Avif, CompressionPreset.Quality, 70, 13.5, 4)]
    [InlineData(PhotoCodec.Avif, CompressionPreset.BestCompression, 60, 9, 5)]
    [InlineData(PhotoCodec.Heif, CompressionPreset.PerceptualLossless, 65, 9, 4)]
    [InlineData(PhotoCodec.Heif, CompressionPreset.Quality, 50, 9, 4)]
    [InlineData(PhotoCodec.Heif, CompressionPreset.BestCompression, 45, 18, 5)]
    public void DefaultsFollowTheUpdatedAlgorithm(PhotoCodec codec, CompressionPreset mode, double initial, double seconds, int attempts)
    {
        var s = PhotoCompressionPolicy.Settings(codec, mode);
        Assert.Equal(initial, s.Initial); Assert.Equal(seconds, s.Budget.TotalSeconds); Assert.Equal(attempts, s.MaxAttempts);
        Assert.Equal(codec == PhotoCodec.Jxl ? 1.5 : 8, s.Step);
    }
    [Fact]
    public void OnlyTechnicalHeadersMayDisappearAndPhysicalResolutionSurvives()
    {
        var source = PhotoMetadataService.ParseExifToolJson("""
            [{"JFIF:JFIFVersion":"1 1","JFIF:ResolutionUnit":1,"JFIF:XResolution":300,"JFIF:YResolution":300,
              "RIFF:VP8Version":0,"IFD0:FillOrder":1,"QuickTime:MajorBrand":"avif","QuickTime:Artist":"Auteur"}]
            """);
        var target = PhotoMetadataService.ParseExifToolJson("""
            [{"IFD0:ResolutionUnit":2,"IFD0:XResolution":300,"IFD0:YResolution":300,"QuickTime:Artist":"Auteur"}]
            """);
        PhotoMetadataService.ValidateSnapshot(source, target, "jxl", true);
        foreach (var tag in new[] { "IFD0:XResolution", "QuickTime:Artist" })
        {
            var reduced = target.Values.ToDictionary();
            reduced.Remove(tag);
            Assert.Throws<InvalidDataException>(() => PhotoMetadataService.ValidateSnapshot(source, target with { Values = reduced }, "jxl", true));
        }
    }
    [Fact]
    public void SeparatePngModificationTimesMustBothSurvive()
    {
        var src = PhotoMetadataService.ParseExifToolJson("""[{"PNG:ModifyDate":"2026:12:17 00:58:03","PNG:Datemodify":"2026-12-17T00:58:02+00:00"}]""");
        var dst = PhotoMetadataService.ParseExifToolJson("""[{"IFD0:ModifyDate":"2026:12:17 00:58:03","XMP-xmp:ModifyDate":"2026:12:17 00:58:02+00:00"}]""");
        PhotoMetadataService.ValidateSnapshot(src, dst, "jxl", true);
        var missing = PhotoMetadataService.ParseExifToolJson("""[{"XMP-xmp:ModifyDate":"2026:12:17 00:58:02+00:00"}]""");
        Assert.Throws<InvalidDataException>(() => PhotoMetadataService.ValidateSnapshot(src, missing, "jxl", true));
    }

    [Fact]
    public void PngDensityMustRoundTripToTheSameIntegerPixelsPerMeter()
    {
        var src = PhotoMetadataService.ParseExifToolJson("""[{"PNG-pHYs:PixelUnits":1,"PNG-pHYs:PixelsPerUnitX":11811,"PNG-pHYs:PixelsPerUnitY":11811}]""");
        var dst = PhotoMetadataService.ParseExifToolJson("""[{"IFD0:ResolutionUnit":2,"IFD0:XResolution":299.9994001,"IFD0:YResolution":300}]""");
        PhotoMetadataService.ValidateSnapshot(src, dst, "jxl", true);
        var changed = dst.Values.ToDictionary();
        changed["IFD0:XResolution"] = "299";
        Assert.Throws<InvalidDataException>(() => PhotoMetadataService.ValidateSnapshot(src, dst with { Values = changed }, "jxl", true));
    }

    [Fact]
    public void PngTimestampsRequireAnEquivalentPortableValue()
    {
        var src = PhotoMetadataService.ParseExifToolJson("""[{"PNG:Datecreate":"2026-10-30T16:12:37+00:00"}]""");
        var dst = PhotoMetadataService.ParseExifToolJson("""[{"XMP-xmp:CreateDate":"2026:10:30 16:12:37+00:00"}]""");
        PhotoMetadataService.ValidateSnapshot(src, dst, "jxl", true);
        Assert.Throws<InvalidDataException>(() => PhotoMetadataService.ValidateSnapshot(src, new() { Complete = true }, "jxl", true));
        var conflict = PhotoMetadataService.ParseExifToolJson("""[{"PNG:Datecreate":"2026-10-30T16:12:37+00:00","XMP-xmp:CreateDate":"2000:01:01 00:00:00"}]""");
        Assert.Throws<InvalidDataException>(() => PhotoMetadataService.ValidateSnapshot(conflict, dst, "jxl", true));
    }
    [Theory]
    [InlineData(1_000_000, 1)] [InlineData(1_000_001, 2)] [InlineData(3_000_000, 2)]
    [InlineData(3_000_001, 4)] [InlineData(6_000_001, 6)] [InlineData(9_000_001, 7)]
    public void RegionBoundariesUseDecimalMegapixels(int pixels, int expected) => Assert.Equal(expected, PhotoCompressionPolicy.RegionCount(pixels, 1));
    [Theory]
    [InlineData(4096, 2731)] [InlineData(2731, 4096)] [InlineData(1024, 1024)] [InlineData(150, 10000)]
    public void RegionsStayInsideTheImageAndEvaluateOnlyTheirCenters(int width, int height)
    {
        var regions = PhotoCompressionPolicy.Regions(width, height);
        Assert.Equal(PhotoCompressionPolicy.RegionCount(width, height), regions.Count);
        foreach (var r in regions)
        {
            Assert.InRange(r.Encoded.X, 0, width - r.Encoded.Width); Assert.InRange(r.Encoded.Y, 0, height - r.Encoded.Height);
            Assert.InRange(r.Encoded.Width, 1, 384); Assert.InRange(r.Encoded.Height, 1, 384);
            Assert.InRange(r.Evaluated.Width, 1, 320); Assert.InRange(r.Evaluated.Height, 1, 320);
            Assert.Equal((r.Encoded.Width - r.Evaluated.Width) / 2, r.Evaluated.X);
        }
    }
    [Fact]
    public void AvifSearchKeepsBothBoundsAcrossSeveralIterations()
    {
        var search = new PhotoParameterSearch(PhotoCompressionPolicy.Settings(PhotoCodec.Avif, CompressionPreset.Quality));
        double? value = 70; string? stop = null; var visited = new List<double>();
        while (value is { } q) { visited.Add(q); (value, stop) = search.Observe(q, q >= 60); }
        Assert.Equal(new double[] { 70, 62, 54, 58, 60, 59 }, visited); Assert.Equal("converged", stop);
        Assert.Equal(60, search.Passing); Assert.Equal(59, search.Failing);
    }
    [Fact]
    public void JxlUsesTheGeometricMiddleOfTheRetainedBracket()
    {
        var search = new PhotoParameterSearch(PhotoCompressionPolicy.Settings(PhotoCodec.Jxl, CompressionPreset.Quality));
        Assert.Equal((1.5, (string?)null), search.Observe(1, true));
        var (middle, _) = search.Observe(1.5, false);
        Assert.Equal(Math.Sqrt(1.5), middle!.Value, 12);
        var (following, _) = search.Observe(middle.Value, false);
        Assert.Equal(Math.Sqrt(middle.Value), following!.Value, 12); Assert.Equal(1, search.Passing);
    }
    [Fact]
    public void BothGainConditionsAreRequired()
    {
        foreach (var mode in Enum.GetValues<CompressionPreset>().Distinct())
        {
            var s = PhotoCompressionPolicy.Settings(PhotoCodec.Jxl, mode);
            Assert.False(PhotoCompressionPolicy.EnoughGain(40_000, 36_000, s));
            Assert.False(PhotoCompressionPolicy.EnoughGain(1_000_000, 951_000, s));
            Assert.True(PhotoCompressionPolicy.EnoughGain(44_064, 30_000, s));
        }
    }
}

public sealed class PhotoCompressionEngineTests
{
    [Fact]
    public async Task WholeImageCandidatesAreReusedAndTheSmallestValidFileWins()
    {
        var fake = new Backend();
        fake.Session.Score = n => n == 1 ? 80.5 : 85;
        fake.Session.Bytes = n => n == 1 ? 100_000 : 200_000;
        var result = await Run(fake, CompressionPreset.Quality);
        Assert.NotNull(result.Candidate); Assert.Equal(80.5, result.Candidate.Score);
        Assert.Equal(4, fake.Session.NormalCalls); Assert.False(fake.Session.Regional);
        Assert.True(fake.Session.Disposed);
    }
    [Fact]
    public async Task AWholeImageBelowThresholdIsRejected()
    {
        var fake = new Backend(); fake.Session.Score = _ => 87.9;
        var result = await Run(fake, CompressionPreset.PerceptualLossless);
        Assert.Null(result.Candidate); Assert.Equal(4, result.Trials.Count);
        Assert.Contains("SSIMULACRA2", Assert.Single(result.Issues));
    }
    [Fact]
    public async Task PassingRegionalSearchIsEligibleForFullValidation()
    {
        var fake = new Backend(); fake.Session.Source = new(2000, 1000, 1_000_000, false); fake.Session.Score = _ => 74.5;
        var result = await Run(fake, CompressionPreset.Quality);
        Assert.NotNull(result.Candidate); Assert.Equal(1, fake.Session.FullCalls); Assert.Equal(4, result.Trials.Count);
    }
    [Theory]
    [InlineData(CompressionPreset.PerceptualLossless, 4)]
    [InlineData(CompressionPreset.Quality, 4)]
    [InlineData(CompressionPreset.BestCompression, 5)]
    public async Task JpegLosslessDoesNotConsumeAnOptimizationAttempt(CompressionPreset mode, int attempts)
    {
        var fake = new Backend(); fake.Session.Source = new(800, 600, 1_000_000, true);
        // An always-passing search can converge early at distance 8. Force the
        // opposite direction and let only the reversible candidate pass.
        fake.Session.Score = _ => fake.Session.ReversibleCalls == 0 ? 50 : 95;
        var result = await Run(fake, mode);
        Assert.True(result.Candidate?.ReversibleJpeg);
        Assert.Equal(1, fake.Session.ReversibleCalls); Assert.Equal(attempts, fake.Session.NormalCalls); Assert.Equal(attempts, result.Trials.Count);
    }
    [Fact]
    public async Task RegionalFalsePositiveRetriesJustOneLessAggressiveSetting()
    {
        var fake = new Backend(); fake.Session.Source = new(2000, 1000, 1_000_000, false);
        fake.Session.Score = n => n == 5 ? 72 : 80;
        var result = await Run(fake, CompressionPreset.Quality);
        Assert.Equal(2, fake.Session.FullCalls);
        Assert.Equal(result.Trials[^2].Parameter, result.Candidate!.Parameter);
    }
    [Fact]
    public async Task RegionBudgetIsSoftAndFinalEncodingStillRuns()
    {
        var clock = new Clock(); var fake = new Backend();
        fake.Session.Source = new(2000, 1000, 1_000_000, false);
        fake.Session.Prepare = () => clock.Advance(19); // Even a slow startup must allow one real measurement.
        fake.Session.Encoding = full => clock.Advance(full ? 20 : 1);
        var result = await new PhotoCompressionEngine(clock).CompressAsync(fake, "source", "workspace", CompressionPreset.Quality, null, default);
        Assert.Single(result.Trials); Assert.Equal("region_time_budget", result.StopReason);
        Assert.Equal(1, fake.Session.FullCalls); Assert.NotNull(result.Candidate); Assert.True(result.Elapsed.TotalSeconds > 18);
    }
    [Fact]
    public async Task CodecSelectionUsesJxlThenAvifThenHeif()
    {
        var fake = new Backend(); fake.Session.AvailableCodecs = [PhotoCodec.Heif, PhotoCodec.Avif];
        var result = await Run(fake, CompressionPreset.Quality);
        Assert.Equal(PhotoCodec.Avif, result.PrimaryCodec);
        fake = new(); fake.Session.AvailableCodecs = [];
        await Assert.ThrowsAsync<NotSupportedException>(() => Run(fake, CompressionPreset.Quality));
    }
    [Fact]
    public async Task CancelledSearchDisposesTheSessionAndDoesNotReturnACandidate()
    {
        using var cts = new CancellationTokenSource(); var fake = new Backend(); fake.Session.Encoding = _ => cts.Cancel();
        await Assert.ThrowsAnyAsync<OperationCanceledException>(() => new PhotoCompressionEngine().CompressAsync(fake, "source", "workspace", CompressionPreset.Quality, null, cts.Token));
        Assert.True(fake.Session.Disposed);
    }
    private static Task<PhotoCompressionOutcome> Run(Backend fake, CompressionPreset mode) => new PhotoCompressionEngine().CompressAsync(fake, "source", "workspace", mode, null, default);
    private sealed class Clock : TimeProvider
    {
        private long ticks;
        public override long TimestampFrequency => TimeSpan.TicksPerSecond;
        public override long GetTimestamp() => ticks;
        public void Advance(double seconds) => ticks += TimeSpan.FromSeconds(seconds).Ticks;
    }
    private sealed class Backend : IPhotoCompressionBackend
    {
        public Session Session { get; } = new();
        public Task<IPhotoCompressionSession> OpenAsync(string source, string workspace, CancellationToken ct) => Task.FromResult<IPhotoCompressionSession>(Session);
    }
    private sealed class Session : IPhotoCompressionSession
    {
        public PhotoSourceInfo Source { get; set; } = new(800, 600, 1_000_000, false);
        public IReadOnlyList<PhotoCodec> AvailableCodecs { get; set; } = [PhotoCodec.Jxl, PhotoCodec.Avif, PhotoCodec.Heif];
        public int NormalCalls, ReversibleCalls, FullCalls;
        public bool Regional, Disposed;
        public Func<int, double> Score { get; set; } = _ => 95;
        public Func<int, long> Bytes { get; set; } = _ => 100_000;
        public Action Prepare { get; set; } = () => { };
        public Action<bool> Encoding { get; set; } = _ => { };
        public Task PrepareRegionsAsync(IReadOnlyList<PhotoRegion> regions, CancellationToken ct) { Regional = regions.Count > 1; Prepare(); return Task.CompletedTask; }
        public Task<PhotoTrialResult> EncodeAndMeasureAsync(PhotoCompressionSettings settings, double parameter, bool regions, bool reversibleJpeg, CancellationToken ct)
        {
            if (reversibleJpeg) ReversibleCalls++; else NormalCalls++;
            if (!regions) FullCalls++;
            Encoding(!regions);
            var score = Score(NormalCalls);
            return Task.FromResult(new PhotoTrialResult(score, regions ? null : new("candidate", settings.Codec, parameter, score, Bytes(NormalCalls), true, reversibleJpeg)));
        }
        public ValueTask DisposeAsync() { Disposed = true; return ValueTask.CompletedTask; }
    }
}

public sealed class PhotoCompressionNativeTests(TestEnvironment e) : IClassFixture<TestEnvironment>
{
    [Theory]
    [InlineData(CompressionPreset.PerceptualLossless, 90)]
    [InlineData(CompressionPreset.Quality, 65)]
    [InlineData(CompressionPreset.BestCompression, 35)]
    public async Task DatasetOrientationAndTiffResolution(CompressionPreset preset, double quality)
    {
        var root = Path.Combine(e.Root, "TestDataset", "CompressionTest", "photos", "small");
        var jpeg = Path.Combine(root, "42_portrait_orientation6.jpg");
        var tiff = Path.Combine(root, "54_planar_lzw.tiff");
        if (!File.Exists(jpeg) || !File.Exists(tiff)) return;
        foreach (var source in new[] { jpeg, tiff })
        {
            var dest = Path.Combine(e.Work, preset + Path.GetFileName(source));
            var result = await e.Encoder.EncodeAsync(new(source, dest, MediaType.Image, new(0, 0, 0, ""),
                new() { Preset = preset, ImageAutoQuality = quality }), new Progress<EncodingProgress>(), default);
            Assert.True(result.IsExported, result.Error ?? result.Verification);
            if (source == jpeg && result.Status == "Converti")
            {
                var info = await e.Images.IdentifyAsync(result.DestinationPath!);
                Assert.Equal((450, 600), (info.Width, info.Height));
            }
            if (source == tiff)
                Assert.True(result.Status == "Converti", result.Decision?.Reason ?? result.Error);
        }
    }
    [Theory]
    [InlineData("jpg")]
    [InlineData("webp")]
    [InlineData("tif")]
    [InlineData("png")]
    public async Task RealContainerHeadersDoNotPreventLossyJxlExport(string extension)
    {
        var source = Path.Combine(e.Work, "headers." + extension);
        await e.Images.RunAsync(["-size", "700x560", "plasma:fractal", "-blur", "0x1.2", "-depth", "8",
            "-quality", "98", "-compress", "LZW", source]);
        var options = new CompressionOptions { Preset = CompressionPreset.BestCompression, ImageAutoQuality = 35 };
        var result = await e.Encoder.EncodeAsync(new(source, source + ".out", MediaType.Image, new(0,0,0,""), options),
            new Progress<EncodingProgress>(), default);
        Assert.True(result.Status == "Converti", result.Decision?.Reason ?? result.Error);
        Assert.True(result.Decision!.NativeQuality > 0);
        Assert.True(result.Decision.Quality!.Score >= 67);
        Assert.True(result.OutputBytes < result.OriginalBytes);
    }

    [Theory]
    [InlineData(PhotoCodec.Avif)] [InlineData(PhotoCodec.Heif)]
    public async Task FallbackEncodersUseTheirNativeQualityControls(PhotoCodec codec)
    {
        var source = Path.Combine(e.Work, "fallback-" + codec + ".png");
        await e.Images.RunAsync(["-size", "640x480", "plasma:fractal", "-blur", "0x2", "-depth", "8", "-strip", source]);
        var request = new EncodingRequest(source, "unused", MediaType.Image, await e.Images.IdentifyAsync(source), new());
        var backend = new DesktopPhotoCompressionBackend(request, e.Tools, e.Runner, e.Images, new(e.Tools, e.Runner, e.Images));
        var result = await new PhotoCompressionEngine().CompressAsync(new CodecFilter(backend, codec), source,
            Path.Combine(e.Work, "fallback-work-" + codec), CompressionPreset.Quality, null, default);
        Assert.True(result.Candidate != null, string.Join(" ; ", result.Issues));
        Assert.Equal(codec, result.Candidate.Codec); Assert.True(result.Candidate.Score >= 79);
    }
    private sealed class CodecFilter(IPhotoCompressionBackend backend, PhotoCodec codec) : IPhotoCompressionBackend
    {
        public async Task<IPhotoCompressionSession> OpenAsync(string source, string workspace, CancellationToken ct) => new Filter(await backend.OpenAsync(source, workspace, ct), codec);
        private sealed class Filter(IPhotoCompressionSession session, PhotoCodec codec) : IPhotoCompressionSession
        {
            public PhotoSourceInfo Source => session.Source;
            public IReadOnlyList<PhotoCodec> AvailableCodecs => session.AvailableCodecs.Where(c => c == codec).ToArray();
            public Task PrepareRegionsAsync(IReadOnlyList<PhotoRegion> regions, CancellationToken ct) => session.PrepareRegionsAsync(regions, ct);
            public Task<PhotoTrialResult> EncodeAndMeasureAsync(PhotoCompressionSettings settings, double parameter, bool regions, bool reversibleJpeg, CancellationToken ct) => session.EncodeAndMeasureAsync(settings, parameter, regions, reversibleJpeg, ct);
            public ValueTask DisposeAsync() => session.DisposeAsync();
        }
    }
    [Theory]
    [InlineData("regions", 1536, 1024, 8, false)]
    [InlineData("alpha16", 640, 480, 16, true)]
    [InlineData("gray", 640, 480, 8, false)]
    public async Task DesktopSamplingAndSpecialChannelsArePreserved(string name, int width, int height, int depth, bool alpha)
    {
        var source = Path.Combine(e.Work, name + ".png");
        var args = new List<string> { "-size", $"{width}x{height}", "plasma:fractal", "-blur", "0x2" };
        if (alpha) args.AddRange(["-alpha", "on", "-channel", "A", "-fx", "i/w", "+channel"]);
        if (name == "gray") args.AddRange(["-colorspace", "gray"]);
        args.AddRange(["-depth", depth.ToString(), "-strip", "-define", "png:exclude-chunks=date,time", source]);
        await e.Images.RunAsync(args);
        var info = await e.Images.IdentifyAsync(source);
        var request = new EncodingRequest(source, Path.Combine(e.Work, name + "-result.png"), MediaType.Image, info,
            new() { ImageAutoQuality = 65 });
        var result = await e.Encoder.EncodeAsync(request, new Progress<EncodingProgress>(), default);
        Assert.True(result.IsExported, result.Error ?? result.Verification);
        Assert.True(result.Status == "Converti", result.Verification + " " + result.Error);
        var output = await e.Images.IdentifyAsync(result.DestinationPath!);
        Assert.Equal((width, height, depth), (output.Width, output.Height, output.Technical.BitDepth));
        if (alpha) Assert.Equal(await e.Images.AlphaSignatureAsync(source, false, default), await e.Images.AlphaSignatureAsync(result.DestinationPath!, false, default));
        Assert.Contains(name == "regions" ? "2 région(s)" : "1 région(s)", result.Decision!.Quality!.Details);
    }
    [Theory]
    [InlineData(CompressionPreset.PerceptualLossless)] [InlineData(CompressionPreset.Quality)] [InlineData(CompressionPreset.BestCompression)]
    public async Task DesktopAutomaticPhotosAreMeasuredAndPreservePixelsGeometry(CompressionPreset preset)
    {
        var source = Path.Combine(e.Work, "photo-algo-" + preset + ".png");
        await e.Images.RunAsync(["-size", "640x480", "plasma:fractal", "-blur", "0x2", "-depth", "8", "-define", "png:exclude-chunks=date,time", source]);
        var info = await e.Images.IdentifyAsync(source);
        var quality = AdaptiveCompressionPolicy.PresetQuality(preset);
        var request = new EncodingRequest(source, Path.Combine(e.Work, "result-" + preset + ".png"), MediaType.Image, info,
            new() { Preset = preset, ImageAutoQuality = quality });
        var result = await e.Encoder.EncodeAsync(request, new Progress<EncodingProgress>(), default);
        Assert.True(result.IsExported, result.Error ?? result.Verification);
        Assert.True(result.Status == "Converti", result.Verification + " " + result.Error);
        Assert.Equal("SSIMULACRA2", result.Decision!.Quality!.Metric);
        Assert.True(result.Decision.Quality.Passed);
        var decoded = await e.Images.IdentifyAsync(result.DestinationPath!);
        Assert.Equal((640, 480), (decoded.Width, decoded.Height)); Assert.True(result.OutputBytes < result.OriginalBytes);
    }
}
