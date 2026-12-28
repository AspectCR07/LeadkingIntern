; One installer for every PC. It asks which kind of PC this is.
; Silent: LeadkingSuiteSetup.exe /VERYSILENT /ROLE=server   (or /ROLE=workstation)
#define Ver "1.2.0"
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
Source: "..\build\LeadkingServer\*"; DestDir: "{app}\server"; Flags: ignoreversion recursesubdirs; Check: IsServer

[InstallDelete]
Type: filesandordirs; Name: "{app}\server"

[Icons]
Name: "{autodesktop}\Leadking Suite"; Filename: "{app}\Leadking Suite.exe"
Name: "{autoprograms}\Leadking Suite"; Filename: "{app}\Leadking Suite.exe"
Name: "{userstartup}\Leadking Suite server"; Filename: "{app}\Leadking Suite.exe"; Parameters: "--serve"; Check: IsUserServer

; Lets the page hand a message to Outlook on this PC
[Registry]
Root: HKA; Subkey: "Software\Classes\leadking"; ValueType: string; ValueData: "URL:Leadking Suite"; Flags: uninsdeletekey
Root: HKA; Subkey: "Software\Classes\leadking"; ValueType: string; ValueName: "URL Protocol"; ValueData: ""
Root: HKA; Subkey: "Software\Classes\leadking\shell\open\command"; ValueType: string; ValueData: """{app}\Leadking Suite.exe"" ""%1"""

[Run]
Filename: "{app}\server\LeadkingServer.exe"; Parameters: "install --data ""{commonappdata}\LeadkingSuite"""; StatusMsg: "Setting this PC up as the main PC..."; Flags: runhidden waituntilterminated; Check: IsAdminServer
Filename: "{app}\Leadking Suite.exe"; Parameters: "--serve"; Flags: runhidden; Check: IsUserServer
Filename: "{app}\Leadking Suite.exe"; Description: "Open Leadking Suite now"; Flags: postinstall nowait skipifsilent runasoriginaluser

[UninstallRun]
Filename: "{app}\server\LeadkingServer.exe"; Parameters: "uninstall --data ""{commonappdata}\LeadkingSuite"""; Flags: runhidden waituntilterminated skipifdoesntexist; RunOnceId: "task"; Check: IsAdminInstallMode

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

procedure StopServer(Folder: String);
var Code: Integer;
begin
  if not FileExists(Folder + '\server\LeadkingServer.exe') then Exit;
  if IsAdminInstallMode then Exec(ExpandConstant('{sys}\schtasks.exe'), '/End /TN "Leadking Suite Server"', '', SW_HIDE, ewWaitUntilTerminated, Code);
  Exec(ExpandConstant('{sys}\taskkill.exe'), '/F /IM LeadkingServer.exe', '', SW_HIDE, ewWaitUntilTerminated, Code);
  Sleep(800);
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
begin
  StopServer(ExpandConstant('{app}'));
  Result := '';
end;

// Before [Run], because the launcher reads this file to start the server.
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
