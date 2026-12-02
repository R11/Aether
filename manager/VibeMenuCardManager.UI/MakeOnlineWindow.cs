// Aether Card Manager, GPL-3.0-or-later.
// "Make Aether Online discs from my images…": every game on the Aether Online games list, which of the user's own images
// a listed patch is for (found by size and CRC32 of the data track, Core/Online/OnlinePatcher.Find), what kind of copy
// it matched (TOSEC US / TOSEC JP / Redump: from the games list's own label when it has one, else read from the
// image's file name), and, once Make is pressed, each disc's progress and result. Writing goes through the owner
// (MainWindow.MakeFoundAsync: the card write confirmation, the patch download, ONLINE.IDX); nothing here writes.
using Avalonia;
using Avalonia.Controls;
using Avalonia.Layout;
using Avalonia.Media;
using Avalonia.Platform.Storage;
using System.Text.RegularExpressions;
using VibeMenuCardManager.Core.Online;

namespace VibeMenuCardManager.UI;

public sealed partial class MakeOnlineWindow : Window
{
    readonly OnlineGames _list;
    readonly Func<string, Task<List<OnlineSourceFound>>> _find;
    readonly Func<IReadOnlyList<OnlineSourceFound>, Action<OnlineSourceFound, string, bool?>, Task> _make;
    readonly StackPanel _rows = new() { Spacing = 2 };
    readonly Dictionary<OnlineGame, (TextBlock Line2, Border Status, TextBlock StatusText)> _ui = [];
    public readonly TextBlock FolderText = new() { VerticalAlignment = VerticalAlignment.Center, TextTrimming = TextTrimming.CharacterEllipsis };
    public readonly Button ChooseButton = new() { Content = "Choose folder…" };
    public readonly Button MakeButton = new() { Content = "Make discs", Classes = { "primary" }, IsEnabled = false };
    public readonly TextBlock Summary = new() { TextWrapping = TextWrapping.Wrap };
    public List<OnlineSourceFound> Found { get; private set; } = [];

    public MakeOnlineWindow(OnlineGames list, Func<string, Task<List<OnlineSourceFound>>> find,
                            Func<IReadOnlyList<OnlineSourceFound>, Action<OnlineSourceFound, string, bool?>, Task> make)
    {
        _list = list; _find = find; _make = make;
        Title = "Make Aether Online discs from my images";
        Width = 940; Height = 640;
        AppTheme.ApplyToWindow(this);
        Summary.Bind(TextBlock.ForegroundProperty, "Muted");
        FolderText.Bind(TextBlock.ForegroundProperty, "Muted");
        FolderText.Text = "No folder chosen yet";
        var intro = new TextBlock
        {
            TextWrapping = TextWrapping.Wrap, Margin = new Thickness(0, 0, 0, 10),
            Text = "Choose the folder with your own disc images. Each game on the Aether Online list is matched by its data track (size and CRC32); " +
                   "only the patch is downloaded, never a game. Each disc made goes to /AetherOnlineGames on the card.",
        };
        var folderRow = new DockPanel { Margin = new Thickness(0, 0, 0, 10) };
        DockPanel.SetDock(ChooseButton, Dock.Right);
        folderRow.Children.Add(ChooseButton);
        folderRow.Children.Add(new StackPanel { Orientation = Orientation.Horizontal, Spacing = 6, Children =
        {
            new TextBlock { Text = "Your images:", FontWeight = FontWeight.SemiBold, VerticalAlignment = VerticalAlignment.Center }, FolderText,
        } });
        ChooseButton.Click += async (_, _) =>
        {
            var picked = await StorageProvider.OpenFolderPickerAsync(new FolderPickerOpenOptions { Title = "Your disc images" });
            if (picked.Count > 0 && picked[0].TryGetLocalPath() is string p) await Search(p);
        };
        MakeButton.Click += async (_, _) => await MakeAll();
        var close = new Button { Content = "Close", IsDefault = true };
        close.Click += (_, _) => Close();
        var head = new Grid { ColumnDefinitions = new ColumnDefinitions("*,120,170"), Margin = new Thickness(6, 0, 6, 4) };
        foreach (var (t, c) in new[] { ("GAME", 0), ("PLAYERS", 1), ("STATUS", 2) })
        {
            var h = new TextBlock { Text = t, FontSize = 11, FontWeight = FontWeight.Bold, LetterSpacing = 1, [!TextBlock.ForegroundProperty] = AppTheme.Dyn("Muted") };
            Grid.SetColumn(h, c);
            head.Children.Add(h);
        }
        foreach (var g in list.Games) _rows.Children.Add(Row(g));
        var bottom = new DockPanel { Margin = new Thickness(0, 10, 0, 0) };
        var buttons = new StackPanel { Orientation = Orientation.Horizontal, Spacing = 8, Children = { close, MakeButton } };
        DockPanel.SetDock(buttons, Dock.Right);
        bottom.Children.Add(buttons);
        bottom.Children.Add(Summary);
        var dock = new DockPanel { Margin = new Thickness(16) };
        foreach (var c in new Control[] { intro, folderRow, head }) { DockPanel.SetDock(c, Dock.Top); dock.Children.Add(c); }
        DockPanel.SetDock(bottom, Dock.Bottom);
        dock.Children.Add(bottom);
        dock.Children.Add(new ScrollViewer { Content = _rows });
        Content = dock;
        Refresh();
    }

    Control Row(OnlineGame g)
    {
        var grid = new Grid { ColumnDefinitions = new ColumnDefinitions("*,120,170"), Margin = new Thickness(6, 4) };
        var line2 = new TextBlock { FontSize = 11.5, TextTrimming = TextTrimming.CharacterEllipsis, [!TextBlock.ForegroundProperty] = AppTheme.Dyn("Muted") };
        var title = new StackPanel { Children = { new TextBlock { Text = Pretty(g.Title), FontWeight = FontWeight.SemiBold }, line2 } };
        var players = new TextBlock { Text = g.MinPlayers == g.Seats ? $"{g.Seats}" : $"{g.MinPlayers}-{g.Seats}", VerticalAlignment = VerticalAlignment.Center };
        if (g.PerSaturn > 1) players.Text += $" ({g.PerSaturn} a Saturn)";
        var statusText = new TextBlock { FontSize = 11, FontWeight = FontWeight.SemiBold };
        var status = new Border { CornerRadius = new CornerRadius(10), Padding = new Thickness(8, 2), HorizontalAlignment = HorizontalAlignment.Left,
                                  VerticalAlignment = VerticalAlignment.Center, [!Border.BackgroundProperty] = AppTheme.Dyn("PillBg"), Child = statusText };
        Grid.SetColumn(players, 1); Grid.SetColumn(status, 2);
        grid.Children.Add(title); grid.Children.Add(players); grid.Children.Add(status);
        _ui[g] = (line2, status, statusText);
        return grid;
    }

    /// <summary>"SATURN BOMBERMAN" -> "Saturn Bomberman"; a build tag (H8, W17, 4P) kept as it is.</summary>
    static string Pretty(string t) => string.Join(' ', t.Split(' ').Select(w =>
        w.Length <= 3 && w.Any(char.IsAsciiDigit) || w is "II" or "III" or "XBAND" ? w : w.Length == 0 ? w : w[0] + w[1..].ToLowerInvariant()));

    [GeneratedRegex(@"\((19|20)\d\d\)\(", RegexOptions.CultureInvariant)]
    private static partial Regex TosecRe();

    /// <summary>What kind of copy matched: the games list's own label when it has one, else the image's name read the
    /// TOSEC way ("Title (1996)(Sega)(US)") or the Redump way ("Title (USA)").</summary>
    public static string MatchLabel(OnlineSourceFound f)
    {
        string n = Path.GetFileName(f.Source);
        string cue = OnlinePatcher.CueOf(f.Source) is string c ? Path.GetFileName(c) : n;
        if (TosecRe().IsMatch(cue) || TosecRe().IsMatch(n))
        {
            string r = cue.Contains("(JP)", StringComparison.Ordinal) || cue.Contains("(Japan", StringComparison.Ordinal) ? "JP"
                     : cue.Contains("(US)", StringComparison.Ordinal) || cue.Contains("(USA", StringComparison.Ordinal) ? "US" : "";
            return r == "" ? "TOSEC" : "TOSEC " + r;
        }
        return "Redump";
    }

    void SetStatus(OnlineGame g, string text, string fg)
    {
        var (_, _, t) = _ui[g];
        t.Text = text;
        t.Bind(TextBlock.ForegroundProperty, fg);
    }

    /// <summary>Each row's second line and status from Found (and the list's own state when nothing is found).</summary>
    void Refresh()
    {
        foreach (var g in _list.Games)
        {
            var (line2, _, _) = _ui[g];
            var f = Found.FirstOrDefault(x => x.Game == g);
            string need = string.Join(" or ", g.Base.Select(b => $"{b.Product} {b.Region} {b.Version}".Trim()));
            if (f != null)
            {
                line2.Text = $"Your image: {Path.GetFileName(OnlinePatcher.CueOf(f.Source) ?? f.Source)} · {MatchLabel(f)}";
                ToolTip.SetTip(line2, f.Source);
                SetStatus(g, "Ready to make", "Green");
            }
            else if (g.Patches.Count == 0)
            {
                line2.Text = "Base disc: " + (need == "" ? "not listed" : need);
                SetStatus(g, "No patch published yet", "Muted");
            }
            else
            {
                line2.Text = "Needs your copy of " + (need == "" ? "the base disc" : need);
                SetStatus(g, FolderText.Text == "No folder chosen yet" ? "Choose a folder" : "No matching image", "Warn");
            }
        }
        int ready = Found.Count;
        MakeButton.IsEnabled = ready > 0;
        MakeButton.Content = ready > 0 ? $"Make {ready} disc{(ready == 1 ? "" : "s")}" : "Make discs";
        Summary.Text = $"{_list.Games.Count} games on the Aether Online list · {_list.Games.Count(g => g.Patches.Count > 0)} with a patch · {ready} matched your images";
    }

    /// <summary>Looks in `dir` for the images the list's patches are for.</summary>
    public async Task Search(string dir)
    {
        FolderText.Text = dir;
        Summary.Text = "Looking for the images the patches are for (size, then CRC32)...";
        ChooseButton.IsEnabled = false;
        try { Found = await _find(dir); }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException) { Found = []; Summary.Text = $"Could not read {dir}: {e.Message}"; }
        finally { ChooseButton.IsEnabled = true; }
        Refresh();
    }

    /// <summary>Shows a given result (tests and screenshots).</summary>
    public void ShowFound(string dir, List<OnlineSourceFound> found) { FolderText.Text = dir; Found = found; Refresh(); }

    /// <summary>A disc's progress or result: ok null = working, true = made, false = failed.</summary>
    public void Report(OnlineSourceFound f, string text, bool? ok) =>
        SetStatus(f.Game, text, ok == null ? "Acc2" : ok.Value ? "Green" : "Warn");

    async Task MakeAll()
    {
        if (Found.Count == 0) return;
        MakeButton.IsEnabled = ChooseButton.IsEnabled = false;
        foreach (var f in Found) Report(f, "Waiting", null);
        try { await _make(Found, Report); }
        finally { ChooseButton.IsEnabled = true; }
        int made = Found.Count(f => _ui[f.Game].StatusText.Text?.StartsWith("Made", StringComparison.Ordinal) == true);
        Summary.Text = $"{made} of {Found.Count} disc(s) made in /AetherOnlineGames; ONLINE.IDX updated.";
    }
}
