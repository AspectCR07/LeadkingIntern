# Builds dist\LeadkingSuiteSetup.exe.
# Needs Python 3.13 (64-bit) with pip, internet the first time, and Inno Setup 6.3 or later (https://jrsoftware.org/isdl.php).
#   powershell -ExecutionPolicy Bypass -File build.ps1 [-Python path] [-Iscc path]
# The server is not turned into an .exe: it runs on the official Python, whose files are signed by their makers. Programs made
# by .exe packers are often reported by antivirus programs.
param([string]$Python = "", [string]$Iscc = "")
$ErrorActionPreference = "Stop"
$PyVersion = "3.13.17"; $PyHash = "9e35319bffedab8b36ad44d8f377cb4f1733bcec257a0b6d04d94f01486ddb38"
Set-Location $PSScriptRoot
New-Item -ItemType Directory -Force build, dist | Out-Null
if (-not $Python) {
    if (-not (Test-Path build\venv)) { py -3.13 -m venv build\venv; if ($LASTEXITCODE) { throw "Python 3.13 was not found" } }
    $Python = "build\venv\Scripts\python.exe"
}
if (-not $Iscc) {
    $Iscc = @("${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe", "$env:ProgramFiles\Inno Setup 7\ISCC.exe", "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe") | Where-Object { Test-Path $_ } | Select-Object -First 1
    if (-not $Iscc) { throw "Inno Setup was not found. Install it or pass -Iscc" }
}

# The official Python, checked before use
$zip = "build\python-$PyVersion-embed-amd64.zip"
if (-not (Test-Path $zip)) {
    [Net.ServicePointManager]::SecurityProtocol = "Tls12"; $ProgressPreference = "SilentlyContinue"
    Invoke-WebRequest "https://www.python.org/ftp/python/$PyVersion/python-$PyVersion-embed-amd64.zip" -OutFile $zip -UseBasicParsing
}
if ((Get-FileHash $zip -Algorithm SHA256).Hash -ne $PyHash) { throw "$zip is not the expected file. Delete it and try again." }

$out = "build\LeadkingProgram"
if (Test-Path $out) { Remove-Item $out -Recurse -Force }
Expand-Archive $zip "$out\python"
foreach ($f in "python.exe", "pythonw.exe", "python313.dll") {
    $sign = Get-AuthenticodeSignature "$out\python\$f"
    if ($sign.Status -ne "Valid" -or $sign.SignerCertificate.Subject -notlike "*Python Software Foundation*") { throw "$f is not signed by the Python Software Foundation" }
}
# Only these folders are searched for code, whatever else is on the PC
Set-Content "$out\python\python313._pth" "python313.zip`r`n.`r`n..\lib`r`n..\app\server" -Encoding ascii
& $Python -m pip install -q --disable-pip-version-check --no-warn-script-location --only-binary=:all: --no-compile --platform win_amd64 --python-version 3.13 --target "$out\lib" -r requirements.txt
if ($LASTEXITCODE) { throw "The Python packages could not be fetched" }
if (Test-Path "$out\lib\bin") { Remove-Item "$out\lib\bin" -Recurse -Force }
New-Item -ItemType Directory -Force "$out\app\server" | Out-Null
Copy-Item web "$out\app\web" -Recurse
Copy-Item server\main.py "$out\app\server"
foreach ($d in "lk", "templates") { Copy-Item "server\$d" "$out\app\server\$d" -Recurse }
New-Item -ItemType Directory -Force "$out\app\server\data" | Out-Null
Copy-Item server\data\hs_india.tsv "$out\app\server\data"
Get-ChildItem $out -Recurse -Directory -Filter __pycache__ | Remove-Item -Recurse -Force
# Compiled now, because the server may not write into the program folder. Paths in it are the installed ones, not this PC's.
& "$out\python\python.exe" -m compileall -q --invalidation-mode unchecked-hash -s $out "$out\lib" "$out\app\server"
if ($LASTEXITCODE) { throw "compile" }

& $Python installer\icon.py build\icon.ico
if ($LASTEXITCODE) { throw "icon (needs: pip install pillow)" }
& "$env:WINDIR\Microsoft.NET\Framework\v4.0.30319\csc.exe" /nologo /codepage:65001 /target:winexe /optimize /win32icon:build\icon.ico /r:System.Windows.Forms.dll /r:System.Drawing.dll /r:System.Xml.dll "/out:build\Leadking Suite.exe" launcher\Launcher.cs
if ($LASTEXITCODE) { throw "launcher" }
& $Iscc /Q installer\leadking.iss
if ($LASTEXITCODE) { throw "installer" }
Get-Item dist\LeadkingSuiteSetup.exe | Select-Object Name, @{n = "MB"; e = { [math]::Round($_.Length / 1MB, 1) } }
