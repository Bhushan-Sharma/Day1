using System.ClientModel;
using System.Text.Json;
using OpenAI;
using OpenAI.Chat;

namespace BookingAgent;

// The agent loop: send history + tools to the model, run the tools it asks for,
// send the results back, and repeat until the model replies with plain text.
public class Agent
{
    private const string Model = "nvidia/nemotron-3-ultra-550b-a55b";   // backup: nvidia/nemotron-3.5-super-vl-120b-a12b
    private const string Endpoint = "https://integrate.api.nvidia.com/v1";
    private const int MaxToolRounds = 5;                                 // safety limit per user message

    private readonly ChatClient _client;
    private readonly IScenario _scenario;
    private readonly List<ChatMessage> _history = [];                    // the whole conversation (the agent's memory)
    private readonly ChatCompletionOptions _options = new();

    public Agent(IScenario scenario)
    {
        var apiKey = Environment.GetEnvironmentVariable("NVIDIA_API_KEY");
        if (string.IsNullOrWhiteSpace(apiKey))
            throw new InvalidOperationException("NVIDIA_API_KEY is missing. Put your key in the .env file.");

        // The OpenAI library talks to NVIDIA because NVIDIA's API uses the same request format.
        _client = new ChatClient(Model, new ApiKeyCredential(apiKey), new OpenAIClientOptions { Endpoint = new Uri(Endpoint) });
        _scenario = scenario;

        _history.Add(new SystemChatMessage(scenario.Instructions));
        foreach (var tool in scenario.Tools) _options.Tools.Add(tool);
    }

    public async Task<string> AskAsync(string userText)
    {
        _history.Add(new UserChatMessage(userText));

        for (var round = 0; round < MaxToolRounds; round++)
        {
            // 1. Ask the model what to do next.
            ChatCompletion reply = await _client.CompleteChatAsync(_history, _options);
            _history.Add(new AssistantChatMessage(reply));

            // 2. No tool calls -> this is the final answer for the user.
            if (reply.ToolCalls.Count == 0)
                return string.Concat(reply.Content.Select(part => part.Text));

            // 3. Run every tool the model asked for and add the results to the history.
            foreach (var call in reply.ToolCalls)
            {
                var result = RunTool(call.FunctionName, call.FunctionArguments.ToString());
                Console.WriteLine($"   [tool] {call.FunctionName}({call.FunctionArguments}) -> {result}");   // shows the agent's steps
                _history.Add(new ToolChatMessage(call.Id, result));
            }
            // 4. Loop: the model now reads the tool results and decides again.
        }

        return "Sorry, I couldn't finish that request. Please try again.";
    }

    private string RunTool(string name, string argsJson)
    {
        try
        {
            using var doc = JsonDocument.Parse(string.IsNullOrWhiteSpace(argsJson) ? "{}" : argsJson);
            return _scenario.RunTool(name, doc.RootElement);
        }
        catch (JsonException)
        {
            return ToolHelpers.Error("Tool arguments were not valid JSON.");
        }
    }
}
