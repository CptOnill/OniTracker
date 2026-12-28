; Installeur Windows, pour le compte de l'utilisateur : aucun droit d'administrateur demandé.
; Les données restent dans %LOCALAPPDATA%\OniTracker, même après une désinstallation.
[Setup]
AppId=OniTracker
AppName=OniTracker
AppVersion={#Version}
AppPublisher=CptOnill
AppPublisherURL=https://github.com/CptOnill/OniTracker
DefaultDirName={localappdata}\Programs\OniTracker
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
AppMutex=OniTracker
InfoBeforeFile=confidentialite.txt
SetupIconFile=..\assets\OniTracker.ico
UninstallDisplayIcon={app}\OniTracker.exe
OutputDir=..\dist
OutputBaseFilename=OniTracker-Installation
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern

[Languages]
Name: "fr"; MessagesFile: "compiler:Languages\French.isl"

[InstallDelete]
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "..\dist\OniTracker\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion

[Icons]
Name: "{autoprograms}\OniTracker"; Filename: "{app}\OniTracker.exe"

[Run]
Filename: "{app}\OniTracker.exe"; Description: "Lancer OniTracker"; Flags: postinstall nowait skipifsilent
; Mise à jour demandée dans OniTracker (updates.py) : le rouvrir.
Filename: "{app}\OniTracker.exe"; Flags: nowait; Check: Reopen

[Code]
function Reopen: Boolean;
begin
  Result := ExpandConstant('{param:rouvrir|non}') = 'oui';
end;
