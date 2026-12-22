using System.Collections.Concurrent;
using System.Security.Cryptography;
using System.Text;
using PixSeek.Core;

namespace PixSeek.Media;

/// <summary>Resolves only the application's staged tools, never arbitrary executables from PATH.</summary>
public sealed class NativeTools(IPlatformPaths paths, ProcessRunner runner)
{
    private static readonly ConcurrentDictionary<string, Lazy<Task<ToolCapabilities>>> Shared = new();
    internal static IReadOnlyList<string> EncoderTools { get; } =
        ["ffmpeg", "ffprobe", "magick", "cjxl", "djxl", "avifenc", "avifdec", "heif-enc", "heif-dec", "ssimulacra2", "ffmpeg-vmaf", "exiftool"];
    internal static IReadOnlyList<string> VmafModels { get; } = ["vmaf_v1.0.16_3d0h.json", "vmaf_v1.0.16_1d5h_2160.json", "vmaf_v1.0.16_hfr_3d0h.json", "vmaf_v1.0.16_hfr_1d5h_2160.json"];
    public string CacheDirectory => paths.Cache;
    public string NativeDirectory => paths.Native;
    public ToolCapabilities? Capabilities { get; private set; }

    public string PathFor(string name)
    {
        if (OperatingSystem.IsAndroid()) return Path.Combine(paths.Native, "libpixseek" + name + ".so");
        var executable = name + (OperatingSystem.IsWindows() ? ".exe" : "");
        foreach (var directory in new[] { paths.Native, Path.Combine(paths.Native, "compression", "bin"), Path.Combine(paths.Native, "compression"), Path.Combine(paths.Native, "media", "bin") })
        {
            var path = Path.Combine(directory, executable);
            if (File.Exists(path)) return path;
        }
        if (name == "exiftool" && OperatingSystem.IsWindows() && File.Exists(Path.Combine(paths.Native, "compression", "exiftool", "ExifTool.exe")))
            return Path.Combine(paths.Native, "compression", "exiftool", "ExifTool.exe");
        return Path.Combine(paths.Native, executable);
    }

    internal string MetricExecutable => OperatingSystem.IsLinux() && !OperatingSystem.IsAndroid()
        ? PathFor("ffmpeg-vmaf") : PathFor("ffmpeg");

    // Android supplies the actual MediaCodec components for this source. First trial verifies the bitstream.
    public static NativeTools ForAndroid(IPlatformPaths paths, ProcessRunner runner, IReadOnlyList<EncoderDescriptor> encoders)
    {
        if (!OperatingSystem.IsAndroid()) throw new PlatformNotSupportedException();
        return new(paths,runner)
        {
            Capabilities = new("FFmpeg/NDK", "", null, false, false, paths.Native, "MediaCodec")
            {
                Encoders = encoders, VideoMetrics = true, Fingerprint = VideoCalibration.Version
            }
        };
    }

    public async Task<ToolCapabilities> DetectAsync(CancellationToken ct = default)
    {
        VideoWorkspace.Recover(paths.Cache);
        // A fixture/application can construct many NativeTools instances. Share expensive probes;
        // cancellation of one caller must not poison detection for every other caller.
        var signature = new StringBuilder(Path.GetFullPath(paths.Native));
        foreach (var name in NativeTools.EncoderTools)
        {
            var file = new FileInfo(PathFor(name));
            signature.Append('|').Append(file.FullName).Append(':').Append(file.Exists ? file.Length : -1).Append(':').Append(file.Exists ? file.LastWriteTimeUtc.Ticks : 0);
        }
        // Refresh driver/device availability periodically, even without a restart.
        signature.Append('|').Append(DateTimeOffset.UtcNow.ToUnixTimeSeconds() / 600);
        var key = Convert.ToHexString(SHA256.HashData(Encoding.UTF8.GetBytes(signature.ToString())));
        var lazy = Shared.GetOrAdd(key, _ => new(() => new EncoderCapabilityService(this, runner).DetectAsync(CancellationToken.None)));
        try { return Capabilities = await lazy.Value.WaitAsync(ct); }
        catch { if (lazy.IsValueCreated && lazy.Value.IsFaulted) Shared.TryRemove(key, out _); throw; }
    }
}
