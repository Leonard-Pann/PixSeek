using System.Runtime.InteropServices;
using Android.Content.Res;

namespace PixSeek.Android;

/// <summary>Streams compressed APK assets through the NDK without Java byte-array round trips.</summary>
internal static class AndroidAssetCopy
{
    public static void Copy(AssetManager assets, string name, string destination)
    {
        if (CopyNative(global::Android.Runtime.JNIEnv.Handle, assets.Handle, name, destination) != 0) return;
        throw new IOException(Marshal.PtrToStringUTF8(Error()) ?? "Bundled asset copy failed.");
    }
    [DllImport("pixseekphoto", EntryPoint = "pxp_copy_asset", CallingConvention = CallingConvention.Cdecl)]
    private static extern int CopyNative(nint environment, nint manager,
        [MarshalAs(UnmanagedType.LPUTF8Str)] string name, [MarshalAs(UnmanagedType.LPUTF8Str)] string destination);
    [DllImport("pixseekphoto", EntryPoint = "pxp_error", CallingConvention = CallingConvention.Cdecl)]
    private static extern nint Error();
}
