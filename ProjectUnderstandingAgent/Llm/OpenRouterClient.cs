using System.Net;
using System.Net.Http.Headers;
using System.Text;
using System.Text.Json.Nodes;

namespace ProjectUnderstandingAgent.Llm;

/// <summary>
/// Minimal client for any OpenAI-compatible Chat Completions API with tool calling
/// (OpenRouter or OpenAI - only the endpoint differs).
/// </summary>
public sealed class OpenRouterClient
{
    public const string OpenRouterEndpoint = "https://openrouter.ai/api/v1/chat/completions";
    public const string OpenAIEndpoint = "https://api.openai.com/v1/chat/completions";

    private readonly string Endpoint;
    private readonly HttpClient _http;
    private readonly string _model;

    public OpenRouterClient(string apiKey, string model, string endpoint = OpenRouterEndpoint)
    {
        _model = model;
        Endpoint = endpoint;
        _http = new HttpClient { Timeout = TimeSpan.FromMinutes(3) };
        _http.DefaultRequestHeaders.Authorization = new AuthenticationHeaderValue("Bearer", apiKey);
        _http.DefaultRequestHeaders.Add("X-Title", "ProjectUnderstandingAgent");
    }

    public string Model => _model;

    /// <summary>Sends the conversation + tool definitions; returns the assistant message object.</summary>
    public async Task<JsonObject> ChatAsync(JsonArray messages, JsonArray tools, CancellationToken ct = default)
    {
        var body = new JsonObject
        {
            ["model"] = _model,
            ["messages"] = messages.DeepClone(),
            ["tools"] = tools.DeepClone(),
            ["tool_choice"] = "auto",
            ["temperature"] = 0.2,
        };

        for (int attempt = 1; ; attempt++)
        {
            using var content = new StringContent(body.ToJsonString(), Encoding.UTF8, "application/json");
            using var response = await _http.PostAsync(Endpoint, content, ct);
            var text = await response.Content.ReadAsStringAsync(ct);

            bool retryable = response.StatusCode == HttpStatusCode.TooManyRequests || (int)response.StatusCode >= 500;
            if (retryable && attempt < 4)
            {
                var wait = TimeSpan.FromSeconds(5 * attempt);
                Console.WriteLine($"  [llm] {(int)response.StatusCode} from LLM API, retrying in {wait.TotalSeconds}s...");
                await Task.Delay(wait, ct);
                continue;
            }
            if (!response.IsSuccessStatusCode)
                throw new InvalidOperationException($"OpenRouter error {(int)response.StatusCode}: {text}");

            var json = JsonNode.Parse(text)?.AsObject()
                       ?? throw new InvalidOperationException("Empty response from OpenRouter.");
            if (json["error"] is JsonNode err)
                throw new InvalidOperationException($"OpenRouter error: {err.ToJsonString()}");

            var message = json["choices"]?[0]?["message"]?.AsObject()
                          ?? throw new InvalidOperationException($"Unexpected response: {text}");
            return (JsonObject)message.DeepClone();
        }
    }
}
