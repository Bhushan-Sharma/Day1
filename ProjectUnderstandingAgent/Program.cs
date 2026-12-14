using ProjectUnderstandingAgent.Agent;
using ProjectUnderstandingAgent.Llm;
using ProjectUnderstandingAgent.Tools;

Console.OutputEncoding = System.Text.Encoding.UTF8;
Console.WriteLine("=== AI Project Understanding Agent ===\n");

// ---- Configuration ----
var apiKey = Environment.GetEnvironmentVariable("OPENROUTER_API_KEY");
if (string.IsNullOrWhiteSpace(apiKey))
{
    Console.WriteLine("OPENROUTER_API_KEY is not set. Get a free key at https://openrouter.ai/keys, then run:");
    Console.WriteLine("  $env:OPENROUTER_API_KEY = \"sk-or-...\"");
    return 1;
}
var model = Environment.GetEnvironmentVariable("OPENROUTER_MODEL") is { Length: > 0 } m ? m : "nvidia/nemotron-3-ultra-550b-a55b:free";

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
var agent = new AgentRunner(new OpenRouterClient(apiKey, model), tools,
    Prompts.System(new DirectoryInfo(ctx.Root).Name));

Console.WriteLine($"Project : {ctx.Root}");
Console.WriteLine($"Model   : {model}");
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
