namespace FeatherSlip_UI
{
    public partial class SettingsPage : ContentPage
    {
        public SettingsPage()
        {
            InitializeComponent();
            CmdBox.Placeholder = "命令，如 /cost";
            UiNameBox.Placeholder = Backend.UiName;
        }

        void OnBackClicked(object sender, EventArgs e)
        {
            Navigation.PopAsync();
        }

        void RefreshData(object sender, EventArgs e)
        {
            ChatAddr.Text = Backend.ChatBase;
            StatusAddr.Text = Backend.StatusBase;
            WorkerAddr.Text = Backend.WorkerBase;
            UiNameBox.Placeholder = Backend.UiName;
        }

        void UpdateUiName(object sender, EventArgs e)
        {
            var name = UiNameBox.Text?.Trim();
            if (string.IsNullOrEmpty(name))
            {
                UiNameBox.Placeholder = Backend.UiName;
                return;
            }
            Backend.UiName = name;
            UiNameBox.Text = "";
            UiNameBox.Placeholder = Backend.UiName;
        }

        async void SendCmd(object sender, EventArgs e)
        {
            var text = CmdBox.Text?.Trim();
            if (string.IsNullOrEmpty(text)) return;
            if (!text.StartsWith("/")) text = "/" + text;
            CmdBox.Text = "";
            var (ok, lines) = await Backend.Command(text);
            CmdOut.Text = lines is { Length: > 0 }
                ? string.Join("\n", lines)
                : ok ? "(无输出)" : "发送失败: FS 后端没响应";
        }
    }
}
