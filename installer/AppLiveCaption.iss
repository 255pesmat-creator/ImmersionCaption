; Per-user Windows x64 application. Models, packs and settings live outside the install folder.
#ifndef AppVersion
  #error Pass the app's version: ISCC /DAppVersion=x.y.z installer\AppLiveCaption.iss (build.ps1 -Installer does).
#endif

#define AppName "ImmersionCaption"
#define AppExe "ImmersionCaption.exe"
#define RepoUrl "https://github.com/255pesmat-creator/ImmersionCaption"
; PyInstaller's output. Only the exe and _internal are packed: the rest of that folder can be the
; settings, history and models of a built app that was run there.
#ifndef Dist
#define Dist "..\dist\ImmersionCaption"
#endif

[Setup]
; Never change AppId: Windows finds an existing install (to update or uninstall it) by it.
AppId={{5AFB293C-B1BC-46D3-A058-325BC85B11D3}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} {#AppVersion}
AppPublisher=ImmersionCaption contributors
AppPublisherURL={#RepoUrl}
AppUpdatesURL={#RepoUrl}/releases
DefaultGroupName={#AppName}
DisableWelcomePage=no
DisableDirPage=auto
UninstallDisplayName={#AppName}
VersionInfoVersion={#AppVersion}
VersionInfoDescription={#AppName} Setup
DefaultDirName={autopf}\{#AppName}
DisableProgramGroupPage=yes
; Current user only, no elevation.
PrivilegesRequired=lowest

ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
; Restart Manager detects files in use in this installation only.
CloseApplications=yes
RestartApplications=no
OutputDir=..\dist
OutputBaseFilename={#AppName}-{#AppVersion}-Setup
SetupIconFile=..\app\assets\app.ico
UninstallDisplayIcon={app}\{#AppExe}
WizardStyle=modern
Compression=lzma2/normal
SolidCompression=yes
LZMAUseSeparateProcess=yes

[Tasks]
Name: "browser"; Description: "Register the optional YouTube helper for Brave (load the extension in Settings)"; GroupDescription: "Browser integration"
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[Files]
Source: "..\libsndfile-COPYING.txt"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\SoundFile-LICENSE.txt"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\pack-host.txt"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\LICENSE"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\THIRD_PARTY_NOTICES.md"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\START-HERE.txt"; DestDir: "{app}"; Flags: ignoreversion
Source: "{#Dist}\{#AppExe}"; DestDir: "{app}"; Flags: ignoreversion
Source: "{#Dist}\_internal\*"; DestDir: "{app}\_internal"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "AppLiveCaption.installed"; DestName: "ImmersionCaption.installed"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\{#AppName}"; Filename: "{app}\{#AppExe}"; WorkingDir: "{app}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExe}"; Tasks: desktopicon

[UninstallRun]
Filename: "{app}\{#AppExe}"; Parameters: "--unregister-browser"; Flags: runhidden waituntilterminated skipifdoesntexist; RunOnceId: "RemoveBrowserHost"

[Run]
Filename: "{app}\{#AppExe}"; Parameters: "--register-browser"; Tasks: browser; Flags: runhidden waituntilterminated
Filename: "{app}\{#AppExe}"; Parameters: "--unregister-browser"; Tasks: not browser; Flags: runhidden waituntilterminated
Filename: "{app}\{#AppExe}"; Description: "{cm:LaunchProgram,{#AppName}}"; Flags: nowait postinstall skipifsilent

[Messages]
WelcomeLabel2=Install ImmersionCaption for this Windows account.%n%nOn first launch you can choose a language, pronunciation, speech models, GPU support and optional summaries. These downloads are separate. Live captions work without a virtual audio cable.%n%nUpdates reuse your existing settings, language packs, models and history.
ConfirmUninstall=Remove ImmersionCaption from this computer? Your models, language packs, settings and history will be kept.
