#ifndef AppRoot
  #error AppRoot is required
#endif
#ifndef OutputDir
  #define OutputDir "..\Installers"
#endif
[Setup]
AppId={{39AD3811-54D1-45CF-A012-460D2E75FA26}
AppName=SongLab
AppVersion=0.2.1-beta.1-windows.2
VersionInfoVersion=0.2.1.2
AppPublisher=SongLab contributors
AppPublisherURL=https://github.com/maximprokopchuk/SongLab
AppSupportURL=https://github.com/maximprokopchuk/SongLab/issues
AppUpdatesURL=https://github.com/maximprokopchuk/SongLab/releases
DefaultDirName={localappdata}\Programs\SongLab
DefaultGroupName=SongLab
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64
ArchitecturesInstallIn64BitMode=x64
MinVersion=10.0.17763
OutputDir={#OutputDir}
OutputBaseFilename=SongLab-0.2.1-beta.1-windows.2-x64-setup
Compression=lzma2/normal
LZMANumBlockThreads=2
SolidCompression=yes
WizardStyle=modern
SetupIconFile={#AppRoot}\SongLab.ico
UninstallDisplayIcon={app}\SongLab.exe
CloseApplications=yes
RestartApplications=no
LicenseFile=..\LICENSE
InfoBeforeFile=INSTALL-WINDOWS-RU.txt
[Languages]
Name: "russian"; MessagesFile: "compiler:Languages\Russian.isl"
Name: "english"; MessagesFile: "compiler:Default.isl"
[Tasks]
Name: "desktopicon"; Description: "Создать ярлык на рабочем столе"; Flags: unchecked
[Files]
Source: "{#AppRoot}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
[Icons]
Name: "{group}\SongLab"; Filename: "{app}\SongLab.exe"
Name: "{autodesktop}\SongLab"; Filename: "{app}\SongLab.exe"; Tasks: desktopicon
