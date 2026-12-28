using CommunityToolkit.Mvvm.ComponentModel;
using CommunityToolkit.Mvvm.Input;
using PixSeek.Core;

namespace PixSeek.Mobile;

public partial class MobileViewModel
{
    [ObservableProperty] private int _photoModeIndex = 1;
    [ObservableProperty] private bool _isCompressingPhotos;
    [ObservableProperty] private double _photoExportProgress;
    [ObservableProperty] private string _photoExportStatus = "";
    private IReadOnlyList<MediaFile> photoSelection = [];
    private CancellationTokenSource? photoExportCancellation;
    private TaskCompletionSource? photoExportCompletion;
    private bool foreground = true;
    public bool CompressionOpen => Panel == "compression";
    public bool PhotoCompressionSupported => Platform is IMobilePhotoExporter { PhotoCompressionAvailable: true };

    [RelayCommand] private void OpenPhotoCompression()
    {
        if (!PhotoCompressionSupported || IsCompressingPhotos) return;
        photoSelection = (ViewerOpen ? new[] { _viewerResults[_viewerIndex].Media } : _visible.Where(r => _selection.Contains(r.Media.Id)).Select(r => r.Media))
            .ToArray();
        if (photoSelection.Count == 0) { Error = Text["SelectPhotos"]; return; }
        CloseViewer(); PhotoExportStatus = Text["CompressPhotos"] + " · " + photoSelection.Count; PhotoExportProgress = 0;
        Panel = "compression";
    }
    [RelayCommand] private async Task StartPhotoCompressionAsync()
    {
        if (IsCompressingPhotos || photoSelection.Count == 0 || Platform is not IMobilePhotoExporter exporter) return;
        IsCompressingPhotos = true;
        photoExportCancellation = CancellationTokenSource.CreateLinkedTokenSource(_lifetime.Token);
        photoExportCompletion = new(TaskCreationOptions.RunContinuationsAsynchronously);
        try
        {
            Library.Stop(); await Library.Completion;
            var result = await exporter.ExportPhotosAsync(photoSelection, (CompressionPreset)Math.Clamp(PhotoModeIndex, 0, 2),
                new Progress<EncodingProgress>(p =>
                {
                    if (!IsCompressingPhotos || p.Fraction >= 1) return;
                    PhotoExportProgress = p.Fraction * 100; PhotoExportStatus = p.Message;
                }), photoExportCancellation.Token);
            if (result != null)
            {
                PhotoExportProgress = 100;
                PhotoExportStatus = string.Format(Text["PhotoExportSummary"], result.Exported, result.Converted,
                    result.SavedBytes / 1048576d, result.Items.Count - result.Exported);
                if (result.Items.Any(i => i.Destination == null)) Error = string.Join("\n", result.Items.Where(i => i.Destination == null).Select(i => i.Name + ": " + i.Message));
            }
        }
        catch (OperationCanceledException) { PhotoExportStatus = Text["ExportCancelled"]; }
        catch (Exception e) { Error = e.Message; }
        finally
        {
            IsCompressingPhotos = false; photoExportCancellation.Dispose(); photoExportCancellation = null;
            photoExportCompletion.TrySetResult();
            if (foreground && !_lifetime.IsCancellationRequested) Library.Start();
        }
    }
    [RelayCommand] private void CancelPhotoCompression() => photoExportCancellation?.Cancel();
}
