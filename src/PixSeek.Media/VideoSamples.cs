using System.Globalization;
using System.Text.Json;
using PixSeek.Core;

namespace PixSeek.Media;

/// <summary>One lossless reference reused at every q. Units are decoded frames, including margins.</summary>
internal sealed record VideoSamples(string Path, int Count, int Width, int Left, int Useful, double Fps, bool Entire)
{
    public int Frames => Width * Count;
    public double Seconds => Frames / Fps;
    public double UsefulSeconds => Count * Useful / Fps;
    public bool Includes(int index) => index % Width >= Left && index % Width < Left + Useful;

    public static async Task<VideoSamples> ExtractAsync(NativeTools tools, ProcessRunner runner,
        EncodingRequest request, VideoCalibration grid, string workspace, CancellationToken ct)
    {
        var media = request.Metadata;
        var fps = VideoCalibration.Fps(media);
        var duration = media.DurationMilliseconds / 1000d;
        var entire = duration <= 3;
        var left = entire ? 0 : (int)Math.Round(.5 * fps);
        var useful = Math.Max(1, (int)Math.Round(grid.Length * fps));
        var width = left + useful + (entire ? 0 : (int)Math.Round(.25 * fps));
        var total = media.FrameCount > 1 ? media.FrameCount : (int)Math.Round(duration * fps);
        var count = Math.Min(grid.Count, Math.Max(1,total / width));
        var starts = Enumerable.Range(0,count).Select(i =>
            Math.Clamp((int)Math.Round((i+.5)*total/count) - left - useful/2, 0, Math.Max(0,total-width))).ToArray();
        var primary = media.Technical.Streams.First(s => s.CodecType == "video" && !s.AttachedPicture);
        var rate = fps.ToString("0.########", CultureInfo.InvariantCulture);
        var rawBytes = width * (double)count * media.Width * media.Height * (media.Technical.BitDepth > 8 ? 3 : 1.5);
        var compressed = rawBytes > (OperatingSystem.IsAndroid() ? 128 : 1024) * 1024 * 1024;
        var path = System.IO.Path.Combine(workspace, compressed ? "reference.mkv" : "reference.y4m");
        var sequential = entire || media.Technical.Container is "mpeg" or "mpegts";
        while (true)
        {
            var args = new List<string> { "-nostdin","-v","error","-xerror","-y" };
            if (sequential)
            {
                args.AddRange(["-noautorotate","-i",request.SourcePath,"-map","0:" + primary.Index]);
                if (!entire)
                {
                    var select = string.Join('+',starts.Select(k => $"between(n,{k},{k+width-1})"));
                    args.AddRange(["-vf",$"select='{select}',settb=AVTB,setpts=N/({rate}*TB)"]);
                }
            }
            else
            {
                var graph = new System.Text.StringBuilder();
                for (var i = 0; i < count; i++)
                {
                    var seek = Math.Max(0,(starts[i]-.35)/fps);
                    args.AddRange(["-ss",seek.ToString("0.########",CultureInfo.InvariantCulture),
                        "-threads","2","-noautorotate","-i",request.SourcePath]);
                    graph.Append($"[{i}:{primary.Index}]trim=end_frame={width},setpts=PTS-STARTPTS[v{i}];");
                }
                for (var i = 0; i < count; i++) graph.Append($"[v{i}]");
                graph.Append($"concat=n={count}:v=1:a=0,settb=AVTB,setpts=N/({rate}*TB)[out]");
                args.AddRange(["-filter_complex",graph.ToString(),"-map","[out]"]);
            }
            args.AddRange(["-an","-fps_mode",entire ? "passthrough" : "cfr"]);
            if (!entire) args.AddRange(["-r",rate]);
            if (compressed) args.AddRange(["-c:v","ffv1","-level","3","-threads","4"]);
            else args.AddRange(["-strict","-1"]);
            args.Add(path);
            var result = await runner.RunAsync(tools.PathFor("ffmpeg"),args,ct);
            if (result.ExitCode == 0)
            {
                var probe = await runner.CheckedAsync(tools.PathFor("ffprobe"),
                    ["-v","error","-select_streams","v:0",..(compressed ? new[]{"-count_packets"} : Array.Empty<string>()),
                     "-show_entries","stream=duration_ts,nb_read_packets","-of","json",path],ct);
                using var info = JsonDocument.Parse(probe);
                var stream = info.RootElement.GetProperty("streams")[0];
                // YUV4MPEG2 has one tick per frame. Never rescan a multi-GB raw file.
                if (stream.TryGetProperty(compressed ? "nb_read_packets" : "duration_ts", out var frames) &&
                    int.TryParse(frames.ToString(),out var actual) && actual > 0)
                {
                    if (entire) return new(path,1,actual,0,actual,actual/duration,true);
                    if (actual == count*width) return new(path,count,width,left,useful,fps,false);
                }
            }
            if (sequential) throw new InvalidDataException("Extraction vidéo incomplète. " + result.StandardError);
            sequential = true;
        }
    }

    public async Task<long> UsefulBytesAsync(NativeTools tools, ProcessRunner runner, string output, CancellationToken ct)
    {
        var text = await runner.CheckedAsync(tools.PathFor("ffprobe"),
            ["-v","error","-select_streams","V:0","-show_entries","packet=pts,size","-of","json",output],ct);
        using var json = JsonDocument.Parse(text);
        // Packet order differs from display order with B frames.
        var packets = json.RootElement.GetProperty("packets").EnumerateArray()
            .Select(p => (Pts:p.GetProperty("pts").GetInt64(), Bytes:long.Parse(p.GetProperty("size").ToString(),CultureInfo.InvariantCulture)))
            .OrderBy(p => p.Pts).ToArray();
        if (packets.Length != Frames || packets.Zip(packets.Skip(1)).Any(pair => pair.First.Pts >= pair.Second.Pts))
            throw new InvalidDataException($"Essai désynchronisé ({packets.Length}/{Frames} images).");
        return packets.Where((_,i) => Includes(i)).Sum(p => p.Bytes);
    }
}
