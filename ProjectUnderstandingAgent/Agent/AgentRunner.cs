using System.Text.Json;
using System.Text.Json.Nodes;
using ProjectUnderstandingAgent.Llm;
using ProjectUnderstandingAgent.Tools;

namespace ProjectUnderstandingAgent.Agent;

/// <summary>
/// The agent loop:  think (LLM) -> act (run tool) -> observe (feed result back) -> repeat until a final answer.
/// Conversation history is kept between questions so the agent remembers what it already explored.
/// </summary>
public sealed class AgentRunner
{
    private const int MaxToolResultChars = 12_000;

    private readonly OpenRouterClient _llm;
    private readonly Dictionary<string, ITool> _tools;
    private readonly JsonArray _toolDefinitions;
    private readonly string _systemPrompt;
    private readonly int _maxSteps;
    private JsonArray _history = new();

    public AgentRunner(OpenRouterClient llm, IEnumerable<ITool> tools, string systemPrompt, int maxSteps = 25)
    {
        _llm = llm;
        _tools = tools.ToDictionary(t => t.Name);
        _systemPrompt = systemPrompt;
        _maxSteps = maxSteps;
        _toolDefinitions = new JsonArray(_tools.Values.Select(t => (JsonNode)new JsonObject
        {
            ["type"] = "function",
            ["function"] = new JsonObject
            {
                ["name"] = t.Name,
                ["description"] = t.Description,
                ["parameters"] = t.Parameters,
            },
        }).ToArray());
        Reset();
    }

    public void Reset() => _history = new JsonArray(new JsonObject { ["role"] = "system", ["content"] = _systemPrompt });

    public async Task<string> RunAsync(string userInput, CancellationToken ct = default)
    {
        _history.Add(new JsonObject { ["role"] = "user", ["content"] = userInput });

        for (int step = 1; step <= _maxSteps; step++)
        {
            // 1. THINK: ask the model what to do next
            var message = await _llm.ChatAsync(_history, _toolDefinitions, ct);
            _history.Add(message);

            var toolCalls = message["tool_calls"] as JsonArray;
            if (toolCalls is null || toolCalls.Count == 0)
                return message["content"]?.ToString() ?? "(no answer)";   // 4. DONE: final answer

            // Some models think out loud before calling tools - show it.
            var thought = message["content"]?.ToString();
            if (!string.IsNullOrWhiteSpace(thought)) Log(ConsoleColor.DarkGray, $"  [think] {thought.Trim()}");

            // 2. ACT + 3. OBSERVE: run every requested tool and feed the result back
            foreach (var call in toolCalls.OfType<JsonObject>())
            {
                var id = call["id"]?.ToString() ?? Guid.NewGuid().ToString();
                var name = call["function"]?["name"]?.ToString() ?? "";
                var rawArgs = call["function"]?["arguments"]?.ToString() ?? "{}";

                Log(ConsoleColor.Cyan, $"  [step {step}] {name}({Shorten(rawArgs, 120)})");
                var result = ExecuteTool(name, rawArgs);
                Log(ConsoleColor.DarkGray, $"           -> {Shorten(result.Replace('\n', ' '), 100)}");

                _history.Add(new JsonObject
                {
                    ["role"] = "tool",
                    ["tool_call_id"] = id,
                    ["name"] = name,
                    ["content"] = result,
                });
            }
        }

        // Safety stop: ask for a best-effort answer without more tools.
        _history.Add(new JsonObject
        {
            ["role"] = "user",
            ["content"] = "You reached the step limit. Give your best answer now from what you have gathered, without calling tools.",
        });
        var final = await _llm.ChatAsync(_history, new JsonArray(), ct);
        _history.Add(final);
        return final["content"]?.ToString() ?? "(step limit reached)";
    }

    private string ExecuteTool(string name, string rawArgs)
    {
        if (!_tools.TryGetValue(name, out var tool))
            return $"Error: unknown tool '{name}'. Available: {string.Join(", ", _tools.Keys)}";
        try
        {
            var args = string.IsNullOrWhiteSpace(rawArgs) ? new JsonObject() : JsonNode.Parse(rawArgs) as JsonObject ?? new JsonObject();
            var result = tool.Execute(args);
            return result.Length > MaxToolResultChars
                ? result[..MaxToolResultChars] + "\n... (output truncated)"
                : result;
        }
        catch (JsonException) { return $"Error: arguments were not valid JSON: {rawArgs}"; }
        catch (Exception ex) { return $"Error running {name}: {ex.Message}"; }
    }

    private static string Shorten(string s, int max) => s.Length <= max ? s : s[..max] + "...";

    private static void Log(ConsoleColor color, string text)
    {
        var old = Console.ForegroundColor;
        Console.ForegroundColor = color;
        Console.WriteLine(text);
        Console.ForegroundColor = old;
    }
}
