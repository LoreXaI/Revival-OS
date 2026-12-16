[Setup]
AppName=Revival OS Manager
AppVersion=0.1.0
DefaultDirName={localappdata}\Programs\RevivalManager
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
OutputDir=..\dist
OutputBaseFilename=RevivalManager-Setup
UninstallDisplayName=Revival OS Manager
[Files]
Source: "..\dist\revival-manager\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs ignoreversion
[Icons]
Name: "{userprograms}\Revival OS Manager"; Filename: "{app}\revival-manager.exe"
