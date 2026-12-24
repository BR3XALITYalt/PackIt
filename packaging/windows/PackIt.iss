; Inno Setup script for the PackIt desktop app.
#ifndef MyVersion
  #define MyVersion "1.1.7"
#endif
#ifndef MyDist
  #define MyDist "dist"
#endif
#ifndef MyIcon
  #define MyIcon "build\PackIt.ico"
#endif

[Setup]
AppId={{7E8A6A6E-3D5A-4E6B-9D5B-8C6A8B4F2E11}
AppName=PackIt
AppVersion={#MyVersion}
AppVerName=PackIt {#MyVersion}
AppPublisher=PackIt
DefaultDirName={localappdata}\Programs\PackIt
DefaultGroupName=PackIt
DisableProgramGroupPage=yes
PrivilegesRequired=admin
OutputDir={#MyDist}
OutputBaseFilename=PackIt-Setup
SetupIconFile={#MyIcon}
UninstallDisplayIcon={app}\PackIt.exe
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64
ArchitecturesInstallIn64BitMode=x64
CloseApplications=yes
RestartApplications=no

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[Files]
Source: "{#MyDist}\PackIt.exe"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\PackIt"; Filename: "{app}\PackIt.exe"
Name: "{autodesktop}\PackIt"; Filename: "{app}\PackIt.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\PackIt.exe"; Description: "{cm:LaunchProgram,PackIt}"; Flags: nowait postinstall skipifsilent
