#include "..\dist\manager-version.iss"

[Setup]
AppName=Revival OS Manager
AppVersion={#ManagerVersion}
VersionInfoVersion={#ManagerVersion}.0
DefaultDirName={localappdata}\Programs\RevivalManager
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
OutputDir=..\dist
OutputBaseFilename=RevivalManager-Setup
UninstallDisplayName=Revival OS Manager
Compression=lzma2/fast
SolidCompression=yes

[Files]
Source: "..\dist\revival-manager\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs ignoreversion

[Icons]
Name: "{userprograms}\Revival OS Manager"; Filename: "{app}\revival-manager.exe"; WorkingDir: "{app}"
Name: "{userprograms}\Revival OS Manager notices"; Filename: "{app}\notices\Qt.txt"

[Run]
Filename: "{app}\revival-manager.exe"; Description: "Start Revival OS Manager"; Flags: nowait postinstall skipifsilent
