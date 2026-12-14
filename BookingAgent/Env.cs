namespace BookingAgent;

// Loads KEY=VALUE lines from the .env file into environment variables for this app only.
// The .env file is copied next to the app on build (see BookingAgent.csproj).
public static class Env
{
    public static void Load()
    {
        var path = Path.Combine(AppContext.BaseDirectory, ".env");
        if (!File.Exists(path)) return;

        foreach (var line in File.ReadAllLines(path))
        {
            if (line.TrimStart().StartsWith('#')) continue;   // comment line

            var parts = line.Split('=', 2);
            if (parts.Length == 2)
                Environment.SetEnvironmentVariable(parts[0].Trim(), parts[1].Trim());
        }
    }
}
