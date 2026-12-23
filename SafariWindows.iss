#define MyAppName "SafariWindows"
#define MyAppVersion "1.0.1"
#define MyAppPublisher "SafariWindows Project"
#define MyAppExeName "SafariWindows.exe"
#define MyAppId "{{7A9D91D2-7B91-4B2D-91F7-4C2C5AE1A183}"

[Setup]
AppId={#MyAppId}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppVerName={#MyAppName} {#MyAppVersion}
AppPublisher={#MyAppPublisher}
DefaultDirName={localappdata}\Programs\SafariWindows
DefaultGroupName=SafariWindows
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
WizardStyle=modern
WizardImageFile=..\assets\installer_banner.png
WizardSmallImageFile=..\assets\installer_mark.png
WizardImageBackColor=#101A2E
WizardSmallImageBackColor=#101A2E
SetupIconFile=..\assets\SafariWindows.ico
UninstallDisplayIcon={app}\{#MyAppExeName}
OutputDir=..\release
OutputBaseFilename=SafariWindowsSetup_1.0.1_x64
Compression=lzma2/ultra64
SolidCompression=yes
; User profile data is stored separately in %LOCALAPPDATA%\SafariWindows and is not removed on uninstall.
Uninstallable=yes
CloseApplications=yes
RestartApplications=no
VersionInfoCompany={#MyAppPublisher}
VersionInfoDescription=SafariWindows Browser Setup
VersionInfoProductName={#MyAppName}
VersionInfoProductVersion={#MyAppVersion}

[Languages]
Name: "russian"; MessagesFile: "compiler:Languages\Russian.isl"

[Tasks]
Name: "desktopicon"; Description: "Создать ярлык на рабочем столе"; GroupDescription: "Дополнительные ярлыки:"; Flags: unchecked

[Files]
Source: "..\dist\SafariWindows\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\SafariWindows"; Filename: "{app}\{#MyAppExeName}"; WorkingDir: "{app}"
Name: "{autodesktop}\SafariWindows"; Filename: "{app}\{#MyAppExeName}"; WorkingDir: "{app}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "Запустить SafariWindows"; Flags: postinstall nowait skipifsilent

[Code]
const
  WebView2ClientId = '{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}';
  WebView2BootstrapperUrl = 'https://go.microsoft.com/fwlink/p/?LinkId=2124703';

var
  WebView2DownloadPage: TDownloadWizardPage;

function WebView2RuntimeInstalled: Boolean;
var
  Version: String;
begin
  Result := False;

  if RegQueryStringValue(HKLM32,
       'SOFTWARE\Microsoft\EdgeUpdate\Clients\' + WebView2ClientId,
       'pv', Version) then
  begin
    if (Version <> '') and (Version <> '0.0.0.0') then
    begin
      Result := True;
      Exit;
    end;
  end;

  if RegQueryStringValue(HKCU,
       'Software\Microsoft\EdgeUpdate\Clients\' + WebView2ClientId,
       'pv', Version) then
  begin
    if (Version <> '') and (Version <> '0.0.0.0') then
      Result := True;
  end;
end;

function OnWebView2DownloadProgress(const Url, FileName: String;
  const Progress, ProgressMax: Int64): Boolean;
begin
  Result := True;
end;

procedure InitializeWizard;
begin
  WebView2DownloadPage := CreateDownloadPage(
    'Подготовка браузерного компонента',
    'SafariWindows проверяет наличие Microsoft Edge WebView2 Runtime. Если он отсутствует, установщик загрузит его с серверов Microsoft.',
    @OnWebView2DownloadProgress);
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
var
  SetupPath: String;
  ResultCode: Integer;
begin
  Result := '';

  if WebView2RuntimeInstalled then
    Exit;

  WebView2DownloadPage.Clear;
  WebView2DownloadPage.Add(WebView2BootstrapperUrl,
    'MicrosoftEdgeWebView2Setup.exe', '');
  WebView2DownloadPage.Show;
  try
    try
      WebView2DownloadPage.Download;
    except
      Result := 'Не удалось загрузить Microsoft WebView2 Runtime.' + #13#10 +
        'Проверь подключение к интернету и повтори установку.' + #13#10 + #13#10 +
        GetExceptionMessage;
      Exit;
    end;
  finally
    WebView2DownloadPage.Hide;
  end;

  SetupPath := ExpandConstant('{tmp}\MicrosoftEdgeWebView2Setup.exe');
  if not FileExists(SetupPath) then
  begin
    Result := 'Не найден загруженный установщик WebView2 Runtime.';
    Exit;
  end;

  if not Exec(SetupPath, '/silent /install', '', SW_HIDE,
       ewWaitUntilTerminated, ResultCode) then
  begin
    Result := 'Не удалось запустить установщик Microsoft WebView2 Runtime.';
    Exit;
  end;

  if (ResultCode <> 0) and (ResultCode <> 3010) then
  begin
    Result := 'Установщик WebView2 Runtime завершился с кодом ' +
      IntToStr(ResultCode) + '.';
    Exit;
  end;

  if ResultCode = 3010 then
    NeedsRestart := True;
end;
