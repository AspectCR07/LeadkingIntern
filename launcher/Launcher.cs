// The desktop icon. Finds the main PC and opens the app in its own window using Edge or Chrome.
// Built with the C# compiler that is part of Windows, so it needs nothing installed (Windows 7 with .NET 4, or later).
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Net;
using System.Net.NetworkInformation;
using System.Net.Sockets;
using System.Reflection;
using System.Text;
using System.Text.RegularExpressions;
using System.Threading;
using System.Windows.Forms;
using System.Xml;
using Microsoft.Win32;

[assembly: AssemblyTitle("Leadking Suite")]
[assembly: AssemblyProduct("Leadking Suite")]
[assembly: AssemblyCopyright("Copyright (c) 2026 Mitthilesh")]
[assembly: AssemblyVersion("1.2.1.0")]

static class Program {
    const int Port = 8420, FindPort = 8421;
    static readonly string Home = Path.GetDirectoryName(Application.ExecutablePath);
    static readonly string Saved = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "LeadkingSuite", "connection.txt");

    [STAThread]
    static int Main(string[] args) {
        if (args.Length > 0 && args[0] == "--find") { string a = Find(null); if (a != null) File.WriteAllText(args[1], a); return a == null ? 1 : 0; }
        Application.EnableVisualStyles();
        if (args.Length > 0 && args[0].StartsWith("leadking:", StringComparison.OrdinalIgnoreCase)) return Letter.Open(args[0]);
        Application.Run(new Finder());
        return 0;
    }

    // Only when installed for one user, and only when that person opens the app: otherwise Windows itself keeps the server running.
    public static bool StartServer() {
        string mark = Path.Combine(Home, "server-data.txt"), exe = Path.Combine(Home, "LeadkingProgram", "python", "pythonw.exe"), main = Path.Combine(Home, "LeadkingProgram", "app", "server", "main.py");
        if (!File.Exists(mark) || !File.Exists(exe)) return false;
        if (Answers("127.0.0.1:" + Port, 800)) return true;
        ProcessStartInfo p = new ProcessStartInfo(exe, "\"" + main + "\" run --data \"" + File.ReadAllText(mark).Trim() + "\"");
        p.UseShellExecute = false; p.CreateNoWindow = true;
        Process.Start(p);
        return true;
    }

    public static bool IsMain { get { return File.Exists(Path.Combine(Home, "LeadkingProgram", "app", "server", "main.py")); } }

    public static bool Answers(string address, int wait) {
        try {
            HttpWebRequest r = (HttpWebRequest)WebRequest.Create("http://" + address + "/api/boot");
            r.Timeout = wait; r.ReadWriteTimeout = wait; r.Proxy = null;
            using (WebResponse w = r.GetResponse()) using (StreamReader s = new StreamReader(w.GetResponseStream())) return s.ReadToEnd().Contains("\"version\"");
        } catch { return false; }
    }

    public static string Clean(string t) {
        t = (t ?? "").Trim().Replace("http://", "").TrimEnd('/');
        return t.Length == 0 ? null : t.Contains(":") ? t : t + ":" + Port;
    }

    /// The main PC itself, the address that worked last time, then a shout across the network.
    public static string Find(Action<string> say) {
        if (IsMain) {
            StartServer();
            for (int i = 0; i < 40; i++) { if (Answers("127.0.0.1:" + Port, 1000)) return "127.0.0.1:" + Port; if (say != null) say("Starting…"); Thread.Sleep(500); }
            return null;
        }
        string last = null;
        try { last = Clean(File.ReadAllText(Saved)); } catch { }
        if (last != null && Answers(last, 2500)) return last;
        foreach (string a in Shout()) if (Answers(a, 2500)) { Remember(a); return a; }
        return null;
    }

    public static void Remember(string a) {
        try { Directory.CreateDirectory(Path.GetDirectoryName(Saved)); File.WriteAllText(Saved, a); } catch { }
    }

    static List<string> Shout() {
        List<string> found = new List<string>(); List<UdpClient> all = new List<UdpClient>();
        byte[] ask = Encoding.ASCII.GetBytes("LEADKING?");
        foreach (NetworkInterface n in NetworkInterface.GetAllNetworkInterfaces()) {
            if (n.OperationalStatus != OperationalStatus.Up) continue;
            foreach (UnicastIPAddressInformation u in n.GetIPProperties().UnicastAddresses) {
                if (u.Address.AddressFamily != AddressFamily.InterNetwork) continue;
                try {
                    UdpClient c = new UdpClient(new IPEndPoint(u.Address, 0)); c.EnableBroadcast = true; all.Add(c);
                    c.Send(ask, ask.Length, new IPEndPoint(IPAddress.Broadcast, FindPort));
                    if (u.IPv4Mask != null) {
                        byte[] ip = u.Address.GetAddressBytes(), mask = u.IPv4Mask.GetAddressBytes();
                        for (int i = 0; i < 4; i++) ip[i] |= (byte)~mask[i];
                        c.Send(ask, ask.Length, new IPEndPoint(new IPAddress(ip), FindPort));
                    }
                } catch { }
            }
        }
        DateTime end = DateTime.UtcNow.AddSeconds(2);
        while (DateTime.UtcNow < end) {
            foreach (UdpClient c in all) {
                try {
                    while (c.Available > 0) {
                        IPEndPoint from = new IPEndPoint(IPAddress.Any, 0);
                        string[] p = Encoding.UTF8.GetString(c.Receive(ref from)).Split('|'); int port;
                        if (p.Length > 1 && p[0] == "LEADKING" && int.TryParse(p[1], out port)) { string a = from.Address + ":" + port; if (!found.Contains(a)) found.Add(a); }
                    }
                } catch { }
            }
            if (found.Count > 0) break;
            Thread.Sleep(50);
        }
        foreach (UdpClient c in all) c.Close();
        return found;
    }

    static string Browser() {
        foreach (string name in new[] { "msedge.exe", "chrome.exe" })
            foreach (RegistryKey root in new[] { Registry.CurrentUser, Registry.LocalMachine }) {
                try { using (RegistryKey k = root.OpenSubKey(@"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\" + name)) { string p = k == null ? null : k.GetValue(null) as string; if (p != null && File.Exists(p.Trim('"'))) return p.Trim('"'); } } catch { }
            }
        return null;
    }

    public static void Open(string address) {
        string url = "http://" + address + "/", b = Browser();
        if (b == null) Process.Start(url); else Process.Start(b, "--app=" + url);
    }
}

/// Fills in a new Outlook message (2007 or later) that the web page left on the main PC. It never sends: the person does that.
/// Any website can start this program with an address of its own, so only a token is accepted, and only the office's main PC is asked.
static class Letter {
    static string server;

    public static int Open(string link) {
        Match m = Regex.Match(link, "^leadking:/*mail/([A-Za-z0-9_-]{20,80})/?$", RegexOptions.IgnoreCase);
        if (!m.Success) return 2;
        XmlDocument d = new XmlDocument(); d.XmlResolver = null;
        string folder = Path.Combine(Path.GetTempPath(), "LeadkingMail"), mine = Path.Combine(folder, Guid.NewGuid().ToString("N"));
        List<string> files = new List<string>();
        try {
            server = Program.Find(null);
            if (server == null) throw new Exception("The main PC was not found.");
            d.LoadXml(Encoding.UTF8.GetString(Get("/api/mail/" + m.Groups[1].Value)));
            Directory.CreateDirectory(mine);
            XmlNodeList list = d.SelectNodes("/mail/file");
            for (int i = 0; i < list.Count; i++) {
                string name = Regex.Replace(list[i].Attributes["name"].Value, "[\\x00-\\x1f<>:\"/\\\\|?*]", "_"), at = Path.Combine(mine, i.ToString());
                Directory.CreateDirectory(at); at = Path.Combine(at, name.Length > 100 ? name.Substring(name.Length - 100) : name);
                File.WriteAllBytes(at, Get("/api/mail/" + m.Groups[1].Value + "/" + i)); files.Add(at);
            }
        } catch (Exception e) {
            Clear(mine);
            MessageBox.Show("The message could not be fetched from the main PC. Go back to Leadking Suite and choose \"Open in Outlook\" again.\n\n" + e.Message, "Leadking Suite", MessageBoxButtons.OK, MessageBoxIcon.Warning);
            return 1;
        }
        try { Outlook(Part(d, "to"), Part(d, "cc"), Part(d, "subject"), Part(d, "text"), Part(d, "html"), files); Clear(mine); return 0; }
        catch (Exception e) {
            string why = e.InnerException == null ? e.Message : e.InnerException.Message;
            if (files.Count > 0) {
                MessageBox.Show("Outlook could not be started, so your usual email program opens instead. The files are in the folder that opens too. Drag them into the message.\n\n" + why, "Leadking Suite", MessageBoxButtons.OK, MessageBoxIcon.Information);
                for (int i = 0; i < files.Count; i++) { string flat = Path.Combine(mine, Path.GetFileName(files[i])); if (!File.Exists(flat)) File.Move(files[i], flat); }
                Process.Start("explorer.exe", "\"" + mine + "\"");
            }
            string body = Part(d, "text"); if (body.Length > 900) body = body.Substring(0, 900);
            try { Process.Start("mailto:" + Uri.EscapeDataString(Part(d, "to").Replace("; ", ",")) + "?subject=" + Uri.EscapeDataString(Part(d, "subject")) + "&body=" + Uri.EscapeDataString(body.Replace("\n", "\r\n"))); return 0; }
            catch { MessageBox.Show("No email program is set up on this PC. Copy the text in Leadking Suite instead.\n\n" + why, "Leadking Suite"); return 1; }
        }
    }

    static string Part(XmlDocument d, string name) { XmlNode n = d.SelectSingleNode("/mail/" + name); return n == null ? "" : n.InnerText; }
    static void Clear(string folder) { try { Directory.Delete(folder, true); } catch { } }

    static byte[] Get(string path) {
        HttpWebRequest r = (HttpWebRequest)WebRequest.Create("http://" + server + path); r.Timeout = 15000; r.ReadWriteTimeout = 60000; r.Proxy = null;
        using (WebResponse w = r.GetResponse()) using (Stream s = w.GetResponseStream()) using (MemoryStream all = new MemoryStream()) { s.CopyTo(all); return all.ToArray(); }
    }

    // Names are looked up while running, so one build works with every version of Outlook. Only writes: reading a message
    // makes Outlook 2007 show a security warning.
    static object Call(object o, string name, BindingFlags how, params object[] a) {
        for (int i = 0; ; i++) {
            try { return o.GetType().InvokeMember(name, how, null, o, a); }
            catch (Exception e) {  // Outlook is still starting or has a box open
                System.Runtime.InteropServices.COMException c = (e.InnerException ?? e) as System.Runtime.InteropServices.COMException;
                if (i > 20 || c == null || c.ErrorCode != unchecked((int)0x80010001) && c.ErrorCode != unchecked((int)0x8001010A)) throw;
                Thread.Sleep(500);
            }
        }
    }

    public static void Outlook(string to, string cc, string subject, string text, string html, List<string> files) {
        Type t = Type.GetTypeFromProgID("Outlook.Application");
        if (t == null) throw new Exception("Outlook is not installed on this PC.");
        object app = Activator.CreateInstance(t), mail = Call(app, "CreateItem", BindingFlags.InvokeMethod, 0);
        Call(mail, "To", BindingFlags.SetProperty, to); if (cc != "") Call(mail, "CC", BindingFlags.SetProperty, cc);
        Call(mail, "Subject", BindingFlags.SetProperty, subject);
        if (html != "") Call(mail, "HTMLBody", BindingFlags.SetProperty, html); else Call(mail, "Body", BindingFlags.SetProperty, text.Replace("\r\n", "\n").Replace("\n", "\r\n"));
        object added = Call(mail, "Attachments", BindingFlags.GetProperty);
        foreach (string f in files) Call(added, "Add", BindingFlags.InvokeMethod, f);
        Call(mail, "Display", BindingFlags.InvokeMethod, false);
        try { Call(Call(mail, "GetInspector", BindingFlags.GetProperty), "Activate", BindingFlags.InvokeMethod); } catch { }
    }
}

class Finder : Form {
    readonly Label title = new Label(), text = new Label();
    readonly TextBox box = new TextBox();
    readonly Button again = new Button(), use = new Button();

    public Finder() {
        Text = "Leadking Suite"; Font = new Font("Segoe UI", 10); BackColor = Color.White; ClientSize = new Size(440, 214);
        FormBorderStyle = FormBorderStyle.FixedDialog; MaximizeBox = false; StartPosition = FormStartPosition.CenterScreen; AutoScaleMode = AutoScaleMode.Font;
        try { Icon = Icon.ExtractAssociatedIcon(Application.ExecutablePath); } catch { }
        title.SetBounds(24, 20, 392, 30); title.Font = new Font("Segoe UI", 14, FontStyle.Bold); title.ForeColor = Color.FromArgb(193, 32, 38);
        text.SetBounds(24, 54, 392, 66); box.SetBounds(24, 124, 270, 28); use.SetBounds(304, 122, 112, 30); again.SetBounds(24, 166, 160, 32);
        use.Text = "Connect"; again.Text = "Search again";
        use.Click += delegate { string a = Program.Clean(box.Text); if (a == null) return; Look(a); }; again.Click += delegate { Look(null); };
        Controls.AddRange(new Control[] { title, text, box, use, again }); AcceptButton = use;
        Shown += delegate { Look(null); };
    }

    void Look(string typed) {
        box.Visible = use.Visible = again.Visible = false; title.Text = Program.IsMain ? "Opening…" : "Looking for the main PC…"; text.Text = "";
        ThreadPool.QueueUserWorkItem(delegate {
            string a = typed == null ? Program.Find(null) : Program.Answers(typed, 5000) ? typed : null;
            if (a != null && typed != null) Program.Remember(a);
            try { BeginInvoke((MethodInvoker)delegate {
                if (a != null) { try { Program.Open(a); } catch (Exception e) { MessageBox.Show("Open this address in a browser: http://" + a + "\n\n" + e.Message); } Close(); return; }
                if (Program.IsMain) { title.Text = "The app did not start"; text.Text = "Restart this PC and try again. If that does not help, install Leadking Suite again. Your data is kept. An antivirus program may also be blocking it: look at its reports."; again.Text = "Try again"; again.Visible = true; return; }
                title.Text = "The main PC was not found"; text.Text = "Check that it is switched on and on the same network as this PC. Or type its address, shown on the main PC under Administration, Settings:";
                box.Visible = use.Visible = again.Visible = true; box.Focus();
            }); } catch (InvalidOperationException) { }
        });
    }
}
