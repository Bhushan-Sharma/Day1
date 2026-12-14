using System.Text.Json.Nodes;

namespace ProjectUnderstandingAgent.Tools;

/// <summary>A capability the LLM can call. Name + description + JSON schema are sent to the model.</summary>
public interface ITool
{
    string Name { get; }
    string Description { get; }
    JsonObject Parameters { get; }
    string Execute(JsonObject args);
}

public static class Schema
{
    public static JsonObject Object(JsonObject properties, params string[] required) => new()
    {
        ["type"] = "object",
        ["properties"] = properties,
        ["required"] = new JsonArray(required.Select(r => (JsonNode)r).ToArray()),
    };

    public static JsonObject Str(string description) => new() { ["type"] = "string", ["description"] = description };
    public static JsonObject Int(string description) => new() { ["type"] = "integer", ["description"] = description };

    public static string GetString(this JsonObject args, string name, string fallback = "")
        => args[name]?.GetValueKind() == System.Text.Json.JsonValueKind.String ? args[name]!.GetValue<string>() : fallback;

    public static int GetInt(this JsonObject args, string name, int fallback)
    {
        var node = args[name];
        if (node is null) return fallback;
        return node.GetValueKind() switch
        {
            System.Text.Json.JsonValueKind.Number => node.AsValue().TryGetValue<int>(out var i) ? i : (int)node.GetValue<double>(),
            System.Text.Json.JsonValueKind.String when int.TryParse(node.GetValue<string>(), out var v) => v,
            _ => fallback,
        };
    }
}
