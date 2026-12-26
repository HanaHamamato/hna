[Setup]
AppId=hna
AppName=hna
AppVersion=0.2.1
AppPublisher=Hana Hamamato
DefaultDirName={autopf}\hna
PrivilegesRequired=lowest
DisableProgramGroupPage=yes
OutputDir=dist
OutputBaseFilename=hna-setup
ChangesAssociations=yes
UninstallDisplayIcon={app}\hna-window.exe
ArchitecturesInstallIn64BitMode=x64compatible
SolidCompression=yes
WizardStyle=modern

[Files]
Source: "dist\hna.exe"; DestDir: "{app}"; Flags: ignoreversion
Source: "dist\hna-window.exe"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{autoprograms}\hna"; Filename: "{app}\hna-window.exe"

[Registry]
Root: HKA; Subkey: "Software\Classes\.hna"; ValueType: string; ValueData: "hna.file"; Flags: uninsdeletekey
Root: HKA; Subkey: "Software\Classes\hna.file"; ValueType: string; ValueData: "HNA file"; Flags: uninsdeletekey
Root: HKA; Subkey: "Software\Classes\hna.file\shell\open\command"; ValueType: string; ValueData: """{app}\hna-window.exe"" open ""%1"""
Root: HKA; Subkey: "Software\Classes\Directory\shell\hna"; ValueType: string; ValueData: "Compress to .hna"; Flags: uninsdeletekey
Root: HKA; Subkey: "Software\Classes\Directory\shell\hna\command"; ValueType: string; ValueData: """{app}\hna-window.exe"" window-pack ""%1"""
Root: HKA; Subkey: "Software\Classes\*\shell\hna"; ValueType: string; ValueData: "Compress to .hna"; Flags: uninsdeletekey
Root: HKA; Subkey: "Software\Classes\*\shell\hna\command"; ValueType: string; ValueData: """{app}\hna-window.exe"" window-pack ""%1"""
