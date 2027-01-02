using System.Text;
using System.Text.Json;

namespace FeatherSlip_UI
{
    public partial class DiagPage : ContentPage
    {
        public DiagPage()
        {
            InitializeComponent();
        }

        protected override void OnAppearing()
        {
            base.OnAppearing();
            _ = Refresh();
        }

        private async void OnRefresh(object sender, EventArgs e)
        {
            await Refresh();
        }

        private static string Val(JsonElement o, string k)
        {
            if (!o.TryGetProperty(k, out var v)) return "-";
            return v.ValueKind switch
            {
                JsonValueKind.String => v.GetString() ?? "",
                JsonValueKind.True => "true",
                JsonValueKind.False => "false",
                JsonValueKind.Null => "-",
                _ => v.ToString()
            };
        }

        private async Task Refresh()
        {
            var sb = new StringBuilder();

            var chat = await Backend.GetJson($"{Backend.ChatBase}/status");
            if (chat is { } c)
            {
                sb.AppendLine("[FeatherChat :8000] 在线");
                sb.AppendLine($"  seq={Val(c, "seq")} messages={Val(c, "messages")}");
                sb.AppendLine($"  participants={Val(c, "participants")}");
                sb.AppendLine($"  online={Val(c, "online")}");
            }
            else
            {
                sb.AppendLine("[FeatherChat :8000] 不可达 (FS 后端没启动?)");
            }

            var worker = await Backend.GetText($"{Backend.WorkerBase}/check");
            sb.AppendLine($"[shell_worker :10721] {(worker ?? "不可达")}");

            var fs = await Backend.GetJson($"{Backend.StatusBase}/status");
            if (fs is { } o)
            {
                sb.AppendLine("[FeatherSlip :8002] 在线");
                sb.AppendLine($"  session={Val(o, "session")} id={Val(o, "id")} model={Val(o, "model")}");
                sb.AppendLine($"  busy={Val(o, "busy")} messages={Val(o, "messages")}");
                var tool = o.TryGetProperty("tool", out var tv) && tv.ValueKind == JsonValueKind.String ? tv.GetString() : null;
                sb.AppendLine(tool is null
                    ? "  工具: 空闲"
                    : $"  工具: {tool} 运行中 {Val(o, "tool_s")}s");
                if (o.TryGetProperty("last_tool", out var lt) && lt.ValueKind == JsonValueKind.Object)
                    sb.AppendLine($"  上次工具: {Val(lt, "name")} ({Val(lt, "ms")} ms)");
                else
                    sb.AppendLine("  上次工具: -");
            }
            else
            {
                sb.AppendLine("[FeatherSlip :8002] 不可达 (后端未启动, 或版本较旧没有 ui_status)");
            }

            Out.Text = sb.ToString();
        }
    }
}
