using System.Text;

namespace PixSeek.Media;

/// <summary>Keep a locked pointer in the app cache while encoding on the destination volume.</summary>
public sealed class VideoWorkspace : IDisposable
{
    private readonly FileStream lease;
    private readonly string workspace;

    internal VideoWorkspace(string cache, string directory)
    {
        workspace = directory;
        var folder = Directory.CreateDirectory(Path.Combine(cache, "video-work"));
        lease = new FileStream(Path.Combine(folder.FullName, Path.GetFileName(directory)),
            FileMode.CreateNew, FileAccess.Write, FileShare.None);
        try
        {
            lease.Write(Encoding.UTF8.GetBytes(directory));
            lease.Flush(true);
        }
        catch { lease.Dispose(); throw; }
    }

    public void Dispose()
    {
        lease.Dispose();
        if (!Directory.Exists(workspace)) TryDelete(lease.Name);
    }

    public static void Recover(string cache)
    {
        var folder = Path.Combine(cache, "video-work");
        if (!Directory.Exists(folder)) return;
        try
        {
            foreach (var file in Directory.EnumerateFiles(folder, ".pixseek-compression-*"))
            {
                try
                {
                    var name = Path.GetFileName(file);
                    if (!Guid.TryParseExact(name[".pixseek-compression-".Length..], "N", out _) ||
                        new FileInfo(file) is { LinkTarget: not null } or { Length: > 65536 }) continue;
                    using (var stream = File.Open(file, FileMode.Open, FileAccess.Read, FileShare.None))
                    using (var reader = new StreamReader(stream))
                    {
                        var path = reader.ReadToEnd();
                        if (!Path.IsPathFullyQualified(path) || Path.GetFileName(path) != name) continue;
                        if (Directory.Exists(path))
                        {
                            if (new DirectoryInfo(path).Attributes.HasFlag(FileAttributes.ReparsePoint)) continue;
                            // No recursive deletion, even when the destination is a removable drive.
                            foreach (var item in Directory.EnumerateFiles(path))
                            {
                                var leaf = Path.GetFileName(item);
                                if (leaf is "reference.y4m" or "reference.mkv" or "verified.mkv" or "scores.json"
                                    || NativeTools.VmafModels.Contains(leaf)
                                    || leaf.StartsWith("trial-", StringComparison.Ordinal) && leaf.EndsWith(".mkv", StringComparison.Ordinal)
                                       && Guid.TryParseExact(leaf[6..^4], "N", out _))
                                    File.Delete(item);
                            }
                            Directory.Delete(path);
                        }
                    }
                    TryDelete(file);
                }
                catch (Exception e) when (e is IOException or UnauthorizedAccessException or ArgumentException) { }
            }
        }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException) { }
    }

    private static void TryDelete(string file)
    {
        try { File.Delete(file); }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException) { }
    }
}
