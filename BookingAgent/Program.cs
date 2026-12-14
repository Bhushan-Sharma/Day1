using BookingAgent;

Env.Load();   // reads NVIDIA_API_KEY from .env

var builder = WebApplication.CreateBuilder(args);

// Allow the Angular app (ng serve on port 4200) to call this API.
builder.Services.AddCors(o => o.AddDefaultPolicy(p => p.WithOrigins("http://localhost:4200").AllowAnyHeader().AllowAnyMethod()));

var app = builder.Build();
app.UseCors();

// One agent per scenario, kept in memory so each remembers its conversation (single-user practice app).
var agents = new Dictionary<string, Agent>
{
    ["clinic"] = new Agent(new Clinic()),
    ["flowers"] = new Agent(new FlowerShop()),
};

// Angular sends { scenario, message } and gets back { reply }.
app.MapPost("/api/chat", async (ChatRequest request) =>
{
    if (!agents.TryGetValue(request.Scenario, out var agent))
        return Results.BadRequest("Unknown scenario.");

    var reply = await agent.AskAsync(request.Message);
    return Results.Ok(new ChatResponse(reply));
});

app.Run("http://localhost:5080");

record ChatRequest(string Scenario, string Message);
record ChatResponse(string Reply);
