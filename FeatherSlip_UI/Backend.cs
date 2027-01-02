using System.Text.Json;

namespace FeatherSlip_UI;

public static class Backend
{
    public const string ChatBase = "http://127.0.0.1:8000";
    public const string StatusBase = "http://127.0.0.1:8002";
    public const string WorkerBase = "http://127.0.0.1:10721";
    public const string UiId = "ui";
    public static string UiName = "UI";

    private static readonly HttpClient Http = new() { Timeout = TimeSpan.FromSeconds(3) };

    private static string Esc(string? s) => JsonEncodedText.Encode(s ?? "").Value;

    private static StringContent Json(string body) =>
        new(body, System.Text.Encoding.UTF8, "application/json");

    public static async Task<bool> Register(string id, string name)
    {
        try
        {
            var r = await Http.PostAsync($"{ChatBase}/register",
                Json($"{{\"identity\":\"{Esc(id)}\",\"visible_name\":\"{Esc(name)}\"}}"));
            return r.IsSuccessStatusCode;
        }
        catch
        {
            return false;
        }
    }

    public static async Task<JsonElement?> GetJson(string url)
    {
        try
        {
            var s = await Http.GetStringAsync(url);
            return JsonDocument.Parse(s).RootElement.Clone();
        }
        catch
        {
            return null;
        }
    }

    public static async Task<string?> GetText(string url)
    {
        try
        {
            return await Http.GetStringAsync(url);
        }
        catch
        {
            return null;
        }
    }

    public static async Task<List<string>> Participants()
    {
        var j = await GetJson($"{ChatBase}/status");
        var list = new List<string>();
        if (j is { } o && o.TryGetProperty("participants", out var p) && p.ValueKind == JsonValueKind.Array)
        {
            foreach (var e in p.EnumerateArray())
            {
                var s = e.GetString();
                if (!string.IsNullOrEmpty(s)) list.Add(s);
            }
        }
        return list;
    }

    public static async Task<long?> Send(string sender, string body, object to, Dictionary<string, object>? meta = null)
    {
        try
        {
            string toJson = to switch
            {
                string one => $"\"{Esc(one)}\"",
                System.Collections.IEnumerable many => "[" + string.Join(",", many.Cast<object>().Select(x => $"\"{Esc(x?.ToString())}\"")) + "]",
                _ => "\"*\"",
            };
            string metaJson = "{}";
            if (meta is { Count: > 0 })
                metaJson = "{" + string.Join(",", meta.Select(kv => $"\"{Esc(kv.Key)}\":\"{Esc(kv.Value?.ToString())}\"")) + "}";
            var payload = $"{{\"sender\":\"{Esc(sender)}\",\"body\":\"{Esc(body)}\",\"to\":{toJson}," +
                          $"\"client_msg_id\":\"{Guid.NewGuid():N}\",\"meta\":{metaJson}}}";
            var r = await Http.PostAsync($"{ChatBase}/msg", Json(payload));
            if (!r.IsSuccessStatusCode) return null;
            var doc = JsonDocument.Parse(await r.Content.ReadAsStringAsync());
            return doc.RootElement.TryGetProperty("seq", out var s) ? s.GetInt64() : null;
        }
        catch
        {
            return null;
        }
    }

    public static async Task<(bool ok, string[] lines)> Command(string text)
    {
        try
        {
            var r = await Http.PostAsync($"{StatusBase}/command", Json($"{{\"command\":\"{Esc(text)}\"}}"));
            var body = await r.Content.ReadAsStringAsync();
            var lines = new List<string>();
            try
            {
                using var doc = JsonDocument.Parse(body);
                var root = doc.RootElement;
                var ok = root.TryGetProperty("ok", out var o) && o.ValueKind == JsonValueKind.True;
                if (root.TryGetProperty("lines", out var ls) && ls.ValueKind == JsonValueKind.Array)
                    foreach (var l in ls.EnumerateArray())
                        lines.Add(l.GetString() ?? "");
                if (!ok && lines.Count == 0 && root.TryGetProperty("error", out var err))
                    lines.Add(err.GetString() ?? "");
                return (ok, lines.ToArray());
            }
            catch
            {
                return (false, new[] { body });
            }
        }
        catch (Exception e)
        {
            return (false, new[] { e.Message });
        }
    }
}

public record ChatMsg(long Seq, string Sender, string Body, double Ts)
{
    public static ChatMsg? Parse(JsonElement m)
    {
        if (m.ValueKind != JsonValueKind.Object) return null;
        var sender = m.TryGetProperty("sender", out var s) ? s.GetString() ?? "" : "";
        var body = m.TryGetProperty("body", out var b) ? b.GetString() ?? "" : "";
        var seq = m.TryGetProperty("seq", out var q) && q.ValueKind == JsonValueKind.Number ? q.GetInt64() : 0;
        var ts = m.TryGetProperty("ts", out var t) && t.ValueKind == JsonValueKind.Number ? t.GetDouble() : 0;
        return new ChatMsg(seq, sender, body, ts);
    }
}
