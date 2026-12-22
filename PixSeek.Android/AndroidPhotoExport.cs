using System.Security.Cryptography;
using Android.Content;
using Android.Provider;
using PixSeek.Core;
using PixSeek.Mobile;
using AUri = Android.Net.Uri;
using Path = System.IO.Path;
using MediaType = PixSeek.Core.MediaType;
using Microsoft.Win32.SafeHandles;

namespace PixSeek.Android;

public sealed partial class AndroidPlatform : IMobilePhotoExporter
{
    private readonly SemaphoreSlim photoExportGate = new(1, 1);
    private static void RecoverVideoSnapshots(string cache)
    {
        var parent = Path.Combine(cache, "video-export");
        if (!Directory.Exists(parent)) return;
        try
        {
            foreach (var dir in Directory.EnumerateDirectories(parent))
            {
                if (!Guid.TryParseExact(Path.GetFileName(dir), "N", out _) ||
                    File.GetAttributes(dir).HasFlag(FileAttributes.ReparsePoint)) continue;
                var marker = Path.Combine(dir, ".video-snapshot");
                if (!File.Exists(marker)) continue;
                try
                {
                    using (File.Open(marker, FileMode.Open, FileAccess.Read, FileShare.None)) { }
                    Directory.Delete(dir, true);
                }
                catch (Exception e) when (e is IOException or UnauthorizedAccessException) { }
            }
        }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException) { }
    }

    public bool PhotoCompressionAvailable => NativePhotoCompressionBackend.Available;
    public bool IsChoosingPhotoDestination { get; private set; }
    public async Task<MobilePhotoExportSummary?> ExportPhotosAsync(IReadOnlyList<MediaFile> photos, CompressionPreset mode,
        IProgress<EncodingProgress> progress, CancellationToken ct)
    {
        var items = photos.ToArray();
        if (items.Length == 0) throw new ArgumentException("No media selected.");
        var picker = new Intent(Intent.ActionOpenDocumentTree);
        picker.AddFlags(ActivityFlags.GrantReadUriPermission | ActivityFlags.GrantWriteUriPermission |
            ActivityFlags.GrantPersistableUriPermission | ActivityFlags.GrantPrefixUriPermission);
        IReadOnlyList<string> selected;
        IsChoosingPhotoDestination = true;
        try { selected = await LaunchPickerAsync(picker, ct); }
        finally { IsChoosingPhotoDestination = false; }
        if (selected.Count == 0) return null;
        var tree = AUri.Parse(selected[0])!;
        var parent = DocumentsContract.BuildDocumentUriUsingTree(tree, DocumentsContract.GetTreeDocumentId(tree))!;
        await photoExportGate.WaitAsync(ct);
        KeepScreenOn(true);
        try
        {
            var results = new List<MobilePhotoExportItem>();
            for (var index = 0; index < items.Length; index++)
            {
                ct.ThrowIfCancellationRequested();
                var media = items[index];
                var video = media.MediaType == MediaType.Video;
                var paths = video ? new AndroidPaths(_activity, video: true) : Paths;
                var work = Path.Combine(paths.Cache, video ? "video-export" : "photo-export", Guid.NewGuid().ToString("N"));
                Directory.CreateDirectory(work);
                try
                {
                    using var lease = video
                        ? File.Create(Path.Combine(work, ".video-snapshot")) : null;
                    // SAF originals are only read. All native processing uses a private snapshot.
                    var source = Path.Combine(work, "source" + Path.GetExtension(media.FileName));
                    using (var input = OpenDocument(AUri.Parse(media.FullPath)!, false))
                    await using (var file = File.Create(source)) await input.CopyToAsync(file, ct);
                    var originalBytes = new FileInfo(source).Length;
                    var itemIndex = index;
                    string? candidate = null;
                    var message = "Original conserved.";
                    try
                    {
                        if (video)
                        {
                            var result = await Task.Run(() => AndroidVideoCompression.EncodeAsync(paths,source,work,mode,
                                new Progress<EncodingProgress>(p => progress.Report(new((itemIndex + p.Fraction) / items.Length,
                                    media.FileName))),ct),ct);
                            if (result.Status == "Converti") candidate = result.DestinationPath;
                            message = result.Verification;
                        }
                        else
                        {
                            var outcome = await NativePhotoCompressionBackend.RunAsync(source, work, mode,
                                new Progress<PhotoSearchProgress>(p => progress.Report(new((itemIndex + (p.Final ? .9 : .1 + .6 * p.Attempt / p.Maximum)) / items.Length,
                                    media.FileName))), ct);
                            candidate = outcome.Candidate?.Path;
                            message = outcome.Candidate == null ? outcome.StopReason : "SSIMULACRA2 " + outcome.Candidate.Score.ToString("0.##", System.Globalization.CultureInfo.InvariantCulture);
                        }
                    }
                    catch (Exception e) when (e is IOException or NotSupportedException or InvalidOperationException || video && e is not OperationCanceledException)
                    { message = e.Message; }
                    ct.ThrowIfCancellationRequested();
                    var chosen = candidate ?? source;
                    var extension = candidate != null ? (video ? ".mkv" : ".jxl") : Path.GetExtension(media.FileName);
                    var stem = Path.GetFileNameWithoutExtension(media.FileName.Replace('\\', '/'));
                    var name = (string.IsNullOrWhiteSpace(stem) ? "photo" : stem) + "-" + Guid.NewGuid().ToString("N")[..8] + extension;
                    var document = DocumentsContract.CreateDocument(_resolver, parent,
                        candidate != null ? (video ? "video/x-matroska" : "image/jxl") : _resolver.GetType(AUri.Parse(media.FullPath)!) ?? "application/octet-stream", name)
                        ?? throw new IOException("The destination cannot create a file.");
                    try
                    {
                        await using (var input = File.OpenRead(chosen))
                        using (var output = OpenDocument(document, true))
                        {
                            await input.CopyToAsync(output, ct); await output.FlushAsync(ct);
                        }
                        await using var expected = File.OpenRead(chosen);
                        using var exported = OpenDocument(document, false);
                        var a = await SHA256.HashDataAsync(expected, ct); var b = await SHA256.HashDataAsync(exported, ct);
                        if (!a.AsSpan().SequenceEqual(b)) throw new InvalidDataException("Export verification failed.");
                        results.Add(new(media.FileName, document.ToString(), originalBytes, new FileInfo(chosen).Length, candidate != null, message));
                    }
                    catch
                    {
                        // Only the just-created, uniquely named document is removed on failed publication.
                        try { DocumentsContract.DeleteDocument(_resolver, document); } catch (Exception) { }
                        throw;
                    }
                }
                catch (Exception e) when (e is IOException or UnauthorizedAccessException or Java.Lang.SecurityException)
                { results.Add(new(media.FileName, null, media.SizeBytes, media.SizeBytes, false, e.Message)); }
                finally
                {
                    try { Directory.Delete(work, true); } catch (IOException) { } catch (UnauthorizedAccessException) { }
                }
                progress.Report(new((index + 1d) / items.Length, media.FileName));
            }
            return new(results);
        }
        finally { KeepScreenOn(false); photoExportGate.Release(); }
    }
    private FileStream OpenDocument(AUri uri, bool write)
    {
        using var parcel = _resolver.OpenFileDescriptor(uri, write ? "w" : "r") ?? throw new IOException("Document cannot be opened.");
        var handle = new SafeFileHandle((nint)parcel.DetachFd(), true);
        try { return new FileStream(handle, write ? FileAccess.Write : FileAccess.Read, 65536, false); }
        catch { handle.Dispose(); throw; }
    }
}
