namespace PixSeek.Media;

/// <summary>One output per source, including names reserved for originals and source subdirectories.</summary>
internal sealed class ExportDestinationPaths
{
    private static readonly StringComparer Comparer = OperatingSystem.IsWindows() ? StringComparer.OrdinalIgnoreCase : StringComparer.Ordinal;
    private readonly Dictionary<string, string> owners = new(Comparer);
    private readonly Dictionary<string, string> directories = new(Comparer);
    private readonly HashSet<string> reservedDirectories = new(Comparer);

    public string MapDirectory(string requested)
    {
        requested = Path.GetFullPath(requested);
        if (directories.TryGetValue(requested, out var mapped)) return mapped;
        var parent = Path.GetDirectoryName(requested);
        var target = parent == null ? requested : Path.Combine(MapDirectory(parent), Path.GetFileName(requested));
        mapped = Candidates(target).First(p => !File.Exists(p) && !owners.ContainsKey(p) && !reservedDirectories.Contains(p));
        directories.Add(requested, mapped);
        reservedDirectories.Add(mapped);
        return mapped;
    }

    public bool CanUse(string path, string source) => !reservedDirectories.Contains(Path.GetFullPath(path)) &&
        (!owners.TryGetValue(Path.GetFullPath(path), out var owner) || Comparer.Equals(owner, Path.GetFullPath(source)));

    public void Reserve(string path, string source) => owners.TryAdd(Path.GetFullPath(path), Path.GetFullPath(source));

    public string Publish(string temporary, string requested, string source)
    {
        foreach (var path in Candidates(Path.GetFullPath(requested)))
        {
            if (!CanUse(path, source) || File.Exists(path) || Directory.Exists(path)) continue;
            try { File.Move(temporary, path, false); }
            catch (IOException) when (File.Exists(path) || Directory.Exists(path)) { continue; }
            Reserve(path, source);
            return path;
        }
        throw new IOException("Aucun nom de sortie disponible.");
    }

    public static IEnumerable<string> Candidates(string requested)
    {
        yield return requested;
        var directory = Path.GetDirectoryName(requested)!;
        var stem = Path.GetFileNameWithoutExtension(requested);
        var extension = Path.GetExtension(requested);
        for (var number = 2; ; number++)
            yield return Path.Combine(directory, $"{stem} ({number}){extension}");
    }
}
