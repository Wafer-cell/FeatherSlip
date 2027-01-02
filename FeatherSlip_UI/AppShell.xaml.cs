namespace FeatherSlip_UI
{
    public partial class AppShell : Shell
    {
        public AppShell()
        {
            InitializeComponent();
            Routing.RegisterRoute("settings", typeof(SettingsPage));
            Routing.RegisterRoute("diag", typeof(DiagPage));
        }

        private async void SettingsClicked(object sender, EventArgs e)
        {
            FlyoutIsPresented = false;
            await GoToAsync("settings");
        }

        private async void DiagClicked(object sender, EventArgs e)
        {
            FlyoutIsPresented = false;
            await GoToAsync("diag");
        }

        private async void BackendShutdownClicked(object sender, EventArgs e)
        {
            FlyoutIsPresented = false;
            var parts = (await Backend.Participants()).Where(p => p != Backend.UiId).ToList();
            if (parts.Count == 0) return;
            await Backend.Send(Backend.UiId, "exit", parts, new Dictionary<string, object> { ["kind"] = "exit" });
        }
    }
}
