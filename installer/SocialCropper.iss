#define AppName "Social Cropper"
#define AppExe "SocialCropper.exe"
#define AppVersion GetEnv("APP_VERSION")

[Setup]
AppId={{F2793138-66F5-4A60-B4AB-3A7643E84EA1}
AppName={#AppName}
AppVersion={#AppVersion}
VersionInfoVersion={#AppVersion}.0
AppPublisher=Uitgeverij Maring
DefaultDirName={localappdata}\Programs\Social Cropper
DefaultGroupName=Social Cropper
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
OutputDir=..\dist
OutputBaseFilename=SocialCropper-Setup
ArchitecturesInstallIn64BitMode=x64
UninstallDisplayIcon={app}\{#AppExe}
WizardStyle=modern
CloseApplications=yes
RestartApplications=no

[Files]
Source: "..\dist\SocialCropper.exe"; DestDir: "{app}"; DestName: "{#AppExe}"; Flags: ignoreversion

[Icons]
Name: "{autoprograms}\Social Cropper"; Filename: "{app}\{#AppExe}"
Name: "{autodesktop}\Social Cropper"; Filename: "{app}\{#AppExe}"; Tasks: desktopicon

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; GroupDescription: "Additional shortcuts:"; Flags: unchecked

[Run]
Filename: "{app}\{#AppExe}"; Description: "Launch Social Cropper"; Flags: nowait postinstall skipifsilent
