# Builds dist\LeadkingSuiteSetup.exe.
# Needs Python 3.13 (64-bit) and Inno Setup 6.3 or later (https://jrsoftware.org/isdl.php).
#   powershell -ExecutionPolicy Bypass -File build.ps1 [-Python path] [-Iscc path]
param([string]$Python = "", [string]$Iscc = "")
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
New-Item -ItemType Directory -Force build, dist | Out-Null
if (-not $Python) {
    if (-not (Test-Path build\venv)) { python -m venv build\venv; if ($LASTEXITCODE) { throw "Python was not found" } }
    $Python = "build\venv\Scripts\python.exe"
    & $Python -m pip install -q -r requirements.txt pyinstaller
    if ($LASTEXITCODE) { throw "The Python packages could not be installed" }
}
if (-not $Iscc) {
    $Iscc = @("${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe", "$env:ProgramFiles\Inno Setup 7\ISCC.exe", "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe") | Where-Object { Test-Path $_ } | Select-Object -First 1
    if (-not $Iscc) { throw "Inno Setup was not found. Install it or pass -Iscc" }
}
& $Python installer\icon.py build\icon.ico
if ($LASTEXITCODE) { throw "icon" }
& "$env:WINDIR\Microsoft.NET\Framework\v4.0.30319\csc.exe" /nologo /codepage:65001 /target:winexe /optimize /win32icon:build\icon.ico /r:System.Windows.Forms.dll /r:System.Drawing.dll /r:System.Xml.dll "/out:build\Leadking Suite.exe" launcher\Launcher.cs
if ($LASTEXITCODE) { throw "launcher" }
& $Python -m PyInstaller --noconfirm --clean --log-level WARN --onedir --noconsole --name LeadkingServer --icon "$PSScriptRoot\build\icon.ico" `
    --distpath build --workpath build\work --specpath build --paths server `
    --add-data "$PSScriptRoot\server\templates;templates" --add-data "$PSScriptRoot\server\data\hs_india.tsv;data" --add-data "$PSScriptRoot\web;web" --exclude-module tkinter --exclude-module numpy --exclude-module pandas server\main.py
if ($LASTEXITCODE) { throw "server" }
& $Iscc /Q installer\leadking.iss
if ($LASTEXITCODE) { throw "installer" }
Get-Item dist\LeadkingSuiteSetup.exe | Select-Object Name, @{n = "MB"; e = { [math]::Round($_.Length / 1MB, 1) } }
