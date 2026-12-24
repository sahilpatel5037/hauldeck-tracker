; HaulDeck Tracker installer — build with Inno Setup 6 on Windows:
;   iscc installer\HaulDeck-Tracker-Setup.iss
; Expects dist\HaulDeck-Tracker.exe (PyInstaller output) to exist first.
#define MyAppName "HaulDeck Tracker"
#define MyAppVersion "1.4.0"
#define MyAppPublisher "HaulDeck"
#define MyAppExeName "HaulDeck-Tracker.exe"
#define MyAppURL "https://hauldeck.pages.dev"

[Setup]
AppId={{8F3A2C41-6D5E-4B7A-9C1F-2E4A6B8D0F12}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
AppPublisherURL={#MyAppURL}
AppSupportURL={#MyAppURL}
DefaultDirName={autopf}\{#MyAppName}
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=yes
PrivilegesRequired=admin
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=..\dist-installer
OutputBaseFilename=HaulDeck-Tracker-Setup
SetupIconFile=..\logo.ico
UninstallDisplayIcon={app}\{#MyAppExeName}
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
; No code-signing certificate yet: Windows SmartScreen will warn on first
; run. Signing is a paid certificate; we do not fake a publisher name.

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "Create a &desktop shortcut"; GroupDescription: "Shortcuts:"
Name: "autostart"; Description: "Start HaulDeck Tracker automatically with Windows"; GroupDescription: "Startup:"; Flags: unchecked

[Files]
Source: "..\dist\{#MyAppExeName}"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\README.md"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; IconFilename: "{app}\{#MyAppExeName}"
Name: "{group}\Uninstall {#MyAppName}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; IconFilename: "{app}\{#MyAppExeName}"; Tasks: desktopicon

[Registry]
; Optional autostart, removed on uninstall. The app's own Auto-start
; checkbox manages the same value.
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: string; ValueName: "HaulDeckTracker"; ValueData: """{app}\{#MyAppExeName}"""; Flags: uninsdeletevalue; Tasks: autostart

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "Launch {#MyAppName}"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
; Keep user data (%APPDATA%\HaulDeck Tracker: config + local jobs) on
; uninstall so reinstalling does not lose the tracker key or history.
Type: files; Name: "{app}\README.md"
