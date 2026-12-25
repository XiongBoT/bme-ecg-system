// Build with the Windows .NET Framework compiler. No external runtime download.
using System;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Linq;
using System.Net;
using System.Net.NetworkInformation;
using System.Text;
using System.Threading;
using System.Threading.Tasks;
using System.Windows.Forms;

[assembly: System.Reflection.AssemblyFileVersion("1.1.25.0")]
[assembly: System.Reflection.AssemblyInformationalVersion("1.1.25")]
sealed class DesktopLauncher : Form
{
    static readonly string Root = Path.Combine(AppDomain.CurrentDomain.BaseDirectory, "应用文件");
    static readonly Color Teal = Color.FromArgb(7,123,110);
    readonly Label state, hint, ai;
    readonly Button local, pair, stop, verify, clear;
    readonly ComboBox network = new ComboBox();
    readonly TextBox secret = new TextBox();
    Process service;
    Uri home;
    bool closing, stopping, configuring;

    Label Line(string text, int y, bool title = false) {
        var l = new Label { Text=text, AutoEllipsis=true, ForeColor=title ? Teal : ForeColor,
            Bounds=new Rectangle(26,y,474,title ? 34 : 26), TextAlign=ContentAlignment.MiddleLeft };
        if (title) l.Font = new Font(Font.FontFamily,14,FontStyle.Bold);
        Controls.Add(l);
        return l;
    }
    Button ActionButton(string text, int x, int y, int width, EventHandler handler, bool primary=false) {
        var b = new Button { Text=text, Bounds=new Rectangle(x,y,width,38), FlatStyle=FlatStyle.Flat,
            BackColor=primary ? Teal : Color.White, ForeColor=primary ? Color.White : Teal };
        b.FlatAppearance.BorderColor = primary ? Teal : Color.LightGray;
        b.Click += handler;
        Controls.Add(b);
        return b;
    }
    DesktopLauncher() {
        Text="心电健康助手  1.1.25";
        Font=new Font("Microsoft YaHei UI",10);
        AutoScaleDimensions=new SizeF(96,96);
        AutoScaleMode=AutoScaleMode.Dpi;
        ClientSize=new Size(526,416);
        StartPosition=FormStartPosition.CenterScreen;
        FormBorderStyle=FormBorderStyle.FixedSingle;
        MaximizeBox=false;
        BackColor=Color.White;
        ForeColor=Color.FromArgb(30,58,69);
        state=Line("选择使用方式",18,true);
        hint=Line("跨设备用云端。下面两种本机模式保留离线功能。",56);
        local=ActionButton("电脑使用",26,100,142,delegate { Launch(false); },true);
        pair=ActionButton("手机联测",180,100,142,delegate { Launch(true); });
        stop=ActionButton("停止服务",334,100,166,delegate { Stop(false); });
        stop.Enabled=false;
        Line("联测网卡",154);
        network.Bounds=new Rectangle(116,153,384,32);
        network.DropDownStyle=ComboBoxStyle.DropDownList;
        network.DropDown += delegate { RefreshNetworks(); };
        Controls.Add(network);
        network.BringToFront();
        RefreshNetworks();
        Line("本机 AI 解读",210,true);
        ai=Line("正在检查本机设置…",248);
        secret.Bounds=new Rectangle(26,291,474,32);
        secret.UseSystemPasswordChar=true;
        secret.MaxLength=4096;
        secret.AccessibleName="DeepSeek API Key";
        Controls.Add(secret);
        verify=ActionButton("验证并保存",26,338,142,delegate { Configure("verify"); });
        clear=ActionButton("清除密钥",180,338,142,delegate { Configure("clear"); });
        ActionButton("云端登录",335,55,165,delegate {
            try { Process.Start("https://62.234.150.104/"); }
            catch { hint.Text="请打开 https://62.234.150.104/"; }
        },true).BringToFront();
        hint.Width=305;
        hint.Text="跨设备用云端，本机模式可离线使用。";
        ActionButton("退出",358,338,142,delegate { Close(); });
        Shown += delegate { Configure("status"); };
        FormClosing += delegate(object sender, FormClosingEventArgs e) {
            if(e.CloseReason==CloseReason.WindowsShutDown) return;
            if(configuring) { e.Cancel=true; return; }
            if(service!=null) { e.Cancel=true; Stop(true); }
        };
    }
    void RefreshNetworks() {
        string previous=network.Text;
        network.Items.Clear();
        foreach(var card in NetworkInterface.GetAllNetworkInterfaces().Where(n=>n.OperationalStatus==OperationalStatus.Up))
            foreach(var ip in card.GetIPProperties().UnicastAddresses) {
                var b=ip.Address.GetAddressBytes();
                if(b.Length==4 && (b[0]==10 || (b[0]==172 && b[1]>=16 && b[1]<=31) || (b[0]==192 && b[1]==168)))
                    network.Items.Add(ip.Address+"   "+card.Name);
            }
        if(network.Items.Contains(previous)) network.SelectedItem=previous;
        else if(network.Items.Count==1) network.SelectedIndex=0;
    }
    static Process Start(string args) {
        var info=new ProcessStartInfo(Path.Combine(Root,"runtime","python.exe"),"-B -X utf8 -m course"+args) {
            WorkingDirectory=Root, CreateNoWindow=true, UseShellExecute=false,
            RedirectStandardInput=true, RedirectStandardOutput=true, RedirectStandardError=true,
            StandardOutputEncoding=Encoding.UTF8, StandardErrorEncoding=Encoding.UTF8
        };
        var p=Process.Start(info);
        p.BeginErrorReadLine();
        return p;
    }
    static string Setting(string mode, string input) {
        using(var p=Start(".ai_setup --"+mode+"-gui")) {
            if(input!=null) p.StandardInput.WriteLine(input);
            p.StandardInput.Close();
            var result=p.StandardOutput.ReadToEnd().Trim();
            p.WaitForExit();
            return p.ExitCode==0 ? result : "error";
        }
    }
    async void Configure(string mode) {
        if(configuring) return;
        if(mode=="verify" && (secret.Text.Trim().Length==0 || MessageBox.Show(this,
            "将查询 DeepSeek 可用模型，不发送心电数据或生成解读。验证成功后将密钥加密保存在本机。继续吗？",
            "验证密钥",MessageBoxButtons.OKCancel)!=DialogResult.OK)) return;
        if(mode=="clear" && MessageBox.Show(this,"清除本机密钥并回到本地解读？","清除密钥",
            MessageBoxButtons.OKCancel)!=DialogResult.OK) return;
        configuring=true;
        verify.Enabled=clear.Enabled=secret.Enabled=false;
        var input=mode=="verify" ? secret.Text.Trim() : mode=="clear" ? "CONFIRM" : null;
        secret.Clear();
        ai.Text="正在检查，请稍候…";
        string result;
        try { result=await Task.Run(()=>Setting(mode,input)); }
        catch { result="error"; }
        input=null;
        ai.Text=result=="saved" ? "已配置 DeepSeek。输入新密钥可替换。" :
            result=="environment" ? "使用系统环境配置，请在系统中管理。" :
            result=="invalid" ? "验证失败，原设置未变。请检查密钥、网络或余额。" :
            result=="local" || result=="cleared" ? "本地解读可用。可选填 DeepSeek API Key。" :
            "未完成，请检查应用文件和本机权限。";
        secret.Enabled=verify.Enabled=clear.Enabled=result!="environment";
        configuring=false;
    }
    static Uri Ready(string line) {
        Uri url;
        if(line!=null && line.StartsWith("READY ") && Uri.TryCreate(line.Substring(6),UriKind.Absolute,out url)
            && url.Scheme=="http" && url.Host=="127.0.0.1" && (url.PathAndQuery=="/" || url.PathAndQuery=="/pair")) return url;
        return null;
    }
    void Browse(bool shared) {
        var target=new Uri(home,shared ? "/pair" : "/");
        try { Process.Start(target.AbsoluteUri); }
        catch { hint.Text="请在电脑浏览器打开 "+target; }
    }
    void Launch(bool shared) {
        if(home!=null) { Browse(shared); return; }
        if(shared && network.SelectedIndex<0) {
            hint.Text="连接同一 Wi-Fi 或热点后，从下拉框选择电脑地址。"; return;
        }
        state.Text="正在启动…";
        network.Enabled=local.Enabled=pair.Enabled=false;
        try {
            service=Start(" --managed --heartlife"+(shared ? " --share --address "+network.Text.Split(' ')[0] : ""));
            var current=service;
            current.OutputDataReceived += delegate(object s,DataReceivedEventArgs e) {
                var ready=Ready(e.Data);
                if(ready==null) return;
                BeginInvoke(new Action(delegate {
                    if(current!=service || stopping) return;
                    home=ready;
                    state.Text=shared ? "手机联测已启动" : "电脑工作台已启动";
                    hint.Text=shared ? "扫码后可打开工作台。请保留此窗口。" : "如需连接手机，停止服务后选择手机联测。";
                    local.Text="打开工作台"; pair.Text="显示配对码";
                    local.Enabled=true; pair.Enabled=shared;
                    Browse(shared);
                }));
            };
            current.Exited += delegate { BeginInvoke(new Action(Ended)); };
            current.BeginOutputReadLine();
            current.EnableRaisingEvents=true;
            stop.Enabled=true;
        } catch { Ended(); }
    }
    void Stop(bool quit) {
        if(stopping) { closing=quit; return; }
        if(MessageBox.Show(this,"停止服务将断开手机连接。请先结束测量并保存日记。继续吗？","停止服务",
            MessageBoxButtons.OKCancel,MessageBoxIcon.Question,MessageBoxDefaultButton.Button2)!=DialogResult.OK) return;
        closing=quit; stopping=true;
        local.Enabled=pair.Enabled=stop.Enabled=false;
        state.Text="正在停止…";
        try { service.StandardInput.Close(); } catch(IOException) {}
    }
    void Ended() {
        if(service!=null) service.Dispose();
        service=null; home=null;
        local.Enabled=pair.Enabled=network.Enabled=true; stop.Enabled=false;
        local.Text="电脑使用"; pair.Text="手机联测";
        state.Text=stopping ? "服务已停止" : "启动失败或服务已退出";
        hint.Text=stopping ? "可以重新选择使用方式。" : "请完整解压并确认所选网卡可用，再重试。";
        stopping=false;
        if(closing) Close();
    }
    static int Check() {
        using(var form=new DesktopLauncher()) {
            if(!form.secret.UseSystemPasswordChar || Setting("status",null)=="error") return 2;
            using(var p=Start(" --managed --heartlife")) {
                try {
                    string s;
                    while((s=p.StandardOutput.ReadLine())!=null) {
                        var url=Ready(s);
                        if(url==null) continue;
                        var req=WebRequest.CreateHttp(url); req.Proxy=null; req.AllowAutoRedirect=false;
                        using(var response=req.GetResponse()) {}
                        p.StandardInput.Close();
                        return p.WaitForExit(30000) ? p.ExitCode : 3;
                    }
                    return 4;
                } finally { p.StandardInput.Close(); }
            }
        }
    }
    [STAThread]
    static int Main(string[] args) {
        Application.EnableVisualStyles();
        if(args.Length==1 && args[0]=="--check") {
            try { return Check(); } catch { return 5; }
        }
        bool first;
        using(var mutex=new Mutex(true,@"Local\ECGPersonalDesktop",out first)) {
            if(!first) { MessageBox.Show("心电健康助手已经打开，请从任务栏返回。"); return 0; }
            Application.Run(new DesktopLauncher());
        }
        return 0;
    }
}
