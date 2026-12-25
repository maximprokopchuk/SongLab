using System;
using System.Diagnostics;
using System.IO;
using System.Threading;
using System.Windows.Forms;
[assembly: System.Reflection.AssemblyTitle("SongLab")]
[assembly: System.Reflection.AssemblyVersion("0.2.1.2")]
class Launcher {
    [STAThread] static int Main(string[] args) {
        string root=AppDomain.CurrentDomain.BaseDirectory;
        bool smoke=args.Length>0 && args[0]=="--smoke-test";
        bool created;
        using(var mutex=new Mutex(true,"Local\\SongLabDesktop",out created)) {
            if(!created && !smoke) { MessageBox.Show("SongLab уже открыт.","SongLab"); return 0; }
            try {
                string runtime=Path.Combine(root,"runtime");
                var start=new ProcessStartInfo(Path.Combine(runtime,smoke?"python.exe":"pythonw.exe"),smoke?"-m songlab.windows.smoke":"-m songlab.windows.app");
                start.UseShellExecute=false;start.CreateNoWindow=true;start.WorkingDirectory=Path.Combine(root,"engine");
                start.EnvironmentVariables["PYTHONHOME"]=runtime;
                start.EnvironmentVariables["PYTHONPATH"]=Path.Combine(root,"engine");
                start.EnvironmentVariables["PYTHONUTF8"]="1";
                start.EnvironmentVariables["PYTHONDONTWRITEBYTECODE"]="1";
                start.EnvironmentVariables["PYTHONNOUSERSITE"]="1";
                start.EnvironmentVariables["SONGLAB_MODELS"]=Path.Combine(root,"models");
                start.EnvironmentVariables["PATH"]=runtime+";"+Path.Combine(runtime,"DLLs")+";"+start.EnvironmentVariables["PATH"];
                using(var process=Process.Start(start)) { process.WaitForExit();return process.ExitCode; }
            } catch(Exception error) { MessageBox.Show("Не удалось запустить SongLab.\n"+error.Message,"SongLab",MessageBoxButtons.OK,MessageBoxIcon.Error);return 1; }
        }
    }
}
