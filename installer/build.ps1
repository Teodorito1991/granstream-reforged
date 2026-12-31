param([string] $OutDir = "$PSScriptRoot\..\dist")
$ErrorActionPreference = 'Stop'
Set-Location "$PSScriptRoot\.."
New-Item -ItemType Directory -Force $OutDir | Out-Null
$out = (Resolve-Path $OutDir).Path
$zip = Join-Path $out 'app.zip'
$exe = Join-Path $out 'Reforged-Setup-0.3.0.exe'
$tree = git write-tree
if ($LASTEXITCODE) {throw "Stage the release first"}
git archive --format=zip -o $zip $tree -- src/app.py src/beetle.py src/cards.py src/difficulty.py src/guide.py src/launch.py src/mednafen.py src/profiles.py src/textures.py src/sky.png patches/features.json patches/difficulty.json shaders/reforged-cinematic.slang shaders/reforged-cinematic.slangp README.md Reforged.cmd
if ($LASTEXITCODE) {throw "Archive failed"}
& "$env:WINDIR\Microsoft.NET\Framework64\v4.0.30319\csc.exe" /nologo /target:exe /platform:x64 /optimize+ /r:System.IO.Compression.dll /r:System.IO.Compression.FileSystem.dll /r:System.Windows.Forms.dll /r:Microsoft.CSharp.dll "/resource:$zip,app.zip" "/out:$exe" installer\Setup.cs
if ($LASTEXITCODE) {throw "Compile failed"}
Get-FileHash $exe | Format-List
