using Android.App;
using Android.Runtime;
using Avalonia;
using Avalonia.Android;
using PixSeek.Mobile;

namespace PixSeek.Android;
[Application]
#if PHOTO_COMPRESSION_SMOKE
public sealed class MainApplication(nint handle, JniHandleOwnership ownership) : global::Android.App.Application(handle, ownership) { }
#else
public sealed class MainApplication(nint handle, JniHandleOwnership ownership) : AvaloniaAndroidApplication<MobileApp>(handle, ownership)
{
    public override void OnCreate()
    {
        // Skia creates shared handles recursively on Android. Its supported factory hook lets
        // us use the same reentrant semantics as its Windows lock, before Avalonia initializes.
        SkiaSharp.Internals.PlatformLock.Factory = () => new SkiaHandleLock();
        base.OnCreate();
    }
    private sealed class SkiaHandleLock : SkiaSharp.Internals.IPlatformLock
    {
        private readonly object gate = new();
        public void EnterReadLock() => Monitor.Enter(gate);
        public void ExitReadLock() => Monitor.Exit(gate);
        public void EnterWriteLock() => Monitor.Enter(gate);
        public void ExitWriteLock() => Monitor.Exit(gate);
        public void EnterUpgradeableReadLock() => Monitor.Enter(gate);
        public void ExitUpgradeableReadLock() => Monitor.Exit(gate);
    }
    protected override AppBuilder CustomizeAppBuilder(AppBuilder builder) => base.CustomizeAppBuilder(builder).WithInterFont();
}
#endif
