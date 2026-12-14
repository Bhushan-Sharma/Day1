using System.Text;
using System.Text.Json.Nodes;
using System.Text.RegularExpressions;

namespace ProjectUnderstandingAgent.Tools;

/// <summary>Shows the folder structure of the project (ignores bin/obj/node_modules/.git etc.).</summary>
public sealed class GetProjectTreeTool(ProjectContext ctx) : ITool
{
    private const int MaxEntries = 400;

    public string Name => "get_project_tree";
    public string Description =>
        "Returns the folder/file tree of the project (build output and dependency folders are hidden). " +
        "Call this FIRST to understand the project layout.";
    public JsonObject Parameters => Schema.Object(new JsonObject
    {
        ["path"] = Schema.Str("Project-relative folder to start from. Use '.' for the project root."),
        ["max_depth"] = Schema.Int("How many folder levels deep to show (1-6). Default 3."),
    });

    public string Execute(JsonObject args)
    {
        var start = ctx.Resolve(args.GetString("path", "."));
        var depth = Math.Clamp(args.GetInt("max_depth", 3), 1, 6);
        if (!Directory.Exists(start)) return $"Folder not found: {args.GetString("path", ".")}";

        var sb = new StringBuilder($"{ctx.ToRelative(start)}\n");
        int count = 0;
        Walk(start, "", 1);
        if (count >= MaxEntries) sb.AppendLine($"... (truncated at {MaxEntries} entries; drill into a subfolder)");
        return sb.ToString();

        void Walk(string dir, string indent, int level)
        {
            if (level > depth || count >= MaxEntries) return;
            var dirs = Directory.GetDirectories(dir)
                .Where(d => !ProjectContext.IgnoredDirs.Contains(Path.GetFileName(d))).OrderBy(d => d);
            foreach (var d in dirs)
            {
                if (count++ >= MaxEntries) return;
                sb.AppendLine($"{indent}{Path.GetFileName(d)}/");
                Walk(d, indent + "  ", level + 1);
            }
            foreach (var f in Directory.GetFiles(dir).OrderBy(f => f))
            {
                if (count++ >= MaxEntries) return;
                sb.AppendLine($"{indent}{Path.GetFileName(f)}");
            }
        }
    }
}

/// <summary>Reads a text file with line numbers, in chunks so large files don't blow the context.</summary>
public sealed class ReadFileTool(ProjectContext ctx) : ITool
{
    public string Name => "read_file";
    public string Description =>
        "Reads a text file from the project and returns it with line numbers. " +
        "Large files are returned in chunks; use start_line to read further.";
    public JsonObject Parameters => Schema.Object(new JsonObject
    {
        ["path"] = Schema.Str("Project-relative file path, e.g. 'src/Program.cs'."),
        ["start_line"] = Schema.Int("1-based line to start from. Default 1."),
        ["max_lines"] = Schema.Int("Maximum lines to return (max 400). Default 200."),
    }, "path");

    public string Execute(JsonObject args)
    {
        var rel = args.GetString("path");
        var full = ctx.Resolve(rel);
        if (!File.Exists(full)) return $"File not found: {rel}";
        if (ProjectContext.IsBinary(full)) return $"'{rel}' is a binary file and cannot be read.";

        var lines = File.ReadAllLines(full);
        var start = Math.Max(1, args.GetInt("start_line", 1));
        var max = Math.Clamp(args.GetInt("max_lines", 200), 1, 400);
        if (start > lines.Length) return $"'{rel}' has only {lines.Length} lines.";

        var end = Math.Min(lines.Length, start + max - 1);
        var sb = new StringBuilder($"File: {rel} (lines {start}-{end} of {lines.Length})\n");
        for (int i = start; i <= end; i++)
        {
            var line = lines[i - 1];
            sb.Append(i).Append(": ").AppendLine(line.Length > 300 ? line[..300] + "..." : line);
        }
        if (end < lines.Length) sb.AppendLine($"... more lines remain; call read_file with start_line={end + 1}");
        return sb.ToString();
    }
}

/// <summary>Finds files by name pattern, e.g. *.csproj, appsettings*.json, *Controller.cs.</summary>
public sealed class FindFilesTool(ProjectContext ctx) : ITool
{
    public string Name => "find_files";
    public string Description =>
        "Finds files whose NAME matches a wildcard pattern (e.g. '*.csproj', 'appsettings*.json', '*Controller.cs', 'package.json').";
    public JsonObject Parameters => Schema.Object(new JsonObject
    {
        ["pattern"] = Schema.Str("Wildcard file-name pattern using * and ?."),
    }, "pattern");

    public string Execute(JsonObject args)
    {
        var pattern = args.GetString("pattern", "*");
        var regex = new Regex("^" + Regex.Escape(pattern).Replace(@"\*", ".*").Replace(@"\?", ".") + "$",
            RegexOptions.IgnoreCase);
        var matches = ctx.EnumerateTextFiles(ctx.Root)
            .Where(f => regex.IsMatch(Path.GetFileName(f)))
            .Select(ctx.ToRelative).OrderBy(p => p).Take(100).ToList();
        return matches.Count == 0 ? $"No files match '{pattern}'." : string.Join('\n', matches);
    }
}

/// <summary>Searches file contents with a regex, like grep.</summary>
public sealed class SearchCodeTool(ProjectContext ctx) : ITool
{
    private const int MaxHits = 60;

    public string Name => "search_code";
    public string Description =>
        "Searches the contents of all project files for a text or regex pattern (case-insensitive), like grep. " +
        "Returns matching lines as path:line: text. Use it to find where classes, methods, routes or config keys are defined/used.";
    public JsonObject Parameters => Schema.Object(new JsonObject
    {
        ["pattern"] = Schema.Str("Text or .NET regex to search for, e.g. 'class .*Service' or 'MapGet'."),
        ["file_pattern"] = Schema.Str("Optional wildcard to limit files, e.g. '*.cs'. Default: all text files."),
    }, "pattern");

    public string Execute(JsonObject args)
    {
        var pattern = args.GetString("pattern");
        Regex regex;
        try { regex = new Regex(pattern, RegexOptions.IgnoreCase, TimeSpan.FromSeconds(1)); }
        catch (ArgumentException) { regex = new Regex(Regex.Escape(pattern), RegexOptions.IgnoreCase); }

        var filePattern = args.GetString("file_pattern", "*");
        var fileRegex = new Regex("^" + Regex.Escape(filePattern).Replace(@"\*", ".*").Replace(@"\?", ".") + "$",
            RegexOptions.IgnoreCase);

        var sb = new StringBuilder();
        int hits = 0;
        foreach (var file in ctx.EnumerateTextFiles(ctx.Root).Where(f => fileRegex.IsMatch(Path.GetFileName(f))))
        {
            if (new FileInfo(file).Length > 1_000_000) continue;
            int lineNo = 0;
            foreach (var line in File.ReadLines(file))
            {
                lineNo++;
                if (!regex.IsMatch(line)) continue;
                var text = line.Trim();
                sb.AppendLine($"{ctx.ToRelative(file)}:{lineNo}: {(text.Length > 200 ? text[..200] + "..." : text)}");
                if (++hits >= MaxHits)
                {
                    sb.AppendLine($"... stopped at {MaxHits} matches; narrow the pattern or file_pattern.");
                    return sb.ToString();
                }
            }
        }
        return hits == 0 ? $"No matches for '{pattern}'." : sb.ToString();
    }
}

/// <summary>Quick statistics: file counts and lines of code by extension.</summary>
public sealed class ProjectStatsTool(ProjectContext ctx) : ITool
{
    public string Name => "get_project_stats";
    public string Description =>
        "Returns file counts and line counts grouped by file extension, to identify the main languages/technologies.";
    public JsonObject Parameters => Schema.Object(new JsonObject());

    public string Execute(JsonObject args)
    {
        var stats = ctx.EnumerateTextFiles(ctx.Root)
            .GroupBy(f => string.IsNullOrEmpty(Path.GetExtension(f)) ? "(none)" : Path.GetExtension(f).ToLowerInvariant())
            .Select(g => new
            {
                Ext = g.Key,
                Files = g.Count(),
                Lines = g.Sum(f => new FileInfo(f).Length > 2_000_000 ? 0 : File.ReadLines(f).Count()),
            })
            .OrderByDescending(s => s.Lines).Take(25);

        var sb = new StringBuilder("Extension | Files | Lines\n");
        foreach (var s in stats) sb.AppendLine($"{s.Ext} | {s.Files} | {s.Lines}");
        return sb.ToString();
    }
}

/// <summary>Saves a markdown report into the agent's own reports folder (never into the analysed project).</summary>
public sealed class WriteReportTool(ProjectContext ctx) : ITool
{
    public string Name => "write_report";
    public string Description =>
        "Saves a Markdown report (e.g. a project overview) to the reports folder. Only call when the user asks for a report/document.";
    public JsonObject Parameters => Schema.Object(new JsonObject
    {
        ["file_name"] = Schema.Str("File name such as 'PROJECT_OVERVIEW.md'."),
        ["content"] = Schema.Str("Full Markdown content of the report."),
    }, "file_name", "content");

    public string Execute(JsonObject args)
    {
        var name = Path.GetFileName(args.GetString("file_name", "PROJECT_OVERVIEW.md"));
        if (string.IsNullOrWhiteSpace(name)) name = "PROJECT_OVERVIEW.md";
        if (!name.EndsWith(".md", StringComparison.OrdinalIgnoreCase)) name += ".md";

        Directory.CreateDirectory(ctx.ReportsDir);
        var path = Path.Combine(ctx.ReportsDir, name);
        File.WriteAllText(path, args.GetString("content"));
        return $"Report saved to {path}";
    }
}
