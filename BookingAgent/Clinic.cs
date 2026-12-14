using System.Text.Json;
using OpenAI.Chat;
using static BookingAgent.ToolHelpers;

namespace BookingAgent;

public class Clinic : IScenario
{
    private record Doctor(string Name, string Specialty);
    private record Appointment(string Reference, string Doctor, DateOnly Date, string Time, string PatientName);

    // --- Sample data (in memory) ---
    private readonly List<Doctor> _doctors =
    [
        new("Dr. Asha Mehta", "Dermatology"),
        new("Dr. Rohan Kulkarni", "General Physician"),
        new("Dr. Priya Nair", "Pediatrics"),
    ];

    // Same daily time slots for every doctor.
    private static readonly string[] Slots = ["10:00", "10:30", "11:00", "11:30", "16:00", "16:30", "17:00"];

    private readonly List<Appointment> _appointments = [];
    private int _nextRef = 1001;

    public Clinic()
    {
        // One existing booking tomorrow, so "slot already taken" can be tested.
        _appointments.Add(new("CLN-1000", "Dr. Asha Mehta", Today.AddDays(1), "10:00", "Existing Patient"));
    }

    public string Name => "City Care Clinic";

    public string Instructions => $"""
        You are the booking assistant for {Name}. You help patients book doctor appointments.
        Today is {Today:yyyy-MM-dd} ({Today.DayOfWeek}). Use yyyy-MM-dd for dates when calling tools.
        Rules:
        - Use the tools to find doctors and free slots. Never invent doctors, dates or slots.
        - Before calling book_appointment, repeat the doctor, date, time and patient name, and ask the user to confirm. Only book after they say yes.
        - If a tool returns an error, explain it simply and offer alternatives.
        - Keep replies short and friendly. Reply in plain text only: never use Markdown such as ** or #.
        """;

    public IReadOnlyList<ChatTool> Tools { get; } =
    [
        ChatTool.CreateFunctionTool(
            "list_doctors",
            "Lists the clinic's doctors and their specialties.",
            BinaryData.FromString("""{ "type": "object", "properties": {} }""")),

        ChatTool.CreateFunctionTool(
            "check_availability",
            "Returns the free appointment slots for a doctor on a date.",
            BinaryData.FromString("""
            {
              "type": "object",
              "properties": {
                "doctor": { "type": "string", "description": "Doctor name, e.g. Dr. Asha Mehta" },
                "date":   { "type": "string", "description": "Date in yyyy-MM-dd format" }
              },
              "required": ["doctor", "date"]
            }
            """)),

        ChatTool.CreateFunctionTool(
            "book_appointment",
            "Books an appointment. Only call after the user has confirmed the details.",
            BinaryData.FromString("""
            {
              "type": "object",
              "properties": {
                "doctor":       { "type": "string", "description": "Doctor name" },
                "date":         { "type": "string", "description": "Date in yyyy-MM-dd format" },
                "time":         { "type": "string", "description": "Time slot, e.g. 11:30" },
                "patient_name": { "type": "string", "description": "Full name of the patient" }
              },
              "required": ["doctor", "date", "time", "patient_name"]
            }
            """)),
    ];

    public string RunTool(string toolName, JsonElement args) => toolName switch
    {
        "list_doctors" => Json(_doctors),
        "check_availability" => CheckAvailability(args.Str("doctor"), args.Str("date")),
        "book_appointment" => Book(args.Str("doctor"), args.Str("date"), args.Str("time"), args.Str("patient_name")),
        _ => Error($"Unknown tool '{toolName}'.")
    };

    // --- Tools ---

    private string CheckAvailability(string doctorText, string dateText)
    {
        var doctor = FindDoctor(doctorText);
        if (doctor is null) return Error($"No doctor matching '{doctorText}'.");

        var problem = CheckDate(dateText, out var date);
        if (problem is not null) return Error(problem);

        return Json(new { doctor = doctor.Name, date = dateText, freeSlots = FreeSlots(doctor, date) });
    }

    private string Book(string doctorText, string dateText, string time, string patientName)
    {
        var doctor = FindDoctor(doctorText);
        if (doctor is null) return Error($"No doctor matching '{doctorText}'.");

        var problem = CheckDate(dateText, out var date);
        if (problem is not null) return Error(problem);

        if (string.IsNullOrEmpty(patientName)) return Error("Patient name is required.");
        if (!Slots.Contains(time)) return Error($"'{time}' is not a valid slot. Valid slots: {string.Join(", ", Slots)}.");
        if (!FreeSlots(doctor, date).Contains(time)) return Error($"{time} on {dateText} is already booked for {doctor.Name}.");

        var appointment = new Appointment($"CLN-{_nextRef++}", doctor.Name, date, time, patientName);
        _appointments.Add(appointment);
        return Json(new { booked = true, reference = appointment.Reference, doctor = doctor.Name, date = dateText, time, patientName });
    }

    // --- Helpers ---

    // Matches part of the name, case-insensitive ("mehta" finds "Dr. Asha Mehta").
    private Doctor? FindDoctor(string text) =>
        text.Length == 0 ? null : _doctors.FirstOrDefault(d => d.Name.Contains(text, StringComparison.OrdinalIgnoreCase));

    private static string? CheckDate(string text, out DateOnly date)
    {
        if (!TryDate(text, out date)) return $"'{text}' is not a valid date. Use yyyy-MM-dd.";
        if (date < Today) return "That date is in the past.";
        return null;
    }

    private List<string> FreeSlots(Doctor doctor, DateOnly date) =>
        Slots.Where(s => !_appointments.Any(a => a.Doctor == doctor.Name && a.Date == date && a.Time == s)).ToList();
}
