using Android.Media;
using Microsoft.Extensions.Logging.Abstractions;
using PixSeek.Core;
using PixSeek.Media;
using System.Text;
using MediaType = PixSeek.Core.MediaType;
using Path = System.IO.Path;

namespace PixSeek.Android;

internal static class AndroidVideoCompression
{
    internal static async Task<EncodingResult> EncodeAsync(IPlatformPaths paths, string source, string work,
        CompressionPreset mode, IProgress<EncodingProgress> progress, CancellationToken ct)
    {
        var runner = new AndroidRunner();
        var tools = NativeTools.ForAndroid(paths,runner,Encoders());
        var verification = new CompressionVerificationService(new(tools,runner),new(tools,runner),
            new(tools,runner),tools,runner);
        var encoder = new MediaEncoder(tools,runner,verification);
        return await encoder.EncodeAsync(new(source,Path.Combine(work,"encoded.mkv"),MediaType.Video,new(0,0,0,""),
            new() { Preset = mode }),progress,ct);
    }

    private static List<EncoderDescriptor> Encoders()
    {
        var result = new List<EncoderDescriptor>();
        using var list = new MediaCodecList(MediaCodecListKind.RegularCodecs);
        foreach (var component in list.GetCodecInfos() ?? [])
        {
            if (!component.IsEncoder || component.Name is not { } name) continue;
            // Android 9 predates IsHardwareAccelerated. Do not select the platform software codecs.
            if (OperatingSystem.IsAndroidVersionAtLeast(29) ? !component.IsHardwareAccelerated || component.IsAlias
                : name.StartsWith("OMX.google.",StringComparison.OrdinalIgnoreCase) || name.StartsWith("c2.android.",StringComparison.OrdinalIgnoreCase))
                continue;
            foreach (var mime in component.GetSupportedTypes() ?? [])
            {
                var codec = mime switch { "video/av01" => "av1", "video/hevc" => "hevc", "video/x-vnd.on2.vp9" => "vp9", _ => null };
                if (codec == null) continue;
                try
                {
                    using var caps = component.GetCapabilitiesForType(mime);
                    if (caps?.EncoderCapabilities is not { } encoding) continue;
                    // NDK byte buffers, never assume that a surface-only component accepts YUV.
                    var colors = caps.ColorFormats?.Select(c => (int)c).ToArray() ?? [];
                    var pixels = new List<string>();
                    if (colors.Contains(21) || colors.Contains(0x7f420888)) pixels.Add("nv12");
                    if (colors.Contains(19) || colors.Contains(0x7f420888)) pixels.Add("yuv420p");
                    if (pixels.Count == 0) continue;
                    void Add(BitrateMode rate, global::Android.Util.Range? range)
                    {
                        if (range?.Lower is not Java.Lang.Integer lo || range.Upper is not Java.Lang.Integer hi ||
                            hi.IntValue() <= Math.Max(1,lo.IntValue())) return;
                        result.Add(new()
                        {
                            Id = codec + "_mediacodec", CodecId = codec, Hardware = true, Available = true,
                            Device = name, PixelFormats = pixels, RateControl = rate == BitrateMode.Cq ? "cq" : "vbr",
                            NativeMin = Math.Max(1,lo.IntValue()), NativeMax = hi.IntValue(),
                            Minimum = Math.Max(1,lo.IntValue()), Maximum = hi.IntValue()
                        });
                    }
                    if (OperatingSystem.IsAndroidVersionAtLeast(31) && encoding.IsBitrateModeSupported(BitrateMode.Cq))
                        Add(BitrateMode.Cq,encoding.QualityRange);
                    if (encoding.IsBitrateModeSupported(BitrateMode.Vbr))
                        Add(BitrateMode.Vbr,caps.VideoCapabilities?.BitrateRange);
                }
                catch (Java.Lang.Exception) { /* A broken vendor component must not hide the next one. */ }
            }
        }
        result.Add(new() { Id = "libvpx-vp9", CodecId = "vp9", PixelFormats = ["yuv420p","yuv420p10le"], Available = true });
        return result;
    }

    // Only execute the two packaged PIEs installed by Android under nativeLibraryDir.
    internal sealed class AndroidRunner() : ProcessRunner(NullLogger<ProcessRunner>.Instance)
    {
        public override async Task<ProcessResult> RunAsync(string executable, IEnumerable<string> arguments,
            CancellationToken ct = default, Action<string>? onOutput = null, TimeSpan? timeout = null, string? workingDirectory = null)
        {
            ct.ThrowIfCancellationRequested();
            using var builder = new Java.Lang.ProcessBuilder(new[] { executable }.Concat(arguments).ToArray());
            using var directory = new Java.IO.File(workingDirectory ?? Path.GetTempPath());
            builder.Directory(directory);
            using var process = builder.Start() ?? throw new IOException("FFmpeg");
            using var deadline = CancellationTokenSource.CreateLinkedTokenSource(ct);
            deadline.CancelAfter(timeout ?? TimeSpan.FromHours(12));
            using var registration = deadline.Token.Register(() => process.DestroyForcibly());
            static string Read(System.IO.Stream input, Action<string>? handler)
            {
                using var reader = new StreamReader(input);
                var text = new StringBuilder();
                while (reader.ReadLine() is { } line)
                {
                    if (text.Length > 2_000_000) text.Remove(0,1_000_000);
                    text.AppendLine(line);
                    handler?.Invoke(line);
                }
                return text.ToString();
            }
            var stdout = Task.Run(() => Read(process.InputStream!,onOutput));
            var stderr = Task.Run(() => Read(process.ErrorStream!,null));
            var exit = await Task.Run(process.WaitFor);
            await Task.WhenAll(stdout,stderr);
            ct.ThrowIfCancellationRequested();
            if (deadline.IsCancellationRequested) throw new TimeoutException("FFmpeg");
            return new(exit,await stdout,await stderr);
        }
    }
}
