param([string] $OutDir = "$PSScriptRoot\..\dist")
$ErrorActionPreference = 'Stop'
New-Item -ItemType Directory -Force $OutDir | Out-Null
$out = (Resolve-Path $OutDir).Path
Push-Location "$PSScriptRoot\.."
try {
$zip = Join-Path $out 'app.zip'
$exe = Join-Path $out 'Reforged-Setup-0.6.0.exe'
# Packages what is staged, so stage the release first.
$tree = git write-tree
if ($LASTEXITCODE) {throw "Stage the release first"}
git archive --format=zip -o $zip $tree -- src/app.py src/beetle.py tools/__init__.py tools/rig_import.py tools/environment/__init__.py tools/environment/__main__.py tools/environment/inventory.py tools/environment/staging.py tools/environment/enhance.py tools/environment/README.md docs/ARTICULATED.md docs/CLOTH.md docs/BATTLE.md docs/DEV6.md src/cards.py src/difficulty.py src/guide.py src/launch.py src/mednafen.py src/profiles.py src/textures.py src/sky.png patches/difficulty.json shaders/reforged-cinematic.slang shaders/reforged-cinematic.slangp third_party/README.md README.md Reforged.cmd docs/PHASE2.md docs/INSTALL.md docs/ENVIRONMENT.md docs/COMPATIBILITY.md docs/DUCKSTATION.md docs/launcher.jpg patches/README.md ROADMAP.md CONTRIBUTING.md CHANGELOG.md
if ($LASTEXITCODE) {throw "Archive failed"}
& "$env:WINDIR\Microsoft.NET\Framework64\v4.0.30319\csc.exe" /nologo /target:exe /platform:x64 /optimize+ /r:System.IO.Compression.dll /r:System.IO.Compression.FileSystem.dll /r:System.Windows.Forms.dll /r:Microsoft.CSharp.dll "/resource:$zip,app.zip" "/out:$exe" installer\Setup.cs
if ($LASTEXITCODE) {throw "Compile failed"}
Remove-Item $zip
Get-FileHash $exe | Format-List
} finally {Pop-Location}
