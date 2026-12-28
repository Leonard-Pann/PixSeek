using System.Runtime.InteropServices;
using Bitmap = Android.Graphics.Bitmap;

namespace PixSeek.Android;

internal static class AndroidJxl
{
    private const string Library = "pixseekphoto";
    [DllImport(Library, EntryPoint = "pxp_jxl_preview", CallingConvention = CallingConvention.Cdecl)]
    private static extern nint Preview(byte[] bytes, nuint count, int maxSize, out int width, out int height);
    [DllImport(Library, EntryPoint = "pxb_data", CallingConvention = CallingConvention.Cdecl)]
    private static extern nint Data(nint buffer);
    [DllImport(Library, EntryPoint = "pxb_free", CallingConvention = CallingConvention.Cdecl)]
    private static extern void Free(nint buffer);
    [DllImport(Library, EntryPoint = "pxp_error", CallingConvention = CallingConvention.Cdecl)]
    private static extern nint LastError();

    // Keep only one full-resolution native JXL decode in memory across the three workers.
    private static readonly object Gate = new();
    public static bool IsJxl(ReadOnlySpan<byte> header) =>
        header is [0xff, 0x0a, ..] or [0, 0, 0, 12, 0x4a, 0x58, 0x4c, 0x20, 13, 10, 0x87, 10];

    public static Bitmap Decode(Stream input, int maxSize)
    {
        lock (Gate)
        {
            var bytes = new byte[checked((int)input.Length)];
            input.ReadExactly(bytes);
            var result = Preview(bytes, (nuint)bytes.Length, maxSize, out var width, out var height);
            if (result == 0) throw new InvalidDataException(Marshal.PtrToStringUTF8(LastError()));
            try
            {
                var pixels = new int[checked(width * height)];
                Marshal.Copy(Data(result), pixels, 0, pixels.Length);
                return Bitmap.CreateBitmap(pixels, width, height, Bitmap.Config.Argb8888!)!;
            }
            finally { Free(result); }
        }
    }
}
