using System.Runtime.InteropServices;
using PixSeek.Core;

namespace PixSeek.Mobile;

/// <summary>In-process native adapter. RunAsync owns one CPU worker for an entire photo.</summary>
public sealed class NativePhotoCompressionBackend(Action<string>? diagnostic = null) : IPhotoCompressionBackend
{
    private sealed record NativeRegion(PhotoNative.Image Encoded, PhotoNative.Image Evaluated, PhotoRectangle Crop);
    public static bool Available => PhotoNative.Available;
    public static Task<PhotoCompressionOutcome> RunAsync(string source, string workspace, CompressionPreset mode,
        IProgress<PhotoSearchProgress>? progress, CancellationToken ct, Action<string>? diagnostic = null) =>
        Task.Factory.StartNew(() => new PhotoCompressionEngine().CompressAsync(new NativePhotoCompressionBackend(diagnostic),
            source, workspace, mode, progress, ct).GetAwaiter().GetResult(), ct, TaskCreationOptions.LongRunning, TaskScheduler.Default);

    public Task<IPhotoCompressionSession> OpenAsync(string source, string workspace, CancellationToken ct)
    {
        ct.ThrowIfCancellationRequested();
        if (!Available) throw new NotSupportedException("Aucun encodeur compatible n'a été trouvé.");
        diagnostic?.Invoke("reading source");
        byte[] bytes;
        using (var input = File.OpenRead(source))
        {
            if (input.Length > 512L * 1024 * 1024) throw new NotSupportedException("Image trop volumineuse : original conservé.");
            bytes = new byte[checked((int)input.Length)]; input.ReadExactly(bytes);
            diagnostic?.Invoke("source bytes read");
        }
        diagnostic?.Invoke("source file closed");
        diagnostic?.Invoke("decoding source");
        var image = PhotoNative.Open(bytes);
        try
        {
            ct.ThrowIfCancellationRequested(); Directory.CreateDirectory(workspace);
            diagnostic?.Invoke("source information");
            return Task.FromResult<IPhotoCompressionSession>(new Session(image, bytes.LongLength, workspace, diagnostic));
        }
        catch { image.Dispose(); throw; }
    }
    private sealed class Session : IPhotoCompressionSession
    {
        private readonly PhotoNative.Image source;
        private readonly string workspace;
        private readonly List<NativeRegion> regions = [];
        private int sequence;
        private readonly Action<string>? diagnostic;
        public PhotoSourceInfo Source { get; }
        public IReadOnlyList<PhotoCodec> AvailableCodecs => [PhotoCodec.Jxl];
        public Session(PhotoNative.Image image, long bytes, string workspace, Action<string>? diagnostic)
        {
            source = image; this.workspace = workspace;
            this.diagnostic = diagnostic;
            var info = PhotoNative.Info(image, diagnostic);
            diagnostic?.Invoke("before source record");
            Source = new(checked((int)info.Width), checked((int)info.Height), bytes, info.Codec == 1,
                info.Supported == 0 ? "Image animée, métadonnées, profondeur ou taille non prises en charge : original conservé." : null);
            diagnostic?.Invoke("source record ready");
        }
        public Task PrepareRegionsAsync(IReadOnlyList<PhotoRegion> samples, CancellationToken ct)
        {
            diagnostic?.Invoke("preparing regions");
            if (samples.Count == 1) return Task.CompletedTask;
            foreach (var sample in samples)
            {
                ct.ThrowIfCancellationRequested();
                var encoded = PhotoNative.Crop(source, sample.Encoded);
                try { regions.Add(new(encoded, PhotoNative.Crop(encoded, sample.Evaluated), sample.Evaluated)); }
                catch { encoded.Dispose(); throw; }
            }
            return Task.CompletedTask;
        }
        public Task<PhotoTrialResult> EncodeAndMeasureAsync(PhotoCompressionSettings settings, double parameter,
            bool useRegions, bool reversibleJpeg, CancellationToken ct)
        {
            ct.ThrowIfCancellationRequested();
            if (settings.Codec != PhotoCodec.Jxl) throw new NotSupportedException("Encodeur mobile indisponible.");
            diagnostic?.Invoke("encoding trial");
            if (useRegions)
            {
                var minimum = double.PositiveInfinity;
                foreach (var region in regions)
                {
                    ct.ThrowIfCancellationRequested();
                    using var encoded = PhotoNative.Encode(region.Encoded, parameter, false);
                    using var decoded = PhotoNative.Open(encoded.Bytes());
                    using var cropped = PhotoNative.Crop(decoded, region.Crop);
                    minimum = Math.Min(minimum, PhotoNative.Score(region.Evaluated, cropped));
                }
                return Task.FromResult(new PhotoTrialResult(minimum));
            }
            using var buffer = PhotoNative.Encode(source, parameter, reversibleJpeg);
            diagnostic?.Invoke("trial encoded");
            if (reversibleJpeg) PhotoNative.VerifyJpeg(source, buffer);
            var bytes = buffer.Bytes();
            diagnostic?.Invoke("encoded buffer copied");
            using var candidate = PhotoNative.Open(bytes);
            diagnostic?.Invoke("candidate decoded");
            var valid = reversibleJpeg || PhotoNative.Verify(source, candidate);
            var issue = valid ? null : PhotoNative.Error;
            var score = PhotoNative.Score(source, candidate);
            diagnostic?.Invoke("candidate measured");
            ct.ThrowIfCancellationRequested();
            var path = Path.Combine(workspace, "candidate-" + sequence++ + ".jxl");
            File.WriteAllBytes(path, bytes);
            return Task.FromResult(new PhotoTrialResult(score, new(path, PhotoCodec.Jxl, parameter, score, bytes.LongLength, valid, reversibleJpeg, issue)));
        }
        public ValueTask DisposeAsync()
        {
            foreach (var region in regions) { region.Encoded.Dispose(); region.Evaluated.Dispose(); }
            source.Dispose(); return ValueTask.CompletedTask;
        }
    }
}

internal static class PhotoNative
{
    private const string Library = "pixseekphoto";
    private static readonly Lazy<bool> Present = new(() =>
    {
        try { return Abi() == 1; }
        catch (Exception e) when (e is DllNotFoundException or EntryPointNotFoundException or BadImageFormatException) { return false; }
    });
    public static bool Available => Present.Value;
    public static string Error => Marshal.PtrToStringUTF8(LastError()) ?? "Native photo operation failed.";
    internal sealed class ImageInfo
    {
        public uint Width, Height, Depth, ColorChannels, AlphaBits, Frames, Orientation, Codec, Supported;
    }
    private readonly ref struct Lease
    {
        private readonly NativeHandle owner;
        public nint Pointer { get; }
        public Lease(NativeHandle owner)
        {
            this.owner = owner;
            Pointer = owner.Pointer;
        }
        // All operations and disposal are serialized on the photo's single worker.
        public void Dispose() => GC.KeepAlive(owner);
    }
    internal abstract class NativeHandle(nint pointer) : IDisposable
    {
        private nint value = pointer;
        public bool IsInvalid => value == 0;
        public nint Pointer => value != 0 ? value : throw new ObjectDisposedException(GetType().Name);
        ~NativeHandle() => ReleaseOnce();
        public void Dispose() { ReleaseOnce(); GC.SuppressFinalize(this); }
        private void ReleaseOnce() { var handle = Interlocked.Exchange(ref value, 0); if (handle != 0) Release(handle); }
        protected abstract void Release(nint handle);
    }
    internal sealed class Image(nint pointer) : NativeHandle(pointer)
    { protected override void Release(nint handle) => Free(handle); }
    internal sealed class Buffer(nint pointer) : NativeHandle(pointer)
    {
        public unsafe byte[] Bytes()
        {
            using var lease = new Lease(this);
            var bytes = new byte[checked((int)BufferSize(lease.Pointer))];
            new ReadOnlySpan<byte>((void*)BufferData(lease.Pointer), bytes.Length).CopyTo(bytes);
            return bytes;
        }
        protected override void Release(nint handle) => FreeBuffer(handle);
    }
    public static unsafe Image Open(byte[] bytes)
    {
        Image image;
        fixed (byte* pointer = bytes) image = new Image(OpenNative((nint)pointer, (nuint)bytes.LongLength));
        if (!image.IsInvalid) return image;
        image.Dispose(); throw new NotSupportedException(Error);
    }
    public static unsafe ImageInfo Info(Image image, Action<string>? diagnostic = null)
    {
        diagnostic?.Invoke("before handle lease");
        using var lease = new Lease(image);
        diagnostic?.Invoke("before native info");
        uint* info = stackalloc uint[9];
        if (GetInfo(lease.Pointer, (nint)info) == 0) throw new InvalidDataException(Error);
        diagnostic?.Invoke("native info returned");
        var result = new ImageInfo { Width = info[0], Height = info[1], Depth = info[2], ColorChannels = info[3],
            AlphaBits = info[4], Frames = info[5], Orientation = info[6], Codec = info[7], Supported = info[8] };
        diagnostic?.Invoke("image information copied");
        return result;
    }
    public static Image Crop(Image source, PhotoRectangle rect)
    {
        using var lease = new Lease(source);
        var image = new Image(CropNative(lease.Pointer, rect.X, rect.Y, rect.Width, rect.Height));
        if (!image.IsInvalid) return image;
        image.Dispose(); throw new InvalidDataException(Error);
    }
    public static Buffer Encode(Image source, double distance, bool jpeg)
    {
        using var lease = new Lease(source);
        var buffer = new Buffer(EncodeNative(lease.Pointer, (float)distance, Math.Max(1, Math.Min(2, Environment.ProcessorCount)), jpeg ? 1 : 0));
        if (!buffer.IsInvalid) return buffer;
        buffer.Dispose(); throw new InvalidDataException(Error);
    }
    public static double Score(Image source, Image candidate)
    {
        using var a = new Lease(source); using var b = new Lease(candidate);
        var score = ScoreNative(a.Pointer, b.Pointer);
        if (!double.IsFinite(score)) throw new InvalidDataException(Error);
        return score;
    }
    public static bool Verify(Image source, Image candidate)
    { using var a = new Lease(source); using var b = new Lease(candidate); return VerifyNative(a.Pointer, b.Pointer) != 0; }
    public static void VerifyJpeg(Image source, Buffer buffer)
    { using var a = new Lease(source); using var b = new Lease(buffer); if (VerifyJpegNative(a.Pointer, b.Pointer) == 0) throw new InvalidDataException(Error); }
    [DllImport(Library, EntryPoint = "pxp_abi", CallingConvention = CallingConvention.Cdecl)] private static extern uint Abi();
    [DllImport(Library, EntryPoint = "pxp_error", CallingConvention = CallingConvention.Cdecl)] private static extern nint LastError();
    [DllImport(Library, EntryPoint = "pxp_open", CallingConvention = CallingConvention.Cdecl)] private static extern nint OpenNative(nint data, nuint count);
    [DllImport(Library, EntryPoint = "pxp_free", CallingConvention = CallingConvention.Cdecl)] private static extern void Free(nint handle);
    [DllImport(Library, EntryPoint = "pxp_info", CallingConvention = CallingConvention.Cdecl)] private static extern int GetInfo(nint handle, nint info);
    [DllImport(Library, EntryPoint = "pxp_crop", CallingConvention = CallingConvention.Cdecl)] private static extern nint CropNative(nint handle, int x, int y, int width, int height);
    [DllImport(Library, EntryPoint = "pxp_encode", CallingConvention = CallingConvention.Cdecl)] private static extern nint EncodeNative(nint handle, float distance, int threads, int jpeg);
    [DllImport(Library, EntryPoint = "pxb_data", CallingConvention = CallingConvention.Cdecl)] private static extern nint BufferData(nint buffer);
    [DllImport(Library, EntryPoint = "pxb_size", CallingConvention = CallingConvention.Cdecl)] private static extern nuint BufferSize(nint buffer);
    [DllImport(Library, EntryPoint = "pxb_free", CallingConvention = CallingConvention.Cdecl)] private static extern void FreeBuffer(nint buffer);
    [DllImport(Library, EntryPoint = "pxp_score", CallingConvention = CallingConvention.Cdecl)] private static extern double ScoreNative(nint source, nint candidate);
    [DllImport(Library, EntryPoint = "pxp_verify", CallingConvention = CallingConvention.Cdecl)] private static extern int VerifyNative(nint source, nint candidate);
    [DllImport(Library, EntryPoint = "pxp_verify_jpeg", CallingConvention = CallingConvention.Cdecl)] private static extern int VerifyJpegNative(nint source, nint buffer);
}
