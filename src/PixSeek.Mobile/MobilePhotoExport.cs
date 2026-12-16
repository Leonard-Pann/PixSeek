using PixSeek.Core;

namespace PixSeek.Mobile;

public sealed record MobilePhotoExportItem(string Name, string? Destination, long OriginalBytes, long OutputBytes, bool Converted, string Message);
public sealed record MobilePhotoExportSummary(IReadOnlyList<MobilePhotoExportItem> Items)
{
    public int Exported => Items.Count(i => i.Destination != null);
    public int Converted => Items.Count(i => i.Destination != null && i.Converted);
    public long SavedBytes => Items.Where(i => i.Destination != null).Sum(i => i.OriginalBytes - i.OutputBytes);
}
public interface IMobilePhotoExporter
{
    bool PhotoCompressionAvailable { get; }
    bool IsChoosingPhotoDestination => false;
    Task<MobilePhotoExportSummary?> ExportPhotosAsync(IReadOnlyList<MediaFile> photos, CompressionPreset mode,
        IProgress<EncodingProgress> progress, CancellationToken ct);
}
