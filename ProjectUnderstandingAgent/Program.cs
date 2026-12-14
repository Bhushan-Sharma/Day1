using ProjectUnderstandingAgent.Agent;
using ProjectUnderstandingAgent.Llm;
using ProjectUnderstandingAgent.Tools;

Console.OutputEncoding = System.Text.Encoding.UTF8;
Console.WriteLine("=== AI Project Understanding Agent ===\n");

// ---- Configuration ----
// Uses OpenAI if OPENAI_API_KEY is set, otherwise OpenRouter.
static string? Env(string name) => Environment.GetEnvironmentVariable(name) is { Length: > 0 } v ? v : null;

string apiKey, model, endpoint, provider;
if (Env("OPENAI_API_KEY") is { } openAiKey)
{
    (apiKey, provider, endpoint) = (openAiKey, "OpenAI", OpenRouterClient.OpenAIEndpoint);
    model = Env("OPENAI_MODEL") ?? "gpt-4.1-mini";
}
else if (Env("OPENROUTER_API_KEY") is { } openRouterKey)
{
    (apiKey, provider, endpoint) = (openRouterKey, "OpenRouter", OpenRouterClient.OpenRouterEndpoint);
    model = Env("OPENROUTER_MODEL") ?? "nvidia/nemotron-3-ultra-550b-a55b:free";
}
else
{
    Console.WriteLine("No API key set. In cmd run ONE of:");
    Console.WriteLine("  set OPENAI_API_KEY=sk-proj-...      (OpenAI, paid)");
    Console.WriteLine("  set OPENROUTER_API_KEY=sk-or-v1-... (OpenRouter, free models)");
    return 1;
}

var projectPath = args.Length > 0 ? args[0] : Prompt("Path of the project to analyse: ");
if (!Directory.Exists(projectPath))
{
    Console.WriteLine($"Folder not found: {projectPath}");
    return 1;
}

// ---- Wire up the agent ----
var ctx = new ProjectContext(projectPath, Path.Combine(AppContext.BaseDirectory, "reports"));
ITool[] tools =
[
    new GetProjectTreeTool(ctx),
    new ProjectStatsTool(ctx),
    new FindFilesTool(ctx),
    new ReadFileTool(ctx),
    new SearchCodeTool(ctx),
    new WriteReportTool(ctx),
];
var agent = new AgentRunner(new OpenRouterClient(apiKey, model, endpoint), tools,
    Prompts.System(new DirectoryInfo(ctx.Root).Name));

Console.WriteLine($"Project : {ctx.Root}");
Console.WriteLine($"Model   : {model} ({provider})");
Console.WriteLine($"Reports : {ctx.ReportsDir}");
Console.WriteLine("""

    Ask anything about the project, e.g.
      - What does this project do?
      - How does authentication work?
      - Where is the database configured?
    Commands: /overview (full onboarding report)   /reset (clear memory)   /exit
    """);

// ---- Chat loop ----
while (true)
{
    var input = Prompt("\nYou> ").Trim();
    if (input.Length == 0) continue;
    if (input is "/exit" or "/quit") break;
    if (input == "/reset") { agent.Reset(); Console.WriteLine("Memory cleared."); continue; }
    if (input == "/overview") input = Prompts.OverviewTask;

    try
    {
        var answer = await agent.RunAsync(input);
        Console.ForegroundColor = ConsoleColor.Green;
        Console.WriteLine($"\nAgent> {answer}");
        Console.ResetColor();
    }
    catch (Exception ex)
    {
        Console.ForegroundColor = ConsoleColor.Red;
        Console.WriteLine($"\nError: {ex.Message}");
        Console.ResetColor();
    }
}
return 0;

static string Prompt(string label)
{
    Console.Write(label);
    return Console.ReadLine() ?? "/exit";
}
