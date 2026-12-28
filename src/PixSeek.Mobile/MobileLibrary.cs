using System.Text.Json;
using System.Collections.Concurrent;
using PixSeek.AI;
using PixSeek.Core;
using PixSeek.Infrastructure;

namespace PixSeek.Mobile;

/// <summary>Foreground mobile pipeline. Two independent workers keep thumbnails and face work
/// responsive while the semantic encoder is running. Persistent signatures resume interrupted work.</summary>
public sealed class MobileLibrary(IMobilePlatform platform, LibraryDatabase db, PeopleRepository people,
    ModelManager models, MobileEmbeddingService embeddings, FaceEmbeddingService faces)
{
    private readonly SemaphoreSlim _scan = new(1), _sourcesGate = new(1);
    private readonly JobControl _control = new();
    private CancellationTokenSource? _lifetime;
    private Task _running = Task.CompletedTask;
    private volatile bool _refreshRequested;
    private (int Count, string? First) _lastIssues;
    private bool _reportedEmptySelection;
    public event Action<int, string>? ScanIssues;
    public event Action? EmptySelection;
    public event Action<WorkProgress>? Progress;
    public event Action? Changed;
    public event Action<string>? Error;
    public bool IsBusy { get; private set; }
    public bool IsPaused { get; private set; }
    public int FrameInterval { get; set; } = 10;
    public int MaxFrames { get; set; } = 24;
    private string SourcesFile => Path.Combine(platform.Paths.Data, "sources.json");

    public IReadOnlyList<MobileSource> Sources()
    {
        try { return JsonSerializer.Deserialize<MobileSource[]>(File.ReadAllText(SourcesFile)) ?? []; }
        catch (Exception e) when (e is IOException or JsonException) { return []; }
    }
    public async Task AddAsync(MobileSource source, CancellationToken ct)
    {
        await _sourcesGate.WaitAsync(ct);
        try
        {
            var sources = Sources().ToList();
            var previous = sources.FindIndex(s => s.Uri == source.Uri);
            if (previous >= 0 && source.Kind == "selection")
                sources[previous] = source with { Items = (sources[previous].Items ?? []).Concat(source.Items ?? []).Distinct().ToArray() };
            else if (previous >= 0) sources[previous] = source;
            else sources.Add(source);
            await SaveSourcesAsync(sources, ct);
        }
        finally { _sourcesGate.Release(); }
        await db.AddContentSourceAsync(source.Uri, source.Name, true, ct);
        if (source.Kind == "gallery") _reportedEmptySelection = false;
        QueueScan();
    }
    public async Task RemoveAsync(LibraryFolder folder, CancellationToken ct)
    {
        await _scan.WaitAsync(ct);
        try
        {
            await _sourcesGate.WaitAsync(ct);
            try { await SaveSourcesAsync(Sources().Where(s => s.Uri != folder.Path).ToArray(), ct); }
            finally { _sourcesGate.Release(); }
            await db.RemoveContentSourceAsync(folder.Id, ct);
            await people.PruneAsync(ct);
            Changed?.Invoke();
        }
        finally { _scan.Release(); }
    }
    private async Task SaveSourcesAsync(IEnumerable<MobileSource> sources, CancellationToken ct)
    {
        var temp = SourcesFile + ".partial";
        await File.WriteAllTextAsync(temp, JsonSerializer.Serialize(sources), ct);
        File.Move(temp, SourcesFile, true);
    }
    public void Start()
    {
        if (_lifetime is { IsCancellationRequested: false }) { QueueScan(); return; }
        _lifetime?.Dispose(); _lifetime = new();
        var token = _lifetime.Token;
        _running = Task.Run(() => MonitorAsync(token));
    }
    public void QueueScan() { _refreshRequested = true; }
    public void TogglePause() { IsPaused = !IsPaused; if (IsPaused) _control.Pause(); else _control.Resume(); }
    public void Stop() { _lifetime?.Cancel(); _control.Resume(); IsPaused = false; }
    public Task Completion => _running;
    private async Task MonitorAsync(CancellationToken ct)
    {
        try
        {
            // MobileViewModel initializes the database once before starting the monitor.
            // Returning from a picker must not reconfigure a live vector index.
            _refreshRequested = true;
            var lastScan = DateTime.MinValue;
            while (!ct.IsCancellationRequested)
            {
                if (_refreshRequested || DateTime.UtcNow - lastScan >= TimeSpan.FromMinutes(1))
                {
                    _refreshRequested = false;
                    try { await ScanAsync(ct); }
                    catch (OperationCanceledException) when (ct.IsCancellationRequested) { throw; }
                    catch (Exception e) { Error?.Invoke(e.Message); }
                    lastScan = DateTime.UtcNow;
                }
                await Task.Delay(1000, ct);
            }
        }
        catch (OperationCanceledException) { }
        catch (Exception e) { Error?.Invoke(e.Message); }
    }
    // Read the links once per source. Reopening SQLite and its native extensions for
    // every unchanged photo on each foreground resume is costly on a large gallery.
    private async Task<Dictionary<string, MediaFile>> ReadLinkedAsync(long folderId, HashSet<long> scanned, CancellationToken ct)
    {
        await using var connection = await db.OpenAsync(ct);
        using var command = connection.CreateCommand();
        command.CommandText = """
            SELECT m.Id, m.Payload, m.IndexedVersion, f.Signature
            FROM MediaSource s JOIN MediaFile m ON m.Id=s.MediaFileId
            LEFT JOIN FaceScan f ON f.MediaFileId=m.Id AND f.Status='Complete'
            WHERE s.LibraryFolderId=$id AND m.Status!='Absent'
            """;
        command.Parameters.AddWithValue("$id", folderId);
        await using var reader = await command.ExecuteReaderAsync(ct);
        var known = new Dictionary<string, MediaFile>(StringComparer.Ordinal);
        while (await reader.ReadAsync(ct))
        {
            ct.ThrowIfCancellationRequested();
            var file = JsonSerializer.Deserialize<MediaFile>(reader.GetString(1))! with
            {
                Id = reader.GetInt64(0),
                IndexedVersion = reader.IsDBNull(2) ? null : reader.GetString(2)
            };
            known.Add(file.FullPath, file);
            if (!reader.IsDBNull(3) && reader.GetString(3) == PeopleRepository.Signature(file, faces.Version))
                scanned.Add(file.Id);
        }
        return known;
    }

    private async Task ScanAsync(CancellationToken ct)
    {
        await _scan.WaitAsync(ct);
        IsBusy = true;
        try
        {
            var work = new List<MediaFile>();
            var scanned = new HashSet<long>();
            var issues = new ConcurrentDictionary<long, string>();
            void RecordIssue(MediaFile media, Exception ex)
            {
                ct.ThrowIfCancellationRequested();
                issues.TryAdd(media.Id, media.FileName + " · " + ex.Message);
            }
            var folders = await db.FoldersAsync(ct);
            foreach (var source in Sources())
            {
                await _control.WaitAsync(ct);
                var folder = folders.FirstOrDefault(f => f.Path == source.Uri) ?? await db.AddContentSourceAsync(source.Uri, source.Name, true, ct);
                try
                {
                    var found = await platform.EnumerateAsync(source, folder.Recursive, ct);
                    if (source.Kind == "gallery")
                    {
                        var empty = platform.LimitedAccess && found.Count == 0;
                        if (empty && !_reportedEmptySelection) EmptySelection?.Invoke();
                        _reportedEmptySelection = empty;
                    }
                    var present = new HashSet<string>(StringComparer.Ordinal);
                    var known = await ReadLinkedAsync(folder.Id, scanned, ct);
                    foreach (var item in found)
                    {
                        ct.ThrowIfCancellationRequested();
                        if (!present.Add(item.Uri)) continue;
                        var linked = known.TryGetValue(item.Uri, out var old);
                        old ??= await db.FindAsync(item.Uri, ct);
                        if (old != null && old.SizeBytes == item.Size && old.LastModifiedAt == item.Modified && old.Status != "Absent")
                        {
                            if (!linked) await db.LinkContentMediaAsync(old.Id, folder.Id, ct);
                            work.Add(old); continue;
                        }
                        if (present.Count == 1 || present.Count % 50 == 0)
                        {
                            await _control.WaitAsync(ct);
                            Progress?.Invoke(new(source.Name, present.Count - 1, found.Count, (present.Count - 1d) / found.Count));
                        }
                        if (old != null) scanned.Remove(old.Id);
                        if (old != null) await db.InvalidateVectorsAsync(old.Id, ct);
                        var media = new MediaFile { FullPath = item.Uri, DisplayName = item.Name, LibraryFolderId = folder.Id, SizeBytes = item.Size,
                            MediaType = item.Type, LastModifiedAt = item.Modified, Width = item.Width, Height = item.Height,
                            DurationMilliseconds = item.Duration, Status = "Découvert" };
                        var saved = await db.SaveMediaAsync(media, ct);
                        await db.LinkContentMediaAsync(saved.Id, folder.Id, ct);
                        work.Add(saved);
                        if (work.Count % 100 == 0) Changed?.Invoke();
                    }
                    await db.ReconcileContentSourceAsync(folder.Id, present, ct);
                    await db.SetFolderStatusAsync(folder.Id, "Prêt", ct);
                }
                catch (Exception e) when (e is not OperationCanceledException)
                {
                    ct.ThrowIfCancellationRequested();
                    await db.SetFolderStatusAsync(folder.Id, e.Message, ct);
                    Error?.Invoke(source.Name + ": " + e.Message);
                }
            }
            work = work.DistinctBy(m => m.Id).ToList();
            Changed?.Invoke();
            // Each worker reads the same immutable snapshot, one item at a time. If a
            // decoder fails, no producer can remain blocked on an abandoned channel.
            var thumbnailTask = Task.Run(async () =>
            {
                foreach (var media in work)
                {
                    ct.ThrowIfCancellationRequested();
                    await _control.WaitAsync(ct);
                    try
                    {
                        if (File.Exists(media.ThumbnailPath)) continue;
                        var path = await platform.ThumbnailAsync(media, ct);
                        await db.UpdateThumbnailAsync(media.Id, path, ct);
                        Changed?.Invoke();
                    }
                    catch (Exception e) when (e is not OperationCanceledException) { RecordIssue(media, e); }
                }
            }, ct);
            var faceTask = Task.Run(async () =>
            {
                foreach (var media in work)
                {
                    ct.ThrowIfCancellationRequested();
                    await _control.WaitAsync(ct);
                    if (media.MediaType != MediaType.Image) continue;
                    try
                    {
                        if (scanned.Contains(media.Id)) continue;
                        var detected = await faces.DetectAsync(media.FullPath, ct);
                        await people.SaveFacesAsync(media, detected, faces.Version, ct);
                    }
                    catch (Exception e) when (e is not OperationCanceledException)
                    {
                        RecordIssue(media, e);
                    }
                }
            }, ct);
            var completed = 0;
            var pending = work.Where(m => m.IndexedVersion != models.Version).ToArray();
            try
            {
                foreach (var media in pending)
                {
                    ct.ThrowIfCancellationRequested();
                    await _control.WaitAsync(ct);
                    Progress?.Invoke(new(media.FileName, completed, pending.Length, completed / (double)pending.Length));
                    try
                    {
                        var vectors = new List<FrameVector>();
                        if (media.MediaType == MediaType.Image)
                            vectors.Add(new(0, media.ThumbnailPath, await embeddings.GenerateImageEmbeddingAsync(media.FullPath, ct)));
                        else
                            foreach (var timestamp in VideoSampling.Timestamps(media.DurationMilliseconds, FrameInterval, MaxFrames))
                            {
                                var frame = await platform.VideoFrameAsync(media, timestamp, ct);
                                vectors.Add(new(timestamp, frame, await embeddings.GenerateImageEmbeddingAsync(frame, ct)));
                            }
                        await db.SaveVectorsAsync(media, models.Version, vectors, ct);
                        Changed?.Invoke();
                    }
                    catch (Exception e) when (e is not OperationCanceledException) { RecordIssue(media, e); }
                    completed++;
                }
            }
            finally { await Task.WhenAll(thumbnailTask, faceTask); }
            await people.PruneAsync(ct);
            Changed?.Invoke();
            var first = issues.OrderBy(i => i.Key).FirstOrDefault().Value;
            if (first != null && _lastIssues != (issues.Count, first)) ScanIssues?.Invoke(issues.Count, first);
            _lastIssues = (issues.Count, first);
        }
        finally { IsBusy = false; _scan.Release(); Progress?.Invoke(new("", 0, 0, 1)); }
    }
}
