using System.Text.Json;
using Genesis.Fixture;

using var client = new HttpClient { BaseAddress = new Uri("http://" + args[0]), Timeout = TimeSpan.FromSeconds(5) };
foreach (var input in new [] { -3, 0, 7 }) {
    var json = await client.GetStringAsync($"/score?value={input}");
    if (JsonDocument.Parse(json).RootElement.GetProperty("score").GetInt32() != Calculator.Clamp(input))
        throw new Exception("HTTP contract mismatch");
}
if ((int)(await client.GetAsync("/score")).StatusCode != 400) throw new Exception("missing input");
try {
    var wrong = await client.GetStringAsync("/score?value=1&wrong=1");
    JsonDocument.Parse(wrong).RootElement.GetProperty("score").GetInt32();
    throw new Exception("invalid type accepted");
} catch (InvalidOperationException) {}
Console.WriteLine("PASS .NET/Go HTTP positive, missing input, wrong type");
