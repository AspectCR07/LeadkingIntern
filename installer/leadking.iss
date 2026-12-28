; One installer for every PC. It asks which kind of PC this is.
; Silent: LeadkingSuiteSetup.exe /VERYSILENT /ROLE=server   (or /ROLE=workstation)
#define Ver "1.2.2"
[Setup]
AppId={{7C1E2B52-5B1B-4E0C-9A41-1D3C6C0F8420}
AppName=Leadking Suite
AppVersion={#Ver}
AppPublisher=Mitthilesh
AppCopyright=Copyright (c) 2026 Mitthilesh
DefaultDirName={autopf}\Leadking Suite
DisableProgramGroupPage=yes
DisableDirPage=auto
PrivilegesRequired=admin
PrivilegesRequiredOverridesAllowed=dialog commandline
OutputDir=..\dist
OutputBaseFilename=LeadkingSuiteSetup
SetupIconFile=..\build\icon.ico
UninstallDisplayIcon={app}\Leadking Suite.exe
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
CloseApplications=no
VersionInfoVersion={#Ver}

[Files]
Source: "..\build\Leadking Suite.exe"; DestDir: "{app}"; Flags: ignoreversion; AfterInstall: NoteDataFolder
Source: "..\build\LeadkingProgram\*"; DestDir: "{app}\LeadkingProgram"; Flags: ignoreversion recursesubdirs; Check: IsServer

[InstallDelete]
Type: filesandordirs; Name: "{app}\LeadkingProgram"
; What versions before 1.2.1 put there, and nothing else: a folder called "server" could belong to someone
Type: filesandordirs; Name: "{app}\server\_internal"; Check: HadOldServer
Type: files; Name: "{app}\server\LeadkingServer.exe"
Type: dirifempty; Name: "{app}\server"
; Setup no longer adds itself to Startup or starts anything hidden: Kaspersky stopped 1.2.0 for its behaviour
Type: files; Name: "{userstartup}\Leadking Suite server.lnk"

[Icons]
Name: "{autodesktop}\Leadking Suite"; Filename: "{app}\Leadking Suite.exe"
Name: "{autoprograms}\Leadking Suite"; Filename: "{app}\Leadking Suite.exe"

; Lets the page hand a message to Outlook on this PC
[Registry]
Root: HKA; Subkey: "Software\Classes\leadking"; ValueType: string; ValueData: "URL:Leadking Suite"; Flags: uninsdeletekey
Root: HKA; Subkey: "Software\Classes\leadking"; ValueType: string; ValueName: "URL Protocol"; ValueData: ""
Root: HKA; Subkey: "Software\Classes\leadking\shell\open\command"; ValueType: string; ValueData: """{app}\Leadking Suite.exe"" ""%1"""

[Run]
Filename: "{app}\LeadkingProgram\python\pythonw.exe"; Parameters: """{app}\LeadkingProgram\app\server\main.py"" install --data ""{commonappdata}\LeadkingSuite"""; StatusMsg: "Setting this PC up as the main PC..."; Flags: runhidden waituntilterminated; Check: IsAdminServer
Filename: "{app}\Leadking Suite.exe"; Description: "Open Leadking Suite now"; Flags: postinstall nowait skipifsilent runasoriginaluser

[UninstallRun]
Filename: "{app}\LeadkingProgram\python\pythonw.exe"; Parameters: """{app}\LeadkingProgram\app\server\main.py"" uninstall --data ""{commonappdata}\LeadkingSuite"""; Flags: runhidden waituntilterminated skipifdoesntexist; RunOnceId: "task"; Check: IsAdminInstallMode

[UninstallDelete]
Type: files; Name: "{app}\server-data.txt"

[Messages]
FinishedLabel=Leadking Suite is installed. Open it from the icon on the desktop.

[Code]
var Role: TInputOptionWizardPage;

// Windows 7 does not come with .NET 4, which the desktop icon needs. Windows 10 and 11 always have it.
function InitializeSetup: Boolean;
begin
  Result := RegKeyExists(HKLM, 'SOFTWARE\Microsoft\NET Framework Setup\NDP\v4\Full') or RegKeyExists(HKLM, 'SOFTWARE\Microsoft\NET Framework Setup\NDP\v4\Client');
  if not Result then
    SuppressibleMsgBox('This PC needs Microsoft .NET Framework 4.8 first. Download it free from microsoft.com (search for ".NET Framework 4.8 offline installer"), install it, and run this setup again.', mbError, MB_OK, IDOK);
end;

procedure InitializeWizard;
begin
  Role := CreateInputOptionPage(wpWelcome, 'Which PC is this?', 'Install the main PC first, then the others.',
    'The main PC keeps all the shipments and documents and shares them with the other PCs. It must be switched on while the others work, so choose the newest or most reliable one.', True, False);
  Role.Add('The main PC (only one in the office)');
  Role.Add('Another office PC');
  Role.SelectedValueIndex := StrToIntDef(GetPreviousData('Role', '1'), 1);
  if ExpandConstant('{param:ROLE|}') = 'server' then Role.SelectedValueIndex := 0;
  if ExpandConstant('{param:ROLE|}') = 'workstation' then Role.SelectedValueIndex := 1;
end;

procedure RegisterPreviousData(PreviousDataKey: Integer);
begin
  SetPreviousData(PreviousDataKey, 'Role', IntToStr(Role.SelectedValueIndex));
end;

function IsServer: Boolean;
begin
  Result := Role.SelectedValueIndex = 0;
end;
function IsAdminServer: Boolean;
begin
  Result := IsServer and IsAdminInstallMode;
end;
function IsUserServer: Boolean;
begin
  Result := IsServer and not IsAdminInstallMode;
end;

function NextButtonClick(CurPageID: Integer): Boolean;
var V: TWindowsVersion;
begin
  Result := True;
  if (CurPageID = Role.ID) and IsServer then begin
    GetWindowsVersionEx(V);
    if (V.Major < 10) or not IsWin64 then begin
      MsgBox('The main PC needs 64-bit Windows 10 or 11. This PC can still be used as "Another office PC".', mbError, MB_OK);
      Result := False;
    end;
  end;
end;

var OldServer: Boolean;
function HadOldServer: Boolean;
begin
  Result := OldServer;
end;

procedure StopServer(Folder: String);
var Code: Integer; Old: Boolean; Main, Data: String;
begin
  Old := FileExists(Folder + '\server\LeadkingServer.exe');
  Main := Folder + '\LeadkingProgram\app\server\main.py';
  if not Old and not FileExists(Main) then Exit;
  if IsAdminInstallMode then begin
    Exec(ExpandConstant('{sys}\schtasks.exe'), '/End /TN "Leadking Suite Server"', '', SW_HIDE, ewWaitUntilTerminated, Code);
    Data := ExpandConstant('{commonappdata}\LeadkingSuite');
  end else
    Data := ExpandConstant('{localappdata}\LeadkingSuite\data');
  if FileExists(Main) then
    Exec(Folder + '\LeadkingProgram\python\pythonw.exe', '"' + Main + '" stop --data "' + Data + '"', '', SW_HIDE, ewWaitUntilTerminated, Code);
  if Old then Exec(ExpandConstant('{sys}\taskkill.exe'), '/F /IM LeadkingServer.exe', '', SW_HIDE, ewWaitUntilTerminated, Code);
  Sleep(800);
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
begin
  OldServer := FileExists(ExpandConstant('{app}\server\LeadkingServer.exe'));
  StopServer(ExpandConstant('{app}'));
  Result := '';
end;

// The launcher reads this file to start the server when someone opens the app.
procedure NoteDataFolder;
begin
  if IsUserServer then
    SaveStringToFile(ExpandConstant('{app}\server-data.txt'), ExpandConstant('{localappdata}\LeadkingSuite\data'), False);
end;

procedure CurUninstallStepChanged(Step: TUninstallStep);
begin
  if Step = usUninstall then StopServer(ExpandConstant('{app}'));
  if (Step = usPostUninstall) and not UninstallSilent then
    if DirExists(ExpandConstant('{commonappdata}\LeadkingSuite')) or DirExists(ExpandConstant('{localappdata}\LeadkingSuite\data')) then
      MsgBox('The shipments and documents on this PC were kept. They are used again if you reinstall.', mbInformation, MB_OK);
end;
