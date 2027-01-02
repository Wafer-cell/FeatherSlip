
namespace FeatherSlip_UI
{
    public partial class MainPage : ContentPage
    {
        int count = 0;
        public MainPage()
        {
            InitializeComponent();
        }

        private void OnEmit(object sender, EventArgs e)
        {
            AddChat(UserMsg(InputBox.Text),3);
            InputBox.Text = string.Empty;
        }
        public Grid UserMsg(string text)
        {
            var grid = new Grid
            {
                ColumnDefinitions = { new ColumnDefinition { Width = GridLength.Star }, },
                RowDefinitions = { new RowDefinition { Height = GridLength.Auto }, },
                ColumnSpacing = 4,
                RowSpacing = 4
            };
            var color = new Color(170, 151, 75);
            var texts = new Editor
            {
                Text = text,
                BackgroundColor = color,
                IsReadOnly = true,
                AutoSize = EditorAutoSizeOption.TextChanges
            };
            grid.Add(texts, 0, 0);
            return grid;
        }
        public void AddChat(Grid views,int direction)
        {
            ChatArea.RowDefinitions.Add(new RowDefinition { Height = GridLength.Auto });
            int columnStart = count % 2;
            ChatArea.Add(views, column: direction, row: count);
            Grid.SetColumnSpan(views, 2);
            count++;
        }
    }
}
