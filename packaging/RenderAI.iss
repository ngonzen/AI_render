; Inno Setup script: per-user install of the PyInstaller build in dist\RenderAI (no admin rights needed).
#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif

[Setup]
AppId={{6F1C9A52-7D3E-4C1B-9E2A-5B4CDB0A1E77}
AppName=Render AI
AppVersion={#AppVersion}
AppPublisher=Render AI
DefaultDirName={localappdata}\Programs\Render AI
DefaultGroupName=Render AI
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
OutputDir=..\dist
OutputBaseFilename=RenderAI-Setup
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
UninstallDisplayIcon={app}\RenderAI.exe
SetupIconFile=..\render_ai\desktop\assets\logo.ico
ArchitecturesInstallIn64BitMode=x64compatible

[Languages]
Name: "en"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "Tạo lối tắt trên Desktop"; GroupDescription: "Lối tắt:"

[Files]
Source: "..\dist\RenderAI\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\Render AI"; Filename: "{app}\RenderAI.exe"
Name: "{autodesktop}\Render AI"; Filename: "{app}\RenderAI.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\RenderAI.exe"; Description: "Mở Render AI"; Flags: nowait postinstall skipifsilent
