using System.Net.WebSockets;
using System.Text;
using System.Text.Json;

namespace FeatherSlip_UI
{
    public partial class MainPage : ContentPage
    {
        int count = 0;
        long lastSeq = 0;
        bool _started = false;
        ClientWebSocket? _ws;

        public MainPage()
        {
            InitializeComponent();
        }

        protected override async void OnAppearing()
        {
            base.OnAppearing();
            if (_started) return;
            _started = true;
            await Backend.Register(Backend.UiId, Backend.UiName);
            await LoadHistory();
            _ = WsLoop();
            _ = PollLoop();
        }

        private static bool IsControl(JsonElement mm)
        {
            if (!mm.TryGetProperty("meta", out var meta) || meta.ValueKind != JsonValueKind.Object) return false;
            if (!meta.TryGetProperty("kind", out var kind) || kind.ValueKind != JsonValueKind.String) return false;
            return kind.GetString() is "pause" or "exit";
        }

        private static string FormatTs(double ts)
        {
            try
            {
                return DateTimeOffset.FromUnixTimeSeconds((long)ts).LocalDateTime.ToString("yyyy-MM-dd HH:mm:ss");
            }
            catch
            {
                return "";
            }
        }

        private void Render(ChatMsg m)
        {
            bool mine = m.Sender == Backend.UiId;
            AddChat(mine ? UserMsg(m.Body) : CatMsg(m), mine ? 3 : 0);
        }

        public Grid UserMsg(string text)
        {
            var grid = new Grid
            {
                ColumnDefinitions = { new ColumnDefinition { Width = GridLength.Star } },
                RowDefinitions = { new RowDefinition { Height = GridLength.Auto } },
                ColumnSpacing = 4,
                RowSpacing = 4
            };
            var body = new Editor
            {
                Text = text,
                IsReadOnly = true,
                AutoSize = EditorAutoSizeOption.TextChanges,
                TextColor = Colors.Black
            };
            body.SetDynamicResource(VisualElement.BackgroundColorProperty, "SecondaryTextColor");
            grid.Add(body, 0, 0);
            return grid;
        }

        public Grid CatMsg(ChatMsg m)
        {
            var grid = new Grid
            {
                ColumnDefinitions = { new ColumnDefinition { Width = GridLength.Star } },
                RowDefinitions =
                {
                    new RowDefinition { Height = GridLength.Auto },
                    new RowDefinition { Height = GridLength.Auto }
                },
                ColumnSpacing = 4,
                RowSpacing = 2
            };
            var sender = new Label { Text = m.Sender, FontSize = 12, FontAttributes = FontAttributes.Bold };
            sender.SetDynamicResource(Label.TextColorProperty, "PrimaryTextColor");
            var time = new Label { Text = FormatTs(m.Ts), FontSize = 12 };
            time.SetDynamicResource(Label.TextColorProperty, "SecondaryTextColor");
            var head = new HorizontalStackLayout { Spacing = 8 };
            head.Add(sender);
            head.Add(time);
            grid.Add(head, 0, 0);

            var body = new Editor
            {
                Text = m.Body,
                IsReadOnly = true,
                AutoSize = EditorAutoSizeOption.TextChanges,
                TextColor = Colors.Black
            };
            body.SetDynamicResource(VisualElement.BackgroundColorProperty, "NavigationBarColor");
            grid.Add(body, 0, 1);
            return grid;
        }

        public void AddChat(Grid views, int direction)
        {
            ChatArea.RowDefinitions.Add(new RowDefinition { Height = GridLength.Auto });
            ChatArea.Add(views, column: direction, row: count);
            Grid.SetColumnSpan(views, 2);
            count++;
            _ = Area.ScrollToAsync(views, ScrollToPosition.End, true);
        }

        private async Task LoadHistory()
        {
            var st = await Backend.GetJson($"{Backend.ChatBase}/status");
            long seq = st is { } s && s.TryGetProperty("seq", out var q) && q.ValueKind == JsonValueKind.Number
                ? q.GetInt64() : 0;
            var after = Math.Max(0, seq - 200);
            var j = await Backend.GetJson($"{Backend.ChatBase}/history?after={after}&limit=200");
            if (j is not { } o || !o.TryGetProperty("messages", out var arr)) return;
            foreach (var e in arr.EnumerateArray())
            {
                if (IsControl(e)) continue;
                var m = ChatMsg.Parse(e);
                if (m is null || m.Seq <= lastSeq) continue;
                lastSeq = m.Seq;
                Render(m);
            }
        }

        private async Task WsLoop()
        {
            var buf = new byte[8192];
            while (true)
            {
                try
                {
                    await Backend.Register(Backend.UiId, Backend.UiName);
                    _ws = new ClientWebSocket();
                    await _ws.ConnectAsync(new Uri($"ws://127.0.0.1:8000/ws?as={Backend.UiId}"), CancellationToken.None);
                    using var ms = new MemoryStream();
                    while (_ws.State == WebSocketState.Open)
                    {
                        ms.SetLength(0);
                        WebSocketReceiveResult res;
                        do
                        {
                            res = await _ws.ReceiveAsync(buf, CancellationToken.None);
                            ms.Write(buf, 0, res.Count);
                        } while (!res.EndOfMessage);
                        if (res.MessageType == WebSocketMessageType.Close) break;
                        OnPacket(Encoding.UTF8.GetString(ms.ToArray()));
                    }
                }
                catch
                {
                }
                await Task.Delay(2000);
            }
        }

        private void OnPacket(string raw)
        {
            try
            {
                using var doc = JsonDocument.Parse(raw);
                var root = doc.RootElement;
                if (!root.TryGetProperty("type", out var t) || t.GetString() != "msg") return;
                if (!root.TryGetProperty("msg", out var mm)) return;
                if (IsControl(mm)) return;
                var m = ChatMsg.Parse(mm);
                if (m is null || m.Seq <= lastSeq) return;
                lastSeq = m.Seq;
                Dispatcher.Dispatch(() => Render(m));
            }
            catch
            {
            }
        }

        private async Task PollLoop()
        {
            while (true)
            {
                var st = await Backend.GetJson($"{Backend.StatusBase}/status");
                string hint = "";
                if (st is { } o)
                {
                    var tool = o.TryGetProperty("tool", out var tv) && tv.ValueKind == JsonValueKind.String ? tv.GetString() : null;
                    var busy = o.TryGetProperty("busy", out var bv) && bv.ValueKind == JsonValueKind.True;
                    if (tool is not null)
                    {
                        var s = o.TryGetProperty("tool_s", out var sv) && sv.ValueKind == JsonValueKind.Number ? sv.GetDouble() : 0;
                        hint = $"⚙ {tool} 运行中 {s:0.0}s";
                    }
                    else if (busy)
                    {
                        hint = "… 思考中";
                    }
                }
                Dispatcher.Dispatch(() => ToolHint.Text = hint);
                await Task.Delay(1500);
            }
        }

        private async void OnEmit(object sender, EventArgs e)
        {
            var text = InputBox.Text?.Replace("\r\n", "\n").Replace('\r', '\n').Trim();
            if (string.IsNullOrEmpty(text)) return;
            InputBox.Text = string.Empty;
            AddChat(UserMsg(text), 3);
            var parts = (await Backend.Participants()).Where(p => p != Backend.UiId).ToList();
            if (parts.Count == 0)
            {
                AddChat(UserMsg("[未连接到 FeatherChat 服务器, 消息没有发出]"), 3);
                return;
            }
            var seq = await Backend.Send(Backend.UiId, text, parts);
            if (seq is null)
                AddChat(UserMsg("[FeatherChat 服务器没有接受这条消息]"), 3);
        }
    }
}
