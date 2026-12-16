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
    public bool PhotoCompressionAvailable => NativePhotoCompressionBackend.Available;
    public bool IsChoosingPhotoDestination { get; private set; }
    public async Task<MobilePhotoExportSummary?> ExportPhotosAsync(IReadOnlyList<MediaFile> photos, CompressionPreset mode,
        IProgress<EncodingProgress> progress, CancellationToken ct)
    {
        var images = photos.Where(p => p.MediaType == MediaType.Image).ToArray();
        if (images.Length == 0) throw new ArgumentException("No photos selected.");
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
            for (var index = 0; index < images.Length; index++)
            {
                ct.ThrowIfCancellationRequested();
                var media = images[index];
                var work = Path.Combine(Paths.Cache, "photo-export", Guid.NewGuid().ToString("N"));
                Directory.CreateDirectory(work);
                try
                {
                    // SAF originals are only read. All native processing uses a private snapshot.
                    var source = Path.Combine(work, "source" + Path.GetExtension(media.FileName));
                    using (var input = OpenDocument(AUri.Parse(media.FullPath)!, false))
                    await using (var file = File.Create(source)) await input.CopyToAsync(file, ct);
                    var originalBytes = new FileInfo(source).Length;
                    var itemIndex = index;
                    PhotoEncodedCandidate? candidate = null;
                    var message = "Original conserved.";
                    try
                    {
                        var outcome = await NativePhotoCompressionBackend.RunAsync(source, work, mode,
                            new Progress<PhotoSearchProgress>(p => progress.Report(new((itemIndex + (p.Final ? .9 : .1 + .6 * p.Attempt / p.Maximum)) / images.Length,
                                media.FileName))), ct);
                        candidate = outcome.Candidate;
                        message = candidate == null ? outcome.StopReason : "SSIMULACRA2 " + candidate.Score.ToString("0.##", System.Globalization.CultureInfo.InvariantCulture);
                    }
                    catch (Exception e) when (e is IOException or NotSupportedException or InvalidOperationException)
                    { message = e.Message; }
                    ct.ThrowIfCancellationRequested();
                    var chosen = candidate?.Path ?? source;
                    var extension = candidate != null ? ".jxl" : Path.GetExtension(media.FileName);
                    var stem = Path.GetFileNameWithoutExtension(media.FileName.Replace('\\', '/'));
                    var name = (string.IsNullOrWhiteSpace(stem) ? "photo" : stem) + "-" + Guid.NewGuid().ToString("N")[..8] + extension;
                    var document = DocumentsContract.CreateDocument(_resolver, parent,
                        candidate != null ? "image/jxl" : _resolver.GetType(AUri.Parse(media.FullPath)!) ?? "application/octet-stream", name)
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
                progress.Report(new((index + 1d) / images.Length, media.FileName));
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
