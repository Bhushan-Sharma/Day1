using System.Text.Json;
using OpenAI.Chat;
using static BookingAgent.ToolHelpers;

namespace BookingAgent;

public class FlowerShop : IScenario
{
    private class Product(string name, int price, int stock)
    {
        public string Name { get; } = name;
        public int PriceInr { get; } = price;
        public int Stock { get; set; } = stock;
    }

    // --- Sample data (in memory) ---
    private readonly List<Product> _products =
    [
        new("Red Roses Bouquet", 799, 5),
        new("White Lilies Bouquet", 999, 3),
        new("Sunflower Bunch", 599, 0),          // out of stock, to test errors
        new("Mixed Seasonal Bouquet", 699, 8),
        new("Orchid Pot", 1299, 2),
    ];

    private int _nextRef = 2001;

    public string Name => "Bloom & Petal Flower Shop";

    public string Instructions => $"""
        You are the order assistant for {Name}. You help customers order flowers for delivery.
        Today is {Today:yyyy-MM-dd} ({Today.DayOfWeek}). Use yyyy-MM-dd for dates when calling tools.
        Prices are in Indian Rupees (INR).
        Rules:
        - Use the tools to see products, prices and stock. Never invent products or prices.
        - Before calling place_order, repeat the product, quantity, total price, customer name and delivery date, and ask the user to confirm. Only order after they say yes.
        - If a tool returns an error, explain it simply and suggest alternatives.
        - Keep replies short and friendly. Reply in plain text only: never use Markdown such as ** or #.
        """;

    public IReadOnlyList<ChatTool> Tools { get; } =
    [
        ChatTool.CreateFunctionTool(
            "list_products",
            "Lists all products with price (INR) and stock.",
            BinaryData.FromString("""{ "type": "object", "properties": {} }""")),

        ChatTool.CreateFunctionTool(
            "check_stock",
            "Returns price and stock for one product.",
            BinaryData.FromString("""
            {
              "type": "object",
              "properties": {
                "product": { "type": "string", "description": "Product name, e.g. Red Roses Bouquet" }
              },
              "required": ["product"]
            }
            """)),

        ChatTool.CreateFunctionTool(
            "place_order",
            "Places an order. Only call after the user has confirmed the details.",
            BinaryData.FromString("""
            {
              "type": "object",
              "properties": {
                "product":       { "type": "string",  "description": "Product name" },
                "quantity":      { "type": "integer", "description": "How many, at least 1" },
                "customer_name": { "type": "string",  "description": "Full name of the customer" },
                "delivery_date": { "type": "string",  "description": "Delivery date in yyyy-MM-dd format" }
              },
              "required": ["product", "quantity", "customer_name", "delivery_date"]
            }
            """)),
    ];

    public string RunTool(string toolName, JsonElement args) => toolName switch
    {
        "list_products" => Json(_products),
        "check_stock" => CheckStock(args.Str("product")),
        "place_order" => PlaceOrder(args.Str("product"), args.Int("quantity"), args.Str("customer_name"), args.Str("delivery_date")),
        _ => Error($"Unknown tool '{toolName}'.")
    };

    // --- Tools ---

    private string CheckStock(string productText)
    {
        var product = FindProduct(productText);
        return product is null ? Error($"No product matching '{productText}'.") : Json(product);
    }

    private string PlaceOrder(string productText, int quantity, string customerName, string dateText)
    {
        var product = FindProduct(productText);
        if (product is null) return Error($"No product matching '{productText}'.");
        if (quantity < 1) return Error("Quantity must be at least 1.");
        if (product.Stock == 0) return Error($"{product.Name} is out of stock.");
        if (quantity > product.Stock) return Error($"Only {product.Stock} of {product.Name} left in stock.");
        if (string.IsNullOrEmpty(customerName)) return Error("Customer name is required.");
        if (!TryDate(dateText, out var date)) return Error($"'{dateText}' is not a valid date. Use yyyy-MM-dd.");
        if (date < Today) return Error("Delivery date is in the past.");

        product.Stock -= quantity;
        return Json(new { ordered = true, reference = $"FLW-{_nextRef++}", product = product.Name, quantity, totalInr = quantity * product.PriceInr, customerName, deliveryDate = dateText });
    }

    // --- Helpers ---

    // Matches part of the name, case-insensitive ("roses" finds "Red Roses Bouquet").
    private Product? FindProduct(string text) =>
        text.Length == 0 ? null : _products.FirstOrDefault(p => p.Name.Contains(text, StringComparison.OrdinalIgnoreCase));
}
