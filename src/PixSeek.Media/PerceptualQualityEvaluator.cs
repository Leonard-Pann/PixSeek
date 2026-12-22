using System.Text.Json;
using PixSeek.Core;

namespace PixSeek.Media;

public sealed class PerceptualQualityEvaluator(NativeTools tools, ProcessRunner runner)
{
    public static string Model(MediaMetadata source)
    {
        var hfr = VideoCalibration.Fps(source) >= 50 ? "_hfr" : "";
        var view = Math.Min(source.Width, source.Height) > 1080 ? "1d5h_2160" : "3d0h";
        return $"vmaf_v1.0.16{hfr}_{view}.json";
    }

    // Only local relative names in the filter graph. Drive letters and user paths are not filter syntax.
    private static void Stage(string name, string workspace)
    {
        var path = Path.Combine(workspace, name);
        if (File.Exists(path)) return;
        using var model = typeof(PerceptualQualityEvaluator).Assembly.GetManifestResourceStream("Vmaf." + name)
            ?? throw new FileNotFoundException(name);
        using var output = File.Create(path);
        model.CopyTo(output);
    }

    public async Task<double[]> ScoresAsync(string reference, string candidate, string workspace, string model,
        int width, int height, int expected, CancellationToken ct)
    {
        Stage(model,workspace);
        var log = Path.Combine(workspace, "scores.json");
        File.Delete(log);
        var threads = Math.Clamp(Environment.ProcessorCount - 1, 1, OperatingSystem.IsAndroid() ? 3 : 10);
        // FFmpeg timestamps can differ at the millisecond boundary after Matroska muxing.
        // Match by presentation index after verifying the number of decoded frames.
        var normalize = $"scale={width}:{height}:flags=bicubic,settb=1/1000,setpts=N";
        var graph = $"[0:V:0]{normalize}[d];[1:V:0]{normalize}[r];" +
            $"[d][r]libvmaf=model=path={model}:log_fmt=json:log_path=scores.json:n_threads={threads}:shortest=1";
        await runner.CheckedAsync(tools.MetricExecutable,
            ["-nostdin","-v","error","-xerror","-noautorotate","-i",candidate,"-noautorotate","-i",reference,
             "-filter_complex",graph,"-an","-fps_mode","passthrough","-f","null","-"], ct,
            timeout: TimeSpan.FromMinutes(30), workingDirectory: workspace);
        await using var stream = File.OpenRead(log);
        using var json = await JsonDocument.ParseAsync(stream, cancellationToken:ct);
        var frames = json.RootElement.GetProperty("frames");
        if (frames.GetArrayLength() != expected) throw new InvalidDataException($"VMAF : {frames.GetArrayLength()} images sur {expected}.");
        var scores = new double[expected];
        var index = 0;
        foreach (var f in frames.EnumerateArray())
        {
            if (f.GetProperty("frameNum").GetInt32() != index) throw new InvalidDataException("Séquence VMAF discontinue.");
            var value = f.GetProperty("metrics").GetProperty("vmaf").GetDouble();
            if (!double.IsFinite(value)) throw new InvalidDataException("Score VMAF non fini.");
            scores[index++] = Math.Clamp(value, 0, 100);
        }
        return scores;
    }

    public static (int Width, int Height) EvaluationSize(MediaMetadata source)
    {
        var edge = Math.Min(source.Width, source.Height) <= 1080 ? 1080 : 2160;
        var sar = FfprobeService.Rational(source.Technical.SampleAspectRatio);
        var ratio = source.Width / (double)Math.Max(1, source.Height) * (sar is > 0 ? sar.Value : 1);
        return source.Width >= source.Height ? (Math.Max(2, (int)Math.Round(edge * ratio / 2) * 2), edge)
            : (edge, Math.Max(2, (int)Math.Round(edge / ratio / 2) * 2));
    }
}
