; Dictum for Windows installer (Inno Setup 6).
; Per-user install: no administrator rights, nothing outside the user's profile.
; Built by build.ps1, which passes the version and the source folder.

#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif
#ifndef SourceDir
  #define SourceDir "..\..\dist\win\Dictum"
#endif

[Setup]
AppId={{6F6E2C8A-1D2B-4C1E-9B5A-3A7C2D4E5F60}
AppName=Dictum
AppVersion={#AppVersion}
AppVerName=Dictum {#AppVersion}
AppPublisher=Dictum
AppPublisherURL=https://saydictum.vercel.app
AppSupportURL=https://saydictum.vercel.app/guide?os=win
VersionInfoVersion={#AppVersion}
DefaultDirName={localappdata}\Programs\Dictum
DisableDirPage=yes
DisableProgramGroupPage=yes
DisableReadyPage=yes
PrivilegesRequired=lowest
OutputDir=..\..\dist\win
OutputBaseFilename=Dictum-Setup
SetupIconFile=..\..\dist\win\Dictum.ico
UninstallDisplayIcon={app}\Dictum.exe
UninstallDisplayName=Dictum
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0.17763

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; Flags: unchecked

[Files]
Source: "{#SourceDir}\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs ignoreversion

[InstallDelete]
; old app code from a previous version, so no stale module is left behind
Type: filesandordirs; Name: "{app}\app"

[Icons]
Name: "{userprograms}\Dictum"; Filename: "{app}\Dictum.exe"
Name: "{userdesktop}\Dictum"; Filename: "{app}\Dictum.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\Dictum.exe"; Description: "Open Dictum now"; Flags: nowait postinstall skipifsilent

[UninstallRun]
Filename: "{sys}\taskkill.exe"; Parameters: "/IM Dictum.exe /F"; Flags: runhidden; RunOnceId: "StopDictum"

[UninstallDelete]
Type: filesandordirs; Name: "{app}"

[Code]
const
  WebView2Key = 'Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}';

function HasVersion(Root: Integer; Key: String): Boolean;
var
  V: String;
begin
  Result := RegQueryStringValue(Root, Key, 'pv', V) and (V <> '') and (V <> '0.0.0.0');
end;

function WebView2Installed: Boolean;
begin
  Result := HasVersion(HKLM, 'SOFTWARE\WOW6432Node\' + WebView2Key) or
            HasVersion(HKLM, 'SOFTWARE\' + WebView2Key) or
            HasVersion(HKCU, 'Software\' + WebView2Key);
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
var
  Code: Integer;
  Path: String;
begin
  Result := '';
  { Close a running Dictum so its files can be replaced on an upgrade. }
  Exec(ExpandConstant('{sys}\taskkill.exe'), '/IM Dictum.exe /F', '', SW_HIDE, ewWaitUntilTerminated, Code);
  { The setup window needs Microsoft's WebView2 runtime (built into Windows 11 and most Windows 10). }
  if not WebView2Installed then
  begin
    try
      DownloadTemporaryFile('https://go.microsoft.com/fwlink/p/?LinkId=2124703', 'MicrosoftEdgeWebview2Setup.exe', '', nil);
      Path := ExpandConstant('{tmp}\MicrosoftEdgeWebview2Setup.exe');
      Exec(Path, '/silent /install', '', SW_HIDE, ewWaitUntilTerminated, Code);
    except
      Log('WebView2 download failed: ' + GetExceptionMessage);
    end;
    if not WebView2Installed then
      Result := 'Dictum needs Microsoft WebView2, which could not be installed. Connect to the internet and run Setup again.';
  end;
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
begin
  if CurUninstallStep = usPostUninstall then
    RegDeleteValue(HKCU, 'Software\Microsoft\Windows\CurrentVersion\Run', 'Dictum');
end;
