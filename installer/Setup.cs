using System;
using System.IO;
using System.IO.Compression;
using System.Net;
using System.Security.Cryptography;
using System.Reflection;
using System.Diagnostics;
using System.Threading;
using System.Windows.Forms;

class Setup {
    const string Product = "Granstream Reforged";
    const string Version = "0.5.0-rc.1";
    static string temp;
    static string buildbot = "https://buildbot.libretro.com";
    static string sevenZip = "https://github.com/ip7z/7zip/releases/download/24.09/7zr.exe";

    static string Hash(string path) {
        using (var sha = SHA256.Create())
        using (var input = File.OpenRead(path))
            return BitConverter.ToString(sha.ComputeHash(input)).Replace("-", "").ToLowerInvariant();
    }

    // expected is the pinned SHA-256. Pass null only when the caller verifies the file another way.
    static string Fetch(string name, string url, string expected) {
        Console.WriteLine("Downloading and verifying " + name + "...");
        string path = Path.Combine(temp, name);
        for (int attempt = 1; ; attempt++) {
            try {
                using (var client = new WebClient()) {
                    client.Headers["User-Agent"] = "Granstream-Reforged-Setup/" + Version;
                    client.DownloadFile(url, path);
                }
                if (expected != null && Hash(path) != expected) throw new InvalidDataException(name + " failed SHA-256 verification.");
                return path;
            } catch (Exception e) {
                if (!(e is WebException || e is InvalidDataException)) throw;
                if (attempt == 3) throw new Exception("Could not download " + name + ". " + e.Message, e);
                Console.WriteLine("Retrying " + name + ": " + e.Message);
                Thread.Sleep(1000 * attempt);
            }
        }
    }

    static string Crc32(Stream stream) {
        uint crc = 0xFFFFFFFF;
        byte[] buf = new byte[65536];
        int read;
        while ((read = stream.Read(buf, 0, buf.Length)) > 0) {
            for (int i = 0; i < read; i++) {
                crc ^= buf[i];
                for (int bit = 0; bit < 8; bit++) crc = (crc & 1) != 0 ? (crc >> 1) ^ 0xEDB88320 : crc >> 1;
            }
        }
        return (~crc).ToString("x8");
    }

    // Libretro publishes cores as rolling nightlies, so no SHA-256 can be pinned. The CRC-32 in the
    // buildbot index is for the uncompressed DLL inside the zip and catches damaged downloads.
    static string FetchCore() {
        const string name = "mednafen_psx_hw_libretro.dll.zip";
        string folder = buildbot + "/nightly/windows/x86_64/latest/";
        for (int attempt = 1; ; attempt++) {
            string zip = Fetch(name, folder + name, null);
            string listed = null;
            foreach (string line in File.ReadAllLines(Fetch("cores.txt", folder + ".index-extended", null))) {
                string[] parts = line.Split(' ');
                if (parts.Length == 3 && parts[2] == name) listed = parts[1].ToLowerInvariant();
            }
            string actual = null;
            using (var archive = ZipFile.OpenRead(zip)) {
                var entry = archive.GetEntry("mednafen_psx_hw_libretro.dll");
                if (entry != null)
                    using (var s = entry.Open()) actual = Crc32(s);
            }
            if (listed != null && listed == actual) {
                Console.WriteLine("Beetle PSX HW core SHA-256: " + Hash(zip));
                return zip;
            }
            // The nightly may have been replaced between the two requests.
            if (attempt == 2) throw new InvalidDataException("The Beetle PSX HW core does not match the publisher's index.");
        }
    }

    static void DeleteTree(string path) {
        for (int attempt = 0; attempt < 5; attempt++) {
            try {
                if (!Directory.Exists(path)) return;
                foreach (string file in Directory.GetFiles(path, "*", SearchOption.AllDirectories)) File.SetAttributes(file, FileAttributes.Normal);
                Directory.Delete(path, true);
                return;
            } catch (Exception e) {
                if (!(e is IOException || e is UnauthorizedAccessException)) throw;
                Thread.Sleep(300);  // antivirus scanners briefly hold new files open
            }
        }
        Console.WriteLine("Temporary files were left in " + path);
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
        string raArchive = Fetch("RetroArch.7z", buildbot + "/stable/1.20.0/windows/x86_64/RetroArch.7z",
            "968b5df7130ce9aabb45b41661e811a77eca983d78c1e1e1d4f5c14fcc58c979");
        // The tar.exe in many Windows 10 builds has no LZMA support and cannot open .7z files.
        string extractor = Fetch("7zr.exe", sevenZip, "d2c0045523cf053a6b43f9315e9672fc2535f06aeadd4ffa53c729cd8b2b6dfe");
        string coreZip = FetchCore();
        Console.WriteLine("Extracting RetroArch and Beetle PSX HW core...");
        string unpacked = Path.Combine(temp, "ra");
        Run(extractor, "x -y -bso0 -bsp0 -o\"" + unpacked + "\" \"" + raArchive + "\"");
        string root = Path.Combine(unpacked, "RetroArch-Win64");
        if (!Directory.Exists(root)) root = unpacked;
        if (!File.Exists(Path.Combine(root, "retroarch.exe"))) throw new InvalidDataException("RetroArch.7z has an unexpected layout.");
        string cores = Path.Combine(root, "cores");
        Directory.CreateDirectory(cores);
        string core = Path.Combine(cores, "mednafen_psx_hw_libretro.dll");
        using (var zip = ZipFile.OpenRead(coreZip)) {
            var entry = zip.GetEntry("mednafen_psx_hw_libretro.dll");
            if (entry == null) throw new InvalidDataException("The Beetle PSX HW archive has an unexpected layout.");
            entry.ExtractToFile(core, true);
        }
        // Moved last, so a failure never leaves a half-installed backend behind.
        Directory.Move(root, Path.Combine(stage, "retroarch"));
    }

    [STAThread]
    static int Main(string[] args) {
        bool test = Array.IndexOf(args, "--test") >= 0;
        bool withBeetle = Array.IndexOf(args, "--no-beetle") < 0;
        string parent = test ? Environment.CurrentDirectory : Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "Programs");
        string target = Path.Combine(parent, "GranstreamReforged");
        string shortcut = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.Programs), Product + ".lnk");
        try {
            if (!Environment.Is64BitOperatingSystem) throw new Exception("Windows x64 is required.");
            if (Directory.Exists(target)) throw new Exception("Installation folder already exists. Your files were preserved. See the upgrade guide.\n" + target);
            if (!test && File.Exists(shortcut)) throw new Exception("A Start menu shortcut with this name already exists.");
            if (!test && MessageBox.Show(
                "Install Reforged v" + Version + " here?\n" + target + "\n\nDownloads private open-source copies of Python, Pillow, RetroArch + Beetle PSX HW (HD 3D + Shaders) and Mednafen. Supply your own US game disc and US BIOS.",
                Product, MessageBoxButtons.OKCancel) != DialogResult.OK) return 0;

            Directory.CreateDirectory(parent);
            temp = Path.Combine(parent, "Reforged-" + Guid.NewGuid().ToString("N").Substring(0, 8));
            Directory.CreateDirectory(temp);
            string stage = Path.Combine(temp, "app");
            // .NET Framework 4 may default to TLS 1.0. Every host here accepts 1.2, and 1.3 is missing before Windows 11.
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
                            "Mednafen installed cleanly, but the optional RetroArch / Beetle PSX HW download failed:\n" + ex.Message + "\n\nYou can point to a matching RetroArch 1.20.0 x64 install later in Setup.",
                            Product, MessageBoxButtons.OK, MessageBoxIcon.Warning
                        );
                    }
                }
            }

            Run(Path.Combine(stage, @"python\python.exe"), "-I -B -c \"import sys, tkinter, PIL.Image; sys.path.insert(0,'app/src'); import app; tkinter.Tcl(); PIL.Image.open('app/src/sky.png').verify()\"");
            Directory.Move(stage, target);
            if (!test) {
                // The game is installed by now. A blocked shortcut must not be reported as a failed setup.
                try {
                    dynamic shell = Activator.CreateInstance(Type.GetTypeFromProgID("WScript.Shell"));
                    dynamic link = shell.CreateShortcut(shortcut);
                    link.TargetPath = Path.Combine(target, @"python\pythonw.exe");
                    link.Arguments = "-E -s src\\app.py";
                    link.WorkingDirectory = target;
                    link.Save();
                    Process.Start(shortcut);
                } catch (Exception e) {
                    MessageBox.Show("Installed, but the Start menu shortcut could not be created or opened:\n" + e.Message +
                        "\n\nStart the game with Reforged.cmd in\n" + target, Product, MessageBoxButtons.OK, MessageBoxIcon.Warning);
                }
            }
            Console.WriteLine("Installed in " + target);
            return 0;
        } catch (Exception e) {
            Console.Error.WriteLine(e.Message);
            if (!test) MessageBox.Show(e.Message, Product + " setup", MessageBoxButtons.OK, MessageBoxIcon.Error);
            return 1;
        } finally {
            if (temp != null) DeleteTree(temp);
        }
    }
}
