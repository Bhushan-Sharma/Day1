namespace ProjectUnderstandingAgent.Tools;

/// <summary>
/// The project being analysed. All tool paths are resolved relative to <see cref="Root"/>
/// and the agent is never allowed to read outside it.
/// </summary>
public sealed class ProjectContext
{
    public static readonly HashSet<string> IgnoredDirs = new(StringComparer.OrdinalIgnoreCase)
    {
        ".git", ".vs", ".vscode", ".idea", "bin", "obj", "node_modules", "packages",
        "dist", "build", "out", "coverage", ".next", "__pycache__", ".venv", "venv", "TestResults",
    };

    private static readonly HashSet<string> BinaryExtensions = new(StringComparer.OrdinalIgnoreCase)
    {
        ".dll", ".exe", ".pdb", ".png", ".jpg", ".jpeg", ".gif", ".ico", ".bmp", ".webp", ".zip", ".7z",
        ".gz", ".tar", ".pdf", ".woff", ".woff2", ".ttf", ".eot", ".mp3", ".mp4", ".mov", ".db", ".sqlite",
        ".nupkg", ".snk", ".pfx", ".cache", ".bin",
    };

    public ProjectContext(string root, string reportsDir)
    {
        Root = Path.GetFullPath(root);
        ReportsDir = Path.GetFullPath(reportsDir);
    }

    public string Root { get; }
    public string ReportsDir { get; }

    /// <summary>Resolves a project-relative path and blocks escaping the project root.</summary>
    public string Resolve(string relativePath)
    {
        var rel = string.IsNullOrWhiteSpace(relativePath) || relativePath == "/" ? "." : relativePath.TrimStart('/', '\\');
        var full = Path.GetFullPath(Path.Combine(Root, rel));
        var rootWithSep = Root.EndsWith(Path.DirectorySeparatorChar) ? Root : Root + Path.DirectorySeparatorChar;
        if (!full.Equals(Root, StringComparison.OrdinalIgnoreCase) &&
            !full.StartsWith(rootWithSep, StringComparison.OrdinalIgnoreCase))
            throw new UnauthorizedAccessException($"Path '{relativePath}' is outside the project root.");
        return full;
    }

    public string ToRelative(string fullPath)
    {
        var rel = Path.GetRelativePath(Root, fullPath).Replace('\\', '/');
        return rel == "." ? "/" : rel;
    }

    public static bool IsBinary(string path) => BinaryExtensions.Contains(Path.GetExtension(path));

    /// <summary>All non-ignored, non-binary files under a directory.</summary>
    public IEnumerable<string> EnumerateTextFiles(string directory)
    {
        var stack = new Stack<string>();
        stack.Push(directory);
        while (stack.Count > 0)
        {
            var dir = stack.Pop();
            IEnumerable<string> files, subdirs;
            try
            {
                files = Directory.EnumerateFiles(dir);
                subdirs = Directory.EnumerateDirectories(dir);
            }
            catch (UnauthorizedAccessException) { continue; }

            foreach (var f in files.Where(f => !IsBinary(f)))
                yield return f;
            foreach (var d in subdirs.Where(d => !IgnoredDirs.Contains(Path.GetFileName(d))))
                stack.Push(d);
        }
    }
}
