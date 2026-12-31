using System;
using System.IO;
using System.IO.Compression;
using System.Net;
using System.Security.Cryptography;
using System.Reflection;
using System.Diagnostics;
using System.Windows.Forms;

class Setup {
    const string Product = "Granstream Reforged";
    const string Version = "0.3.0";
    static string temp;

    static string Fetch(string name, string url, string expected) {
        Console.WriteLine("Downloading and verifying " + name + "...");
        string path = Path.Combine(temp, name);
        using (var client = new WebClient()) {
            client.Headers["User-Agent"] = "Granstream-Reforged-Setup/" + Version;
            client.DownloadFile(url, path);
        }
        if (!string.IsNullOrEmpty(expected)) {
            using (var sha = SHA256.Create())
            using (var input = File.OpenRead(path)) {
                string actual = BitConverter.ToString(sha.ComputeHash(input)).Replace("-", "").ToLowerInvariant();
                if (actual != expected) throw new InvalidDataException(name + " failed SHA-256 verification.");
            }
        }
        return path;
    }

    static void Run(string program, string args) {
        var info = new ProcessStartInfo(program, args);
        info.UseShellExecute = false;
        info.WorkingDirectory = temp;
        using (var proc = Process.Start(info)) {
            proc.WaitForExit();
            if (proc.ExitCode != 0) throw new Exception(Path.GetFileName(program) + " failed with code " + proc.ExitCode);
        }
    }

    static void InstallBeetle(string stage) {
        string raDir = Path.Combine(stage, "retroarch");
        string coresDir = Path.Combine(raDir, "cores");
        Directory.CreateDirectory(coresDir);
        string raArchive = Fetch(
            "RetroArch.7z",
            "https://buildbot.libretro.com/stable/1.20.0/windows/x86_64/RetroArch.7z",
            null
        );
        string coreZip = Fetch(
            "mednafen_psx_hw_libretro.dll.zip",
            "https://buildbot.libretro.com/nightly/windows/x86_64/latest/mednafen_psx_hw_libretro.dll.zip",
            null
        );
        Console.WriteLine("Extracting RetroArch and Beetle PSX HW core...");
        Run(Path.Combine(Environment.SystemDirectory, "tar.exe"), "-xf RetroArch.7z -C \"" + raDir + "\"");
        string nested = Path.Combine(raDir, "RetroArch-Win64");
        if (Directory.Exists(nested)) {
            foreach (string entry in Directory.GetFileSystemEntries(nested)) {
                string dest = Path.Combine(raDir, Path.GetFileName(entry));
                if (Directory.Exists(entry)) {
                    if (!Directory.Exists(dest)) Directory.Move(entry, dest);
                } else if (!File.Exists(dest)) {
                    File.Move(entry, dest);
                }
            }
        }
        Directory.CreateDirectory(coresDir);
        ZipFile.ExtractToDirectory(coreZip, coresDir);
        File.Delete(raArchive);
        File.Delete(coreZip);
    }

    [STAThread]
    static int Main(string[] args) {
        bool test = Array.IndexOf(args, "--test") >= 0;
        bool withBeetle = Array.IndexOf(args, "--with-beetle") >= 0;
        string parent = test ? Environment.CurrentDirectory : Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "Programs");
        string target = Path.Combine(parent, "GranstreamReforged");
        string shortcut = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.Programs), Product + ".lnk");
        try {
            if (!Environment.Is64BitOperatingSystem) throw new Exception("Windows x64 is required.");
            if (Directory.Exists(target)) throw new Exception("Installation folder already exists. Your files were preserved. See the upgrade guide.\n" + target);
            if (!test && File.Exists(shortcut)) throw new Exception("A Start menu shortcut with this name already exists.");
            if (!test && MessageBox.Show(
                "Install Reforged v" + Version + " here?\n" + target + "\n\nDownloads private copies of Python, Pillow and Mednafen (GPL). Supply your own US game disc and SCPH-5501 BIOS.",
                Product, MessageBoxButtons.OKCancel) != DialogResult.OK) return 0;

            if (!test && !withBeetle) {
                var hdChoice = MessageBox.Show(
                    "Also install the optional open-source HD backend (RetroArch + Beetle PSX HW core) for 2x-8x 3D upscaling, PGXP, MSAA and full GameShark support?",
                    Product + " · Optional HD Backend",
                    MessageBoxButtons.YesNo,
                    MessageBoxIcon.Question
                );
                withBeetle = hdChoice == DialogResult.Yes;
            }

            Directory.CreateDirectory(parent);
            temp = Path.Combine(parent, "Reforged-" + Guid.NewGuid().ToString("N"));
            Directory.CreateDirectory(temp);
            string stage = Path.Combine(temp, "app");
            ServicePointManager.SecurityProtocol = SecurityProtocolType.Tls12;
            using (var stream = Assembly.GetExecutingAssembly().GetManifestResourceStream("app.zip"))
            using (var zip = new ZipArchive(stream, ZipArchiveMode.Read)) zip.ExtractToDirectory(stage);
            string python = Fetch("python.tar.gz", "https://github.com/astral-sh/python-build-standalone/releases/download/20261215/cpython-3.12.16%2B20261215-x86_64-pc-windows-msvc-install_only.tar.gz", "b5bd28026facbca690b9bd546d98e638a1fa9351298de0896f0d31073c4e7a81");
            string pillow = Fetch("pillow.whl", "https://files.pythonhosted.org/packages/ff/cd/73a79ecdc822076002eb24b5e1e4a530b0bb5310fcb6d239abbec877110b/pillow-13.0.0-cp312-cp312-win_amd64.whl", "ff3fe9eb621fbb9db4c4be33ab946f6bac5f98ab50ca8d3260503653656c961b");
            string med = Fetch("mednafen.zip", "https://mednafen.github.io/releases/files/mednafen-1.32.1-win64.zip", "3b680ce6b50a17bcbb2ac611e38962ee469e399b412cc435ffacd6e7f6fb1982");
            Console.WriteLine("Installing private runtime...");
            Run(Path.Combine(Environment.SystemDirectory, "tar.exe"), "-xf python.tar.gz -C app");
            ZipFile.ExtractToDirectory(pillow, Path.Combine(stage, @"python\Lib\site-packages"));
            ZipFile.ExtractToDirectory(med, Path.Combine(stage, "mednafen"));

            if (withBeetle) {
                try {
                    InstallBeetle(stage);
                } catch (Exception ex) {
                    Console.WriteLine("Optional Beetle PSX HW install skipped: " + ex.Message);
                    if (!test) {
                        MessageBox.Show(
                            "Mednafen installed cleanly, but the optional RetroArch / Beetle PSX HW download failed:\n" + ex.Message + "\n\nYou can point to any RetroArch install later in Setup.",
                            Product, MessageBoxButtons.OK, MessageBoxIcon.Warning
                        );
                    }
                }
            }

            Run(Path.Combine(stage, @"python\python.exe"), "-I -c \"import sys, tkinter, PIL.ImageTk, PIL.Image; sys.path.insert(0,'app/src'); import beetle, difficulty; tkinter.Tcl(); PIL.Image.open('app/src/sky.png').verify()\"");
            Directory.Move(stage, target);
            File.Delete(python);
            File.Delete(pillow);
            File.Delete(med);
            Directory.Delete(temp);
            if (!test) {
                dynamic shell = Activator.CreateInstance(Type.GetTypeFromProgID("WScript.Shell"));
                dynamic link = shell.CreateShortcut(shortcut);
                link.TargetPath = Path.Combine(target, @"python\pythonw.exe");
                link.Arguments = "-E -s src\\app.py";
                link.WorkingDirectory = target;
                link.Save();
                Process.Start(shortcut);
            }
            Console.WriteLine("Installed in " + target);
            return 0;
        } catch (Exception e) {
            Console.Error.WriteLine(e.Message);
            if (!test) MessageBox.Show(e.Message, Product + " setup", MessageBoxButtons.OK, MessageBoxIcon.Error);
            return 1;
        }
    }
}
