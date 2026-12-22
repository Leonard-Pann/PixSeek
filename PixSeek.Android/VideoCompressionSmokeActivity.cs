#if VIDEO_COMPRESSION_SMOKE
using Android.App;
using Android.OS;
using PixSeek.Core;
using System.Text.Json;
using Path = System.IO.Path;

namespace PixSeek.Android;

[Activity(Name = "app.pixseek.videotest.VideoCompressionSmokeActivity", Exported = true)]
public sealed class VideoCompressionSmokeActivity : Activity
{
    protected override void OnCreate(Bundle? state)
    {
        base.OnCreate(state);
        var paths = new AndroidPaths(this, video: true);
        _ = Task.Run(async () =>
        {
            var report = Path.Combine(paths.Cache,"video-test.json");
            File.Delete(report);
            var work = Directory.CreateDirectory(Path.Combine(paths.Cache, "video-smoke-" + Guid.NewGuid().ToString("N"))).FullName;
            try
            {
                var source = Path.Combine(paths.Cache,"input.mp4");
                if (!File.Exists(source))
                {
                    source = Path.Combine(work,"input.y4m");
                    using var file = File.Create(source);
                    file.Write("YUV4MPEG2 W480 H270 F24:1 Ip A1:1 C420jpeg\n"u8);
                    var frame = new byte[480 * 270 * 3 / 2];
                    Array.Fill(frame,(byte)128);
                    for (var n = 0; n < 144; n++)
                    {
                        for (var i = 0; i < 480 * 270; i++)
                            frame[i] = (byte)(16 + (i % 480 + i / 480 + n*3) % 220);
                        file.Write("FRAME\n"u8);
                        file.Write(frame);
                    }
                }
                var result = await AndroidVideoCompression.EncodeAsync(paths,source,work,CompressionPreset.Quality,
                    new Progress<EncodingProgress>(),default);
                File.WriteAllText(report,JsonSerializer.Serialize(result));
            }
            catch (Exception ex) { File.WriteAllText(report,JsonSerializer.Serialize(new { Error=ex.ToString() })); }
            finally { Directory.Delete(work,true); }
        });
    }
}
#endif
