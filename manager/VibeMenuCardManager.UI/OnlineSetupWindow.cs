// Aether Card Manager, GPL-3.0-or-later.
// "Set up Aether Online": the helper on the user's DreamPi (over SSH) or on this computer, in three steps and in the
// main window's own look (panes, cards, chips, one primary action at a time).
//   1 Where: My DreamPi (address, SSH port, username, password) or This computer (online/service's installer for the OS).
//   2 Preview: connect; the first time, the DreamPi's host key fingerprint is shown and must be confirmed (remembered per
//     host on this PC; a changed key is refused). The installer's dry run, in plain words. Nothing is installed yet.
//   3 Install: the installer, its steps ticked as they go; then "Aether Online is ready", the companion page's link and
//     Test connection (the helper running, the dial code in place, the page answering).
//   Manage: status (running, version, room, the dial codes and when they were last put back, the last update check),
//   Update helper, Uninstall, View recent log, and the "updated from R11" switch (off until the switch to his helper).
// The password is for this window only: never saved or logged, zeroed when the window closes (Core.Online.Setup.Secret);
// the box is emptied as soon as it is read.
using Avalonia;
using Avalonia.Controls;
using Avalonia.Layout;
using Avalonia.Media;
using Avalonia.Media.Imaging;
using VibeMenuCardManager.Core.Online.Setup;

namespace VibeMenuCardManager.UI;

public sealed class OnlineSetupWindow : Window
{
    public enum Page { Where, Preview, Install, Manage }

    readonly Func<DreamPiSetup> _newDreamPi;
    readonly Func<string?, Secret?, LocalSetup> _newLocal;
    readonly Func<string, string, Task<bool>> _ask;
    readonly Action<string> _open;
    readonly UiSettings? _settings;
    ISetupTarget? _target;
    DreamPiSetup? _pi;
    SetupPlan? _plan;
    bool _manageAfterConnect;

    // 1 Where
    public readonly RadioButton DreamPiChoice = new() { GroupName = "where", IsChecked = true };
    public readonly RadioButton ThisPcChoice = new() { GroupName = "where" };
    public readonly TextBox Address = new() { PlaceholderText = "192.168.1.50 or dreampi.local" };
    public readonly TextBox SshPort = new() { Text = "22", Width = 90 };
    public readonly TextBox User = new() { Text = "pi" };
    public readonly TextBox Password = new() { PasswordChar = '•', PlaceholderText = "the DreamPi's password" };
    public readonly TextBox NetlinkDir = new() { PlaceholderText = "optional: the folder holding netlink.py" };
    public readonly TextBox SudoPassword = new() { PasswordChar = '•', PlaceholderText = "your password, for sudo" };
    public readonly Button ConnectButton = new() { Content = "Connect and preview", Classes = { "primary" } };
    public readonly Button ManageButton = new() { Content = "Manage an existing install" };
    public readonly TextBlock WhereError = new() { TextWrapping = TextWrapping.Wrap, IsVisible = false };
    readonly StackPanel _piFields = new() { Spacing = 10 };
    readonly StackPanel _pcFields = new() { Spacing = 10, IsVisible = false };
    Border? _piCard, _pcCard;

    // 2 Preview
    public readonly TextBlock PreviewTitle = new() { FontSize = 18, FontWeight = FontWeight.Bold, TextWrapping = TextWrapping.Wrap };
    public readonly TextBlock PreviewNote = new() { TextWrapping = TextWrapping.Wrap };
    public readonly StackPanel PlanList = new() { Spacing = 8 };
    public readonly Border TrustCard = new() { IsVisible = false };
    public readonly TextBlock Fingerprint = new() { FontFamily = new FontFamily("Cascadia Mono,Consolas,Menlo,monospace"), FontSize = 13, TextWrapping = TextWrapping.Wrap };
    public readonly TextBlock TrustText = new() { TextWrapping = TextWrapping.Wrap };
    public readonly Button TrustButton = new() { Content = "Trust this DreamPi", Classes = { "primary" } };
    public readonly Border ProblemCard = new() { IsVisible = false };
    public readonly TextBlock ProblemTitle = new() { FontWeight = FontWeight.SemiBold, TextWrapping = TextWrapping.Wrap };
    public readonly TextBlock ProblemText = new() { TextWrapping = TextWrapping.Wrap };
    public readonly Button InstallButton = new() { Content = "Install", Classes = { "primary" }, IsEnabled = false, IsVisible = false };
    readonly Expander _details = new() { Header = "What the installer printed", IsVisible = false, HorizontalAlignment = HorizontalAlignment.Stretch };
    readonly TextBox _raw = Mono();

    // 3 Install
    public readonly StackPanel StepList = new() { Spacing = 6 };
    public readonly Border ReadyCard = new() { IsVisible = false };
    public readonly Button PageLink = new() { IsVisible = false };
    public readonly Button TestButton = new() { Content = "Test connection" };
    public readonly StackPanel TestList = new() { Spacing = 4 };
    readonly Dictionary<string, (TextBlock Icon, TextBlock Title, TextBlock Detail)> _stepRows = [];

    // Manage
    public readonly TextBlock ManageTitle = new() { FontSize = 18, FontWeight = FontWeight.Bold, TextWrapping = TextWrapping.Wrap };
    public readonly TextBlock HelperValue = new(), VersionValue = new(), RoomValue = new(), RoutesValue = new() { TextWrapping = TextWrapping.Wrap },
                              UpdateValue = new() { TextWrapping = TextWrapping.Wrap }, SourceValue = new();
    public readonly StatusDot HelperDot = new();
    public readonly ToggleSwitch R11Toggle = new() { IsChecked = false, IsEnabled = false, OnContent = "", OffContent = "" };
    public readonly Button RefreshButton = new() { Content = "Refresh" };
    public readonly Button UpdateButton = new() { Content = "Update helper" };
    public readonly Button LogButton = new() { Content = "View recent log" };
    public readonly Button UninstallButton = new() { Content = "Uninstall…" };
    public readonly TextBox LogText = Mono();
    public readonly TextBlock ManageNote = new() { TextWrapping = TextWrapping.Wrap, IsVisible = false };

    public readonly TextBlock Busy = new() { VerticalAlignment = VerticalAlignment.Center, FontSize = 12 };
    readonly Dictionary<Page, Control> _pages = [];
    readonly Dictionary<Page, (Border Item, TextBlock Mark)> _rail = [];
    public Page Current { get; private set; } = Page.Where;
    bool _connected;

    public OnlineSetupWindow(Func<DreamPiSetup> newDreamPi, Func<string?, Secret?, LocalSetup> newLocal, Func<string, string, Task<bool>> ask,
                             Action<string>? openUrl = null, UiSettings? settings = null, Bitmap? logo = null)
    {
        _newDreamPi = newDreamPi; _newLocal = newLocal; _ask = ask; _settings = settings;
        _open = openUrl ?? (u => { try { System.Diagnostics.Process.Start(new System.Diagnostics.ProcessStartInfo(u) { UseShellExecute = true }); } catch (Exception) { } });
        Title = "Set up Aether Online";
        Width = 920; Height = 680; MinWidth = 780; MinHeight = 560;
        AppTheme.ApplyToWindow(this);
        if (settings != null)
        {
            if (!string.IsNullOrWhiteSpace(settings.OnlineSetupHost)) Address.Text = settings.OnlineSetupHost;
            if (settings.OnlineSetupPort is int p) SshPort.Text = p.ToString(System.Globalization.CultureInfo.InvariantCulture);
            if (!string.IsNullOrWhiteSpace(settings.OnlineSetupUser)) User.Text = settings.OnlineSetupUser;
        }
        DreamPiChoice.IsCheckedChanged += (_, _) => Chose();
        ConnectButton.Click += async (_, _) => await Start(manage: false);
        ManageButton.Click += async (_, _) => await Start(manage: true);
        TrustButton.Click += async (_, _) => await Trust();
        InstallButton.Click += async (_, _) => await Install();
        TestButton.Click += async (_, _) => await Test();
        PageLink.Click += (_, _) => { if (_target?.PageUrl is { } u) _open(u); };
        RefreshButton.Click += async (_, _) => await RefreshStatus();
        UpdateButton.Click += async (_, _) => await Update();
        LogButton.Click += async (_, _) => await ShowLog();
        UninstallButton.Click += async (_, _) => await Uninstall();
        foreach (var b in new[] { ConnectButton, InstallButton, TrustButton }) { b.Padding = new Thickness(16, 8); b.FontWeight = FontWeight.Bold; }
        PageLink.Background = Brushes.Transparent; PageLink.BorderThickness = new Thickness(0); PageLink.Padding = new Thickness(0);
        PageLink.Bind(Button.ForegroundProperty, "Link");
        WhereError.Bind(TextBlock.ForegroundProperty, "Warn");
        PreviewNote.Bind(TextBlock.ForegroundProperty, "Muted");
        TrustText.Bind(TextBlock.ForegroundProperty, "Muted");
        ProblemText.Bind(TextBlock.ForegroundProperty, "Muted");
        ManageNote.Bind(TextBlock.ForegroundProperty, "Muted");
        Busy.Bind(TextBlock.ForegroundProperty, "Muted");
        LogText.IsVisible = false;
        Content = Layout(logo);
        Show(Page.Where);
        Closed += (_, _) => { Password.Text = ""; SudoPassword.Text = ""; _target?.Dispose(); _target = null; };
    }

    static TextBox Mono() => new()
    {
        IsReadOnly = true, AcceptsReturn = true, TextWrapping = TextWrapping.NoWrap, FontSize = 11.5, MaxHeight = 260, MinHeight = 120,
        FontFamily = new FontFamily("Cascadia Mono,Consolas,Menlo,monospace"),
    };

    // ---------------------------------------------------------------- layout

    static TextBlock Caps(string t) => new() { Text = t, FontSize = 11, FontWeight = FontWeight.Bold, LetterSpacing = 1, [!TextBlock.ForegroundProperty] = AppTheme.Dyn("Muted") };

    static TextBlock Muted(string t, double size = 12.5) => new() { Text = t, TextWrapping = TextWrapping.Wrap, FontSize = size, [!TextBlock.ForegroundProperty] = AppTheme.Dyn("Muted") };

    static Border Card(Control child, bool accent = false) => new()
    {
        CornerRadius = new CornerRadius(10), Padding = new Thickness(14), BorderThickness = new Thickness(1), Child = child,
        [!Border.BorderBrushProperty] = AppTheme.Dyn(accent ? "Acc" : "Line"),
    };

    static Control Field(string label, Control box, string? hint = null)
    {
        var s = new StackPanel { Spacing = 4, Children = { new TextBlock { Text = label, FontWeight = FontWeight.SemiBold, FontSize = 12.5 }, box } };
        if (hint != null) s.Children.Add(Muted(hint, 11.5));
        return s;
    }

    Control Layout(Bitmap? logo)
    {
        var head = new DockPanel { Margin = new Thickness(20, 16, 20, 12) };
        if (logo != null) head.Children.Add(new Image { Source = logo, Width = 44, Height = 26.5, VerticalAlignment = VerticalAlignment.Center,
                                                        Margin = new Thickness(0, 0, 14, 0) }.Also(i => DockPanel.SetDock(i, Dock.Left)));
        head.Children.Add(new StackPanel { VerticalAlignment = VerticalAlignment.Center, Spacing = 2, Children =
        {
            new TextBlock { Text = "Set up Aether Online", FontSize = 18, FontWeight = FontWeight.Bold },
            Muted("The helper that lets your Saturn play online, on your DreamPi or on this computer. You see every change before it is made.", 13),
        } });

        // the rail: the three steps, then Manage
        var rail = new StackPanel { Spacing = 4, Margin = new Thickness(10, 14, 10, 10) };
        rail.Children.Add(Caps("SET UP").Also(c => c.Margin = new Thickness(8, 0, 0, 4)));
        foreach (var (page, n, title) in new[] { (Page.Where, "1", "Where"), (Page.Preview, "2", "Preview"), (Page.Install, "3", "Install") })
            rail.Children.Add(RailItem(page, n, title));
        rail.Children.Add(Caps("AFTERWARDS").Also(c => c.Margin = new Thickness(8, 14, 0, 4)));
        rail.Children.Add(RailItem(Page.Manage, "⚙", "Manage"));

        _pages[Page.Where] = WherePage();
        _pages[Page.Preview] = PreviewPage();
        _pages[Page.Install] = InstallPage();
        _pages[Page.Manage] = ManagePage();
        var host = new Grid();
        foreach (var p in _pages.Values) host.Children.Add(p);
        var right = new ScrollViewer { HorizontalScrollBarVisibility = Avalonia.Controls.Primitives.ScrollBarVisibility.Disabled,
                                       Content = new Border { Padding = new Thickness(22, 18), Child = host } };

        var body = new Grid { ColumnDefinitions = new ColumnDefinitions("190,*"), Margin = new Thickness(14, 0, 14, 0) };
        var leftPane = new Border { Classes = { "pane" }, Margin = new Thickness(0, 0, 5, 0), Child = rail };
        var rightPane = new Border { Classes = { "pane" }, Margin = new Thickness(5, 0, 0, 0), Child = right };
        Grid.SetColumn(rightPane, 1);
        body.Children.Add(leftPane); body.Children.Add(rightPane);

        var close = new Button { Content = "Close", IsCancel = true };
        close.Click += (_, _) => Close();
        var foot = new DockPanel { Margin = new Thickness(20, 12) };
        DockPanel.SetDock(close, Dock.Right);
        foot.Children.Add(close);
        foot.Children.Add(Busy);
        var root = new DockPanel();
        DockPanel.SetDock(head, Dock.Top); DockPanel.SetDock(foot, Dock.Bottom);
        root.Children.Add(head); root.Children.Add(foot); root.Children.Add(body);
        return root;
    }

    Control RailItem(Page page, string n, string title)
    {
        var mark = new TextBlock { Text = n, FontSize = 12, FontWeight = FontWeight.Bold, HorizontalAlignment = HorizontalAlignment.Center, VerticalAlignment = VerticalAlignment.Center };
        var bubble = new Border { Width = 24, Height = 24, CornerRadius = new CornerRadius(12), Child = mark, [!Border.BackgroundProperty] = AppTheme.Dyn("PillBg") };
        var item = new Border
        {
            CornerRadius = new CornerRadius(8), Padding = new Thickness(8, 7), BorderThickness = new Thickness(3, 0, 0, 0), BorderBrush = Brushes.Transparent,
            Child = new StackPanel { Orientation = Orientation.Horizontal, Spacing = 10, Children = { bubble, new TextBlock { Text = title, FontWeight = FontWeight.SemiBold, VerticalAlignment = VerticalAlignment.Center } } },
        };
        _rail[page] = (item, mark);
        return item;
    }

    Control WherePage()
    {
        var piCard = Card(new StackPanel { Spacing = 10, Children =
        {
            new DockPanel { Children = { DreamPiChoice.Also(r => { r.Content = new TextBlock { Text = "My DreamPi", FontSize = 15, FontWeight = FontWeight.Bold }; }) } },
            Muted("Over SSH, from this PC. The helper runs on the Pi beside DreamPi; DreamPi's own files are not changed except its dial-code list, which is backed up first."),
            _piFields,
        } }, accent: true);
        var row = new Grid { ColumnDefinitions = new ColumnDefinitions("*,12,110") };
        row.Children.Add(Field("Address", Address));
        var portField = Field("SSH port", SshPort);
        Grid.SetColumn(portField, 2);
        row.Children.Add(portField);
        SshPort.Width = double.NaN;
        var creds = new Grid { ColumnDefinitions = new ColumnDefinitions("*,12,*") };
        creds.Children.Add(Field("Username", User));
        var pw = Field("Password", Password, "Used for this session only: never saved.");
        Grid.SetColumn(pw, 2);
        creds.Children.Add(pw);
        _piFields.Children.Add(row);
        _piFields.Children.Add(creds);

        var pcCard = Card(new StackPanel { Spacing = 10, Children =
        {
            ThisPcChoice.Also(r => { r.Content = new TextBlock { Text = "This computer", FontSize = 15, FontWeight = FontWeight.Bold }; }),
            Muted(LocalSetup.ThisOs switch
            {
                LocalOs.Windows => "The helper as a task that starts when you log on, for a NetLink tunnel on this PC (netlink.py). Needs Python 3 from python.org.",
                LocalOs.Mac => "The helper as a launch agent, for a NetLink tunnel on this Mac (netlink.py). Needs python3.",
                _ => "The helper as a systemd service, for a NetLink tunnel on this PC (netlink.py). Needs python3 and sudo.",
            }),
            _pcFields,
        } });
        _pcFields.Children.Add(Field("NetLink tunnel folder", NetlinkDir, "Its netlink_config.ini gets dial code 7926. Leave empty to add it yourself later."));
        if (LocalSetup.ThisOs == LocalOs.Linux) _pcFields.Children.Add(Field("Password", SudoPassword, "For sudo; used for this session only, never saved."));

        _piCard = piCard; _pcCard = pcCard;
        var buttons = new StackPanel { Orientation = Orientation.Horizontal, Spacing = 10, Children = { ConnectButton, ManageButton } };
        return new StackPanel { Spacing = 14, Children =
        {
            new TextBlock { Text = "Where should the helper run?", FontSize = 18, FontWeight = FontWeight.Bold },
            Muted("One helper per household answers dial code 7926 for every Saturn in it. A DreamPi is the usual place.", 13),
            piCard, pcCard, buttons, WhereError,
        } };
    }

    Control PreviewPage()
    {
        TrustCard.Child = Card(new StackPanel { Spacing = 10, Children =
        {
            new TextBlock { Text = "Is this your DreamPi?", FontSize = 15, FontWeight = FontWeight.Bold },
            TrustText,
            new Border { CornerRadius = new CornerRadius(6), Padding = new Thickness(10, 8), Child = Fingerprint, [!Border.BackgroundProperty] = AppTheme.Dyn("PillBg") },
            Muted("To check it on the Pi: ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub (or the ecdsa / rsa key).", 11.5),
            new StackPanel { Orientation = Orientation.Horizontal, Spacing = 10, Children = { TrustButton, new Button { Content = "Cancel" }.Also(b => b.Click += (_, _) => Show(Page.Where)) } },
        } }, accent: true);
        ProblemCard.Child = Card(new DockPanel { Children =
        {
            new TextBlock { Text = "!", FontSize = 18, FontWeight = FontWeight.Bold, Width = 24, [!TextBlock.ForegroundProperty] = AppTheme.Dyn("Warn") }.Also(t => DockPanel.SetDock(t, Dock.Left)),
            new StackPanel { Spacing = 4, Children = { ProblemTitle, ProblemText } },
        } });
        _details.Content = _raw;
        var back = new Button { Content = "Back" };
        back.Click += (_, _) => Show(Page.Where);
        return new StackPanel { Spacing = 14, Children =
        {
            PreviewTitle, PreviewNote, TrustCard, ProblemCard,
            Card(PlanList).Also(c => c.Bind(IsVisibleProperty, new Avalonia.Data.Binding(nameof(PlanList.IsVisible)) { Source = PlanList })),
            _details,
            new StackPanel { Orientation = Orientation.Horizontal, Spacing = 10, Children = { InstallButton, back } },
        } };
    }

    Control InstallPage()
    {
        PageLink.Content = new TextBlock { TextDecorations = TextDecorations.Underline };
        ReadyCard.Child = Card(new StackPanel { Spacing = 10, Children =
        {
            new StackPanel { Orientation = Orientation.Horizontal, Spacing = 10, Children =
            {
                new TextBlock { Text = "✓", FontSize = 22, FontWeight = FontWeight.Bold, [!TextBlock.ForegroundProperty] = AppTheme.Dyn("Green") },
                new TextBlock { Text = "Aether Online is ready", FontSize = 18, FontWeight = FontWeight.Bold, VerticalAlignment = VerticalAlignment.Center },
            } },
            Muted("On the Saturn: Aether Online in the library. The companion page shows who is in your room and lets you swap discs from a phone or PC on your home network."),
            new StackPanel { Orientation = Orientation.Horizontal, Spacing = 8, Children = { new TextBlock { Text = "Companion page:", FontWeight = FontWeight.SemiBold }, PageLink } },
            new StackPanel { Orientation = Orientation.Horizontal, Spacing = 10, Children =
            {
                TestButton,
                new Button { Content = "Manage" }.Also(b => b.Click += async (_, _) => { Show(Page.Manage); await RefreshStatus(); }),
            } },
            TestList,
        } }, accent: true);
        return new StackPanel { Spacing = 14, Children =
        {
            new TextBlock { Text = "Installing", FontSize = 18, FontWeight = FontWeight.Bold },
            Card(StepList),
            ReadyCard,
        } };
    }

    Control ManagePage()
    {
        var grid = new Grid { ColumnDefinitions = new ColumnDefinitions("170,*"), RowDefinitions = new RowDefinitions("Auto,Auto,Auto,Auto,Auto,Auto"), RowSpacing = 9 };
        void Row(int r, string label, Control value)
        {
            var l = new TextBlock { Text = label, FontWeight = FontWeight.SemiBold, [!TextBlock.ForegroundProperty] = AppTheme.Dyn("Muted") };
            Grid.SetRow(l, r); Grid.SetRow(value, r); Grid.SetColumn(value, 1);
            grid.Children.Add(l); grid.Children.Add(value);
        }
        Row(0, "Helper", new StackPanel { Orientation = Orientation.Horizontal, Spacing = 8, Children = { HelperDot, HelperValue } });
        Row(1, "Version", VersionValue);
        Row(2, "Room", RoomValue);
        Row(3, "Dial codes", RoutesValue);
        Row(4, "Last update check", UpdateValue);
        Row(5, "Updates from", SourceValue);
        var r11 = Card(new DockPanel { Children =
        {
            R11Toggle.Also(t => DockPanel.SetDock(t, Dock.Right)),
            new StackPanel { Spacing = 2, Children =
            {
                new TextBlock { Text = "Keep the helper updated from R11", FontWeight = FontWeight.SemiBold, [!TextBlock.ForegroundProperty] = AppTheme.Dyn("Disabled") },
                Muted("Available after the switch to R11's helper.", 12),
            } },
        } });
        ToolTip.SetTip(R11Toggle, "Available after the switch to R11's helper");
        var actions = new WrapPanel { Children = { RefreshButton, UpdateButton, LogButton, UninstallButton } };
        foreach (Control c in actions.Children) c.Margin = new Thickness(0, 0, 10, 8);
        return new StackPanel { Spacing = 14, Children =
        {
            ManageTitle, Card(grid), r11, actions, ManageNote, LogText,
        } };
    }

    // ---------------------------------------------------------------- navigation

    public void Show(Page page)
    {
        Current = page;
        foreach (var (p, c) in _pages) c.IsVisible = p == page;
        int at = (int)page;
        foreach (var (p, (item, mark)) in _rail)
        {
            bool on = p == page, done = p != Page.Manage && page != Page.Manage && (int)p < at;
            item.Bind(Border.BackgroundProperty, on ? "Selection" : "Clear");
            item.Bind(Border.BorderBrushProperty, on ? "Acc" : "Clear");
            item.Opacity = p == Page.Manage && !_connected && !on ? 0.55 : 1;
            mark.Text = done ? "✓" : p switch { Page.Where => "1", Page.Preview => "2", Page.Install => "3", _ => "⚙" };
            mark.Bind(TextBlock.ForegroundProperty, done ? "Green" : on ? "Acc2" : "Text");
        }
    }

    void Chose()
    {
        bool pi = DreamPiChoice.IsChecked == true;
        _piFields.IsVisible = pi;
        _pcFields.IsVisible = !pi;
        _piCard?.Bind(Border.BorderBrushProperty, pi ? "Acc" : "Line");
        _pcCard?.Bind(Border.BorderBrushProperty, pi ? "Line" : "Acc");
        ConnectButton.Content = pi ? "Connect and preview" : "Preview";
        ManageButton.Content = pi ? "Manage an existing install" : "Manage";
        WhereError.IsVisible = false;
    }

    void SetBusy(string? text)
    {
        Busy.Text = text ?? "";
        foreach (var b in new[] { ConnectButton, ManageButton, TrustButton, TestButton, RefreshButton, UpdateButton, LogButton, UninstallButton })
            b.IsEnabled = text == null;
        if (text != null) InstallButton.IsEnabled = false;
    }

    void WhereProblem(string text)
    {
        WhereError.Text = text;
        WhereError.IsVisible = true;
        Show(Page.Where);
    }

    void Problem(string title, string text)
    {
        ProblemTitle.Text = title;
        ProblemText.Text = text;
        ProblemCard.IsVisible = true;
    }

    // ---------------------------------------------------------------- 1 and 2: connect, trust, preview

    /// <summary>Connect and preview (or manage): DreamPi over SSH, or this computer.</summary>
    public async Task Start(bool manage)
    {
        WhereError.IsVisible = false;
        _manageAfterConnect = manage;
        _target?.Dispose();
        _target = null; _pi = null; _plan = null; _connected = false;
        if (ThisPcChoice.IsChecked == true)
        {
            var sudo = LocalSetup.ThisOs == LocalOs.Linux ? new Secret(SudoPassword.Text) : null;
            SudoPassword.Text = "";
            _target = _newLocal(NetlinkDir.Text?.Trim(), sudo);
            _connected = true;
            if (manage) { Show(Page.Manage); await RefreshStatus(); }
            else await Preview();
            return;
        }
        string host = (Address.Text ?? "").Trim(), user = (User.Text ?? "").Trim();
        if (host.Length == 0) { WhereProblem("Type the DreamPi's address (its IP, as your router lists it, or dreampi.local)."); return; }
        if (!int.TryParse(SshPort.Text, out int port) || port is < 1 or > 65535) { WhereProblem("The SSH port is a number from 1 to 65535 (22 unless you changed it)."); return; }
        if (user.Length == 0) { WhereProblem("Type the username you log in to the DreamPi with (pi, unless you changed it)."); return; }
        if (string.IsNullOrEmpty(Password.Text)) { WhereProblem("Type the DreamPi's password. It is used for this session only and never saved."); return; }
        var secret = new Secret(Password.Text);
        Password.Text = "";
        if (_settings != null)
        {
            _settings.OnlineSetupHost = host; _settings.OnlineSetupPort = port; _settings.OnlineSetupUser = user;
            _settings.Save();
        }
        _pi = _newDreamPi();
        _target = _pi;
        PreviewTitle.Text = "Connecting to " + new SshTarget(host, port, user);
        PreviewNote.Text = "";
        PlanList.IsVisible = false; TrustCard.IsVisible = false; ProblemCard.IsVisible = false; _details.IsVisible = false;
        InstallButton.IsEnabled = InstallButton.IsVisible = false;
        Show(Page.Preview);
        SetBusy("Connecting…");
        ConnectOutcome o;
        try { o = await _pi.ConnectAsync(new SshTarget(host, port, user), secret); }
        finally { SetBusy(null); }
        await AfterConnect(o);
    }

    async Task AfterConnect(ConnectOutcome o)
    {
        switch (o.Kind)
        {
            case ConnectKind.Connected:
                _connected = true;
                if (_manageAfterConnect) { Show(Page.Manage); await RefreshStatus(); }
                else await Preview();
                break;
            case ConnectKind.NeedsTrust:
                PreviewTitle.Text = "Confirm the DreamPi's identity";
                PreviewNote.Text = "Nothing has been sent to it yet, not even the password.";
                TrustText.Text = o.Message;
                Fingerprint.Text = o.Fingerprint;
                TrustCard.IsVisible = true;
                Show(Page.Preview);
                break;
            case ConnectKind.KeyChanged:
                PreviewTitle.Text = "The DreamPi's identity changed";
                PreviewNote.Text = "";
                Problem("Not connected: the host key is not the one this PC trusted", o.Message + $"\n\nTrusted: {o.Known}\nNow:     {o.Fingerprint}");
                Show(Page.Preview);
                break;
            default:
                WhereProblem(o.Message + (o.Kind == ConnectKind.AuthFailed ? " Type the password again." : ""));
                break;
        }
    }

    public async Task Trust()
    {
        if (_pi is not { AwaitingTrust: true }) return;
        TrustCard.IsVisible = false;
        SetBusy("Connecting…");
        ConnectOutcome o;
        try { o = await _pi.TrustAsync(); }
        finally { SetBusy(null); }
        await AfterConnect(o);
    }

    public async Task Preview()
    {
        if (_target == null) return;
        bool pi = _target is DreamPiSetup;
        PreviewTitle.Text = "Here is what will happen on " + _target.Name;
        PreviewNote.Text = pi ? "Nothing has been changed yet: the installer was copied to ~/aether-kit on the DreamPi and run in its look-only mode (--dry-run)."
                              : "Nothing has been changed yet: the installer ran in its look-only mode (--dry-run).";
        TrustCard.IsVisible = false; ProblemCard.IsVisible = false;
        InstallButton.IsEnabled = InstallButton.IsVisible = false;
        PlanList.Children.Clear();
        Show(Page.Preview);
        SetBusy("Looking at " + _target.Name + "…");
        try { _plan = await _target.PreviewAsync(); }
        catch (Exception e) when (e is not OutOfMemoryException) { _plan = new SetupPlan { Refused = "The connection failed: " + e.Message }; }
        finally { SetBusy(null); }
        foreach (var step in _plan.Steps)
            PlanList.Children.Add(new DockPanel { Children =
            {
                new TextBlock { Text = "•", Width = 18, FontWeight = FontWeight.Bold, [!TextBlock.ForegroundProperty] = AppTheme.Dyn("Acc2") }.Also(t => DockPanel.SetDock(t, Dock.Left)),
                new TextBlock { Text = step, TextWrapping = TextWrapping.Wrap },
            } });
        PlanList.IsVisible = PlanList.Children.Count > 0;
        _raw.Text = _plan.Raw;
        _details.IsVisible = _plan.Raw.Length > 0;
        if (_plan.Refused != null)
        {
            Problem("Nothing will be installed", _plan.Refused);
            PreviewNote.Text = pi ? "Nothing was changed. Only the installer was copied to ~/aether-kit." : "Nothing was changed.";
        }
        InstallButton.IsEnabled = InstallButton.IsVisible = _plan.Refused == null;
    }

    // ---------------------------------------------------------------- 3: install, test

    void StepUpdate(SetupStep s)
    {
        if (!_stepRows.TryGetValue(s.Id, out var row))
        {
            row = (new TextBlock { Width = 22, FontWeight = FontWeight.Bold, FontSize = 15 }, new TextBlock { FontWeight = FontWeight.SemiBold, TextWrapping = TextWrapping.Wrap },
                   new TextBlock { TextWrapping = TextWrapping.Wrap, FontSize = 12, [!TextBlock.ForegroundProperty] = AppTheme.Dyn("Muted") });
            _stepRows[s.Id] = row;
            StepList.Children.Add(new DockPanel { Children = { row.Icon.Also(i => DockPanel.SetDock(i, Dock.Left)), new StackPanel { Spacing = 1, Children = { row.Title, row.Detail } } } });
        }
        row.Title.Text = s.Title;
        row.Detail.Text = s.Detail;
        row.Detail.IsVisible = s.Detail.Length > 0;
        (row.Icon.Text, string color) = s.State switch
        {
            StepState.Done => ("✓", "Green"),
            StepState.Failed => ("!", "Warn"),
            StepState.Running => ("›", "Acc2"),
            StepState.Skipped => ("–", "Muted"),
            _ => ("·", "Muted"),
        };
        row.Icon.Bind(TextBlock.ForegroundProperty, color);
        row.Title.Opacity = s.State == StepState.Waiting ? 0.6 : 1;
    }

    sealed class Now<T>(Action<T> f) : IProgress<T> { public void Report(T v) => f(v); }

    async Task<bool> RunSteps(Func<IProgress<SetupStep>, Task<bool>> run, string busy)
    {
        StepList.Children.Clear();
        _stepRows.Clear();
        ReadyCard.IsVisible = false;
        TestList.Children.Clear();
        Show(Page.Install);
        SetBusy(busy);
        bool ok;
        try { ok = await run(new Now<SetupStep>(StepUpdate)); }
        catch (Exception e) when (e is not OutOfMemoryException)
        {
            StepUpdate(new SetupStep("error", "The connection failed", StepState.Failed, e.Message));
            ok = false;
        }
        finally { SetBusy(null); }
        if (ok)
        {
            ReadyCard.IsVisible = true;
            PageLink.IsVisible = _target?.PageUrl != null;
            if (PageLink.Content is TextBlock t) t.Text = _target?.PageUrl ?? "";
        }
        return ok;
    }

    public async Task<bool> Install()
    {
        if (_target == null || _plan is not { Refused: null }) return false;
        return await RunSteps(p => _target.InstallAsync(p), "Installing on " + _target.Name + "…");
    }

    public async Task Test()
    {
        if (_target == null) return;
        TestList.Children.Clear();
        SetBusy("Testing…");
        List<SetupCheck> checks;
        try { checks = await _target.TestAsync(); }
        catch (Exception e) when (e is not OutOfMemoryException) { checks = [new SetupCheck("Connection", false, e.Message)]; }
        finally { SetBusy(null); }
        foreach (var c in checks)
            TestList.Children.Add(new DockPanel { Children =
            {
                new TextBlock { Text = c.Ok ? "✓" : "!", Width = 22, FontWeight = FontWeight.Bold, [!TextBlock.ForegroundProperty] = AppTheme.Dyn(c.Ok ? "Green" : "Warn") }.Also(t => DockPanel.SetDock(t, Dock.Left)),
                new TextBlock { TextWrapping = TextWrapping.Wrap, Inlines = [new Avalonia.Controls.Documents.Run(c.Title) { FontWeight = FontWeight.SemiBold }, new Avalonia.Controls.Documents.Run("  " + c.Detail)] },
            } });
    }

    // ---------------------------------------------------------------- Manage

    public async Task RefreshStatus()
    {
        if (_target == null) { ManageTitle.Text = "Connect first"; ManageNote.Text = "Choose where the helper runs and click Manage."; ManageNote.IsVisible = true; return; }
        ManageTitle.Text = "Aether Online on " + _target.Name;
        SetBusy("Reading the status…");
        SetupStatus st;
        try { st = await _target.StatusAsync(); }
        catch (Exception e) when (e is not OutOfMemoryException) { st = new SetupStatus { Error = "The connection failed: " + e.Message }; }
        finally { SetBusy(null); }
        HelperValue.Text = !st.Installed ? "Not installed" : st.Running ? (st.Shared ? "Running (R11's helper)" : "Running") : "Stopped";
        HelperDot.Fill(st.Running ? "Green" : "Warn");
        VersionValue.Text = st.HelperVersion is int v ? v.ToString(System.Globalization.CultureInfo.InvariantCulture) : "—";
        RoomValue.Text = st.Room is { } r ? (r == "-1" ? "-1 (the lobby everyone meets in)" : r) : "—";
        RoutesValue.Text = st.Installed ? st.RoutesText : "—";
        UpdateValue.Text = st.UpdateChecked is { } t ? SetupStatus.Local(t) + (st.UpdateResult is { } res ? $" ({Plain(res)})" : "") : "Not yet";
        SourceValue.Text = st.Source == "r11" ? "R11's switchboard helper" : "Aether (this project)";
        ManageNote.Text = st.Error ?? "";
        ManageNote.IsVisible = st.Error != null;
        UpdateButton.IsEnabled = UninstallButton.IsEnabled = _target != null;
    }

    static string Plain(string result) => result switch
    {
        "current" => "up to date",
        "swapped" => "updated",
        "busy" => "waiting for a game to end",
        "no manifest" => "could not reach GitHub",
        "refused before" => "a release that failed before was skipped",
        _ => result,
    };

    public async Task<bool> Update()
    {
        if (_target is DreamPiSetup pi)
        {
            if (_plan == null) _plan = await pi.PreviewAsync();
            if (_plan.Refused != null) { Problem("Nothing will be installed", _plan.Refused); Show(Page.Preview); return false; }
            return await RunSteps(p => pi.UpdateAsync(p), "Updating the helper on " + pi.Name + "…");
        }
        if (_target == null) return false;
        _plan ??= new SetupPlan();
        return await RunSteps(p => _target.InstallAsync(p), "Updating the helper on " + _target.Name + "…");
    }

    public async Task<bool> Uninstall()
    {
        if (_target == null) return false;
        if (!await _ask("Uninstall Aether Online?", $"This removes the helper, its services and Aether's dial codes from {_target.Name} (the settings file is backed up first). Anything that is not Aether's is left as it is."))
            return false;
        SetBusy("Uninstalling…");
        (bool ok, string text) r;
        try { r = await _target.UninstallAsync(); }
        catch (Exception e) when (e is not OutOfMemoryException) { r = (false, e.Message); }
        finally { SetBusy(null); }
        LogText.Text = r.text;
        LogText.IsVisible = r.text.Length > 0;
        if (r.ok) await RefreshStatus();
        ManageNote.IsVisible = true;
        ManageNote.Text = r.ok ? "Aether Online was removed from " + _target.Name + "." : "Uninstall did not finish: " + r.text;
        return r.ok;
    }

    public async Task ShowLog()
    {
        if (_target == null) return;
        SetBusy("Reading the log…");
        try { LogText.Text = await _target.LogAsync(); }
        catch (Exception e) when (e is not OutOfMemoryException) { LogText.Text = e.Message; }
        finally { SetBusy(null); }
        LogText.IsVisible = true;
    }
}

/// <summary>The small status dot beside "Running" (a theme color by name).</summary>
public sealed class StatusDot : Border
{
    public StatusDot() { Width = 10; Height = 10; CornerRadius = new CornerRadius(5); VerticalAlignment = VerticalAlignment.Center; this.Bind(BackgroundProperty, "Placeholder"); }
    public void Fill(string color) => this.Bind(BackgroundProperty, color);
}
