using System.Text.Json;
using OpenAI.Chat;

namespace BookingAgent;

// A scenario = everything the agent needs for one kind of business.
// Agent.cs only talks to this interface, so it works for any scenario.
public interface IScenario
{
    string Name { get; }

    // System instructions: the agent's role and rules.
    string Instructions { get; }

    // Tool descriptions sent to the model (name, purpose, parameters).
    IReadOnlyList<ChatTool> Tools { get; }

    // Runs a tool the model asked for and returns the result as JSON text.
    string RunTool(string toolName, JsonElement args);
}

// Small helpers shared by the scenarios.
public static class ToolHelpers
{
    public static string Json(object value) => JsonSerializer.Serialize(value);

    public static string Error(string message) => Json(new { error = message });

    // Reads a string argument; returns "" if it is missing.
    public static string Str(this JsonElement args, string name) =>
        args.TryGetProperty(name, out var v) && v.ValueKind == JsonValueKind.String ? v.GetString()!.Trim() : "";

    // Reads a whole-number argument; returns 0 if it is missing or invalid.
    public static int Int(this JsonElement args, string name) =>
        args.TryGetProperty(name, out var v) && v.TryGetInt32(out var n) ? n : 0;

    // Dates are exchanged with the model as yyyy-MM-dd.
    public static bool TryDate(string text, out DateOnly date) =>
        DateOnly.TryParseExact(text, "yyyy-MM-dd", out date);

    public static DateOnly Today => DateOnly.FromDateTime(DateTime.Today);
}
