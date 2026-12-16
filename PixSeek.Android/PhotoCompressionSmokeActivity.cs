#if PHOTO_COMPRESSION_SMOKE
using System.Text.Json;
using Android.App;
using Android.OS;
using PixSeek.Core;
using PixSeek.Mobile;

namespace PixSeek.Android;

// Explicit opt-in Debug build only. Uses bundled synthetic fixtures, never library media.
[Activity(Name = "app.pixseek.mobile.PhotoCompressionSmokeActivity", Exported = true)]
public sealed class PhotoCompressionSmokeActivity : Activity
{
    protected override void OnCreate(Bundle? state)
    {
        base.OnCreate(state);
        File.WriteAllText(System.IO.Path.Combine(CacheDir!.AbsolutePath, "photo-smoke-state.txt"), "activity created");
        // This plain test Activity does not host Avalonia's dispatcher; keep all awaits off it.
        var cache = CacheDir.AbsolutePath;
        File.Delete(System.IO.Path.Combine(cache, "photo-smoke.json"));
        var fixtures = new Dictionary<string, byte[]>();
        foreach (var name in Assets!.List("photo-smoke")!)
        {
            var nativeCopy = System.IO.Path.Combine(cache, "fixture-" + name);
            AndroidAssetCopy.Copy(Assets, "photo-smoke/" + name, nativeCopy);
            fixtures.Add(name, File.ReadAllBytes(nativeCopy));
        }
        new Handler(Looper.MainLooper!).Post(() =>
        {
            File.WriteAllText(System.IO.Path.Combine(cache, "photo-smoke-state.txt"), "dispatching test");
            _ = Task.Run(() => RunAsync(cache, fixtures)).ContinueWith(t =>
            {
                if (t.Exception != null) File.WriteAllText(System.IO.Path.Combine(cache, "photo-smoke-state.txt"), t.Exception.ToString());
            }, TaskScheduler.Default);
            File.WriteAllText(System.IO.Path.Combine(cache, "photo-smoke-state.txt"), "test queued");
        });
    }
    private async Task RunAsync(string cache, IReadOnlyDictionary<string, byte[]> fixtures)
    {
        var records = new List<object>();
        var root = System.IO.Path.Combine(cache, "photo-smoke");
        Directory.CreateDirectory(root);
        void State(string value) => File.WriteAllText(System.IO.Path.Combine(cache, "photo-smoke-state.txt"), value);
        try
        {
            State("started; fixtures " + fixtures.Count);
            foreach (var fixture in fixtures.Keys)
            foreach (var mode in new[] { CompressionPreset.PerceptualLossless, CompressionPreset.Quality, CompressionPreset.BestCompression })
            {
                var work = System.IO.Path.Combine(root, fixture + "-" + (int)mode);
                Directory.CreateDirectory(work);
                var source = System.IO.Path.Combine(work, fixture);
                State("copy " + fixture);
                File.WriteAllBytes(source, fixtures[fixture]);
                State("native available " + NativePhotoCompressionBackend.Available);
                State("clock " + System.Diagnostics.Stopwatch.GetTimestamp());
                var outcome = await NativePhotoCompressionBackend.RunAsync(source, work, mode, null, default, State).ConfigureAwait(false);
                State("completed " + fixture + " " + mode);
                records.Add(new { fixture, mode = mode.ToString(), outcome.RegionCount, outcome.StopReason,
                    attempts = outcome.Trials.Count, trials = outcome.Trials, outcome.Issues,
                    converted = outcome.Candidate != null, outcome.Candidate, elapsed = outcome.Elapsed.TotalSeconds });
                File.WriteAllText(System.IO.Path.Combine(cache, "photo-smoke.json"), JsonSerializer.Serialize(new { running = true, records }));
            }
            File.WriteAllText(System.IO.Path.Combine(cache, "photo-smoke.json"), JsonSerializer.Serialize(new { running = false, records }));
        }
        catch (Exception e)
        {
            State("ERROR");
            var error = e.GetType().FullName ?? "UnknownException";
            State(error);
            File.WriteAllText(System.IO.Path.Combine(cache, "photo-smoke.json"), "{\"running\":false,\"error\":\"" + error + "\"}");
        }
        finally { RunOnUiThread(Finish); }
    }
}
#endif
