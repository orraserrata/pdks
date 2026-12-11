; PDKS — klasik Windows kurulum sihirbazı (Inno Setup 6)
; Derleme: build_setup.bat

#define MyAppName "PDKS"
#define MyAppVersion "1.0.0"
#define MyAppPublisher "Lulus Personel"
#define MyAppExeName "PDKS.exe"
#define MyServiceName "PDKSSyncService"

[Setup]
AppId={{A8F3C2E1-9B4D-4F7A-8E2C-1D5A6B7C8E9F}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
DefaultDirName={autopf}\PDKS
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=yes
PrivilegesRequired=admin
OutputDir=..\dist\installer
OutputBaseFilename=pdks_setup
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
SetupIconFile=..\assets\pdks.ico
ArchitecturesInstallIn64BitMode=x64compatible
UninstallDisplayIcon={app}\{#MyAppExeName}
SetupLogging=yes
CloseApplications=force
RestartApplications=no

[Languages]
Name: "turkish"; MessagesFile: "compiler:Languages\Turkish.isl"
Name: "english"; MessagesFile: "compiler:Default.isl"

[Files]
; Sync ajanı (PyInstaller onedir) + masaüstü paneli
Source: "..\dist\PDKSSync\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs restartreplace
Source: "..\dist\PDKS.exe"; DestDir: "{app}"; Flags: ignoreversion restartreplace
; NSSM
Source: "..\tools\nssm.exe"; DestDir: "{app}"; Flags: ignoreversion restartreplace

[Icons]
Name: "{autodesktop}\PDKS"; Filename: "{app}\{#MyAppExeName}"
Name: "{group}\PDKS"; Filename: "{app}\{#MyAppExeName}"
Name: "{group}\Log klasörü"; Filename: "{app}\logs"
Name: "{group}\Kaldır PDKS"; Filename: "{uninstallexe}"

[Run]
Filename: "{app}\PDKS.exe"; Description: "PDKS uygulamasını başlat"; Flags: postinstall nowait skipifsilent

[UninstallRun]
Filename: "{app}\nssm.exe"; Parameters: "stop {#MyServiceName}"; Flags: runhidden; RunOnceId: "StopSvc"
Filename: "{app}\nssm.exe"; Parameters: "remove {#MyServiceName} confirm"; Flags: runhidden; RunOnceId: "RemoveSvc"

[Code]
var
  SupabasePage, DevicePage, OptionsPage: TWizardPage;
  UrlEdit, KeyEdit, IpEdit, PortEdit, IntervalEdit, RetentionEdit: TNewEdit;
  ClearDevice: TNewCheckBox;
  ExistingServiceKey, ExistingUrl, ExistingIp, ExistingPort, ExistingInterval, ExistingRetention: String;

function SendTextMessage(hWnd: THandle; Msg: Cardinal; wParam: Longint; lParam: String): Longint;
  external 'SendMessageW@user32.dll stdcall';

function IsValidIp(const S: String): Boolean;
var
  P1, P2, P3: Integer;
  A, B, C, D: String;
  N1, N2, N3, N4: Integer;
begin
  Result := False;
  P1 := Pos('.', S);
  if P1 = 0 then Exit;
  A := Copy(S, 1, P1 - 1);
  P2 := Pos('.', Copy(S, P1 + 1, Length(S)));
  if P2 = 0 then Exit;
  P2 := P1 + P2;
  B := Copy(S, P1 + 1, P2 - P1 - 1);
  P3 := Pos('.', Copy(S, P2 + 1, Length(S)));
  if P3 = 0 then Exit;
  P3 := P2 + P3;
  C := Copy(S, P2 + 1, P3 - P2 - 1);
  D := Copy(S, P3 + 1, Length(S));
  N1 := StrToIntDef(A, -1);
  N2 := StrToIntDef(B, -1);
  N3 := StrToIntDef(C, -1);
  N4 := StrToIntDef(D, -1);
  Result := (N1 >= 0) and (N1 <= 255) and (N2 >= 0) and (N2 <= 255) and
            (N3 >= 0) and (N3 <= 255) and (N4 >= 0) and (N4 <= 255);
end;

function GetEnvValue(const FileName, Key: String): String;
var
  Lines: TArrayOfString;
  I, P: Integer;
  Line, K: String;
begin
  Result := '';
  if not FileExists(FileName) then Exit;
  if not LoadStringsFromFile(FileName, Lines) then Exit;
  for I := 0 to GetArrayLength(Lines) - 1 do
  begin
    Line := Trim(Lines[I]);
    if (Line = '') or (Line[1] = '#') then Continue;
    P := Pos('=', Line);
    if P = 0 then Continue;
    K := Trim(Copy(Line, 1, P - 1));
    if CompareText(K, Key) = 0 then
    begin
      Result := Trim(Copy(Line, P + 1, Length(Line)));
      Exit;
    end;
  end;
end;

procedure TryLoadExistingEnv;
var
  EnvFile, V: String;
begin
  { Kutular boş kalır. Eski kurulumda alan boş geçilirse bu değerler korunur. }
  EnvFile := WizardDirValue + '\.env';
  if not FileExists(EnvFile) then Exit;
  ExistingUrl := GetEnvValue(EnvFile, 'SUPABASE_URL');
  ExistingServiceKey := GetEnvValue(EnvFile, 'SUPABASE_SERVICE_KEY');
  ExistingIp := GetEnvValue(EnvFile, 'DEVICE_IP');
  ExistingPort := GetEnvValue(EnvFile, 'DEVICE_PORT');
  ExistingInterval := GetEnvValue(EnvFile, 'SYNC_INTERVAL_SECONDS');
  ExistingRetention := GetEnvValue(EnvFile, 'LOG_RETENTION_DAYS');
  V := Lowercase(GetEnvValue(EnvFile, 'SYNC_CLEAR_DEVICE_DATA'));
  if V = 'false' then
    ClearDevice.Checked := False
  else if V = 'true' then
    ClearDevice.Checked := True;
end;

procedure Cue(Ed: TNewEdit; const Text: String);
begin
  if Ed.Handle <> 0 then
    SendTextMessage(Ed.Handle, $1501, 0, Text);
end;

function AddCaption(Parent: TWinControl; ATop: Integer; const ACaption: String): Integer;
var
  Lbl: TNewStaticText;
begin
  Lbl := TNewStaticText.Create(WizardForm);
  Lbl.Parent := Parent;
  Lbl.Caption := ACaption;
  Lbl.Left := 0;
  Lbl.Top := ATop;
  if Parent.ClientWidth > 40 then
    Lbl.Width := Parent.ClientWidth
  else
    Lbl.Width := 400;
  Lbl.Font.Name := 'Segoe UI';
  Lbl.Font.Size := 9;
  Lbl.Font.Color := $008B7464;
  Result := ATop + 20;
end;

function AddEdit(Parent: TWinControl; ATop: Integer; Password: Boolean): TNewEdit;
begin
  Result := TNewEdit.Create(WizardForm);
  Result.Parent := Parent;
  Result.Left := 0;
  Result.Top := ATop;
  if Parent.ClientWidth > 40 then
    Result.Width := Parent.ClientWidth
  else
    Result.Width := 400;
  Result.Font.Name := 'Segoe UI';
  Result.Font.Size := 12;
  Result.Height := 34;
  Result.Text := '';
  if Password then
    Result.PasswordChar := '*';
end;

procedure InitializeWizard;
var
  Top: Integer;
  Surf: TWinControl;
begin
  SupabasePage := CreateCustomPage(wpSelectDir,
    'Supabase bağlantısı',
    'Kutular boştur. Gri yazı örnektir, kaydedilen değer değildir.');
  Surf := SupabasePage.Surface;
  Top := AddCaption(Surf, 6, 'Supabase URL');
  UrlEdit := AddEdit(Surf, Top, False);
  Top := AddCaption(Surf, UrlEdit.Top + UrlEdit.Height + 18, 'Service Role key');
  KeyEdit := AddEdit(Surf, Top, True);

  DevicePage := CreateCustomPage(SupabasePage.ID,
    'PDKS cihazı',
    'IP ve port boş gelir. Gri yazı yalnızca örnektir.');
  Surf := DevicePage.Surface;
  Top := AddCaption(Surf, 6, 'Cihaz IP adresi');
  IpEdit := AddEdit(Surf, Top, False);
  Top := AddCaption(Surf, IpEdit.Top + IpEdit.Height + 18, 'Port');
  PortEdit := AddEdit(Surf, Top, False);

  OptionsPage := CreateCustomPage(DevicePage.ID,
    'Sync seçenekleri',
    'Boş bırakırsanız aralık 300 saniye, log saklama 14 gün kabul edilir.');
  Surf := OptionsPage.Surface;
  Top := AddCaption(Surf, 6, 'Sync aralığı (saniye)');
  IntervalEdit := AddEdit(Surf, Top, False);
  Top := AddCaption(Surf, IntervalEdit.Top + IntervalEdit.Height + 18, 'Log saklama (gün)');
  RetentionEdit := AddEdit(Surf, Top, False);

  ClearDevice := TNewCheckBox.Create(WizardForm);
  ClearDevice.Parent := Surf;
  ClearDevice.Caption := 'Sync sonrası cihazdaki yoklama kayıtlarını sil';
  ClearDevice.Left := 0;
  ClearDevice.Top := RetentionEdit.Top + RetentionEdit.Height + 22;
  ClearDevice.Width := Surf.ClientWidth;
  ClearDevice.Font.Name := 'Segoe UI';
  ClearDevice.Font.Size := 10;
  ClearDevice.Checked := True;
end;

procedure CurPageChanged(CurPageID: Integer);
begin
  if CurPageID = SupabasePage.ID then
  begin
    UrlEdit.Width := SupabasePage.Surface.ClientWidth;
    KeyEdit.Width := SupabasePage.Surface.ClientWidth;
    Cue(UrlEdit, 'https://ornek-proje.supabase.co');
    Cue(KeyEdit, 'Service Role anahtarını yapıştırın');
  end;
  if CurPageID = DevicePage.ID then
  begin
    IpEdit.Width := DevicePage.Surface.ClientWidth;
    PortEdit.Width := DevicePage.Surface.ClientWidth;
    Cue(IpEdit, '192.168.1.50');
    Cue(PortEdit, '4370');
  end;
  if CurPageID = OptionsPage.ID then
  begin
    IntervalEdit.Width := OptionsPage.Surface.ClientWidth;
    RetentionEdit.Width := OptionsPage.Surface.ClientWidth;
    ClearDevice.Width := OptionsPage.Surface.ClientWidth;
    Cue(IntervalEdit, '300');
    Cue(RetentionEdit, '14');
  end;
end;

function NextButtonClick(CurPageID: Integer): Boolean;
var
  Url, Key, Ip, Port, Interval, Retention: String;
begin
  Result := True;

  { Dizin seçildikten sonra mevcut .env değerlerini forma doldur }
  if CurPageID = wpSelectDir then
    TryLoadExistingEnv;

  if CurPageID = SupabasePage.ID then
  begin
    Url := Trim(UrlEdit.Text);
    if Url = '' then
      Url := ExistingUrl;
    Key := Trim(KeyEdit.Text);
    if Key = '' then
      Key := ExistingServiceKey;
    if (Length(Url) < 12) or (Pos('https://', Url) <> 1) then
    begin
      MsgBox('Geçerli bir Supabase URL girin (https://...).', mbError, MB_OK);
      Result := False;
      Exit;
    end;
    if Length(Key) < 20 then
    begin
      MsgBox('Service Role key zorunludur.', mbError, MB_OK);
      Result := False;
      Exit;
    end;
  end;

  if CurPageID = DevicePage.ID then
  begin
    Ip := Trim(IpEdit.Text);
    if Ip = '' then
      Ip := ExistingIp;
    Port := Trim(PortEdit.Text);
    if Port = '' then
      Port := ExistingPort;
    if not IsValidIp(Ip) then
    begin
      MsgBox('Geçerli bir IPv4 adresi girin. Örnek: 192.168.0.139', mbError, MB_OK);
      Result := False;
      Exit;
    end;
    if StrToIntDef(Port, 0) <= 0 then
    begin
      MsgBox('Geçerli bir port girin (örn. 4370).', mbError, MB_OK);
      Result := False;
      Exit;
    end;
  end;

  if CurPageID = OptionsPage.ID then
  begin
    Interval := Trim(IntervalEdit.Text);
    if Interval = '' then
      Interval := ExistingInterval;
    if Interval = '' then
      Interval := '300';
    Retention := Trim(RetentionEdit.Text);
    if Retention = '' then
      Retention := ExistingRetention;
    if Retention = '' then
      Retention := '14';
    if StrToIntDef(Interval, 0) < 30 then
    begin
      MsgBox('Sync aralığı en az 30 saniye olmalı.', mbError, MB_OK);
      Result := False;
      Exit;
    end;
    if StrToIntDef(Retention, 0) < 1 then
    begin
      MsgBox('Log saklama en az 1 gün olmalı.', mbError, MB_OK);
      Result := False;
      Exit;
    end;
  end;
end;

procedure WriteDotEnv;
var
  Lines, Path, ClearFlag, Url, Key, Ip, Port, Interval, Retention: String;
begin
  if ClearDevice.Checked then
    ClearFlag := 'true'
  else
    ClearFlag := 'false';
  Url := Trim(UrlEdit.Text);
  if Url = '' then Url := ExistingUrl;
  Key := Trim(KeyEdit.Text);
  if Key = '' then Key := ExistingServiceKey;
  Ip := Trim(IpEdit.Text);
  if Ip = '' then Ip := ExistingIp;
  Port := Trim(PortEdit.Text);
  if Port = '' then Port := ExistingPort;
  Interval := Trim(IntervalEdit.Text);
  if Interval = '' then Interval := ExistingInterval;
  if Interval = '' then Interval := '300';
  Retention := Trim(RetentionEdit.Text);
  if Retention = '' then Retention := ExistingRetention;
  if Retention = '' then Retention := '14';
  Path := ExpandConstant('{app}\.env');
  Lines :=
    '# PDKS Sync - Inno Setup' + #13#10 +
    'SUPABASE_URL=' + Url + #13#10 +
    'SUPABASE_SERVICE_KEY=' + Key + #13#10 +
    'DEVICE_IP=' + Ip + #13#10 +
    'DEVICE_PORT=' + Port + #13#10 +
    'SYNC_INTERVAL_SECONDS=' + Interval + #13#10 +
    'LOG_RETENTION_DAYS=' + Retention + #13#10 +
    'SYNC_CLEAR_DEVICE_DATA=' + ClearFlag + #13#10 +
    'SYNC_AUTO_CREATE_PERSONEL=false' + #13#10 +
    'SYNC_DAY_START_HOUR=5' + #13#10 +
    'SYNC_MIN_INTERVAL_SECONDS=300' + #13#10;
  ForceDirectories(ExpandConstant('{app}\logs'));
  SaveStringToFile(Path, Lines, False);
end;

function ExecNssm(const Params: String): Boolean;
var
  ResultCode: Integer;
begin
  Result := Exec(
    ExpandConstant('{app}\nssm.exe'),
    Params,
    ExpandConstant('{app}'),
    SW_HIDE,
    ewWaitUntilTerminated,
    ResultCode
  );
end;

procedure ConfigureService;
var
  ResultCode: Integer;
  AppExe: String;
begin
  AppExe := ExpandConstant('{app}\PDKSSync.exe');

  { Mevcut servisi durdur / kaldır (güncelleme) }
  Exec('sc.exe', 'stop {#MyServiceName}', '', SW_HIDE, ewWaitUntilTerminated, ResultCode);
  Sleep(1500);
  ExecNssm('remove {#MyServiceName} confirm');
  Sleep(500);

  if not ExecNssm('install {#MyServiceName} "' + AppExe + '"') then
  begin
    MsgBox('Servis kurulamadı (nssm install).', mbError, MB_OK);
    Exit;
  end;

  ExecNssm('set {#MyServiceName} AppDirectory "' + ExpandConstant('{app}') + '"');
  ExecNssm('set {#MyServiceName} DisplayName "PDKS Sync Service"');
  ExecNssm('set {#MyServiceName} Description "PDKS cihaz senkronizasyon ajanı"');
  ExecNssm('set {#MyServiceName} Start SERVICE_AUTO_START');
  ExecNssm('set {#MyServiceName} AppStdout "' + ExpandConstant('{app}\logs\nssm-stdout.log') + '"');
  ExecNssm('set {#MyServiceName} AppStderr "' + ExpandConstant('{app}\logs\nssm-stderr.log') + '"');
  ExecNssm('set {#MyServiceName} AppRotateFiles 1');
  ExecNssm('set {#MyServiceName} AppRotateBytes 2097152');

  { Eski dosya karışık kodlamada. Yenisi UTF-8 işaretiyle başlasın. }
  DeleteFile(ExpandConstant('{app}\logs\nssm-stderr.log'));
  DeleteFile(ExpandConstant('{app}\logs\nssm-stdout.log'));

  Exec('sc.exe', 'start {#MyServiceName}', '', SW_HIDE, ewWaitUntilTerminated, ResultCode);
end;

function ProcessExists(const Image: String): Boolean;
var
  ResultCode: Integer;
begin
  Result := Exec(
    ExpandConstant('{cmd}'),
    '/C tasklist /FI "IMAGENAME eq ' + Image + '" | find /I "' + Image + '" >nul',
    '',
    SW_HIDE,
    ewWaitUntilTerminated,
    ResultCode
  ) and (ResultCode = 0);
end;

procedure StopAppsBeforeCopy;
var
  ResultCode, I: Integer;
begin
  { Çalışan ajan exe'yi kilitler; dosyalar kopyalanmadan önce durdur }
  Exec(ExpandConstant('{sys}\sc.exe'), 'stop {#MyServiceName}', '', SW_HIDE, ewWaitUntilTerminated, ResultCode);
  if FileExists(ExpandConstant('{app}\nssm.exe')) then
    Exec(ExpandConstant('{app}\nssm.exe'), 'stop {#MyServiceName}', '', SW_HIDE, ewWaitUntilTerminated, ResultCode);

  for I := 1 to 25 do
  begin
    if not ProcessExists('PDKSSync.exe') then
      Break;
    Sleep(400);
  end;

  Exec(ExpandConstant('{sys}\taskkill.exe'), '/F /IM PDKSSync.exe', '', SW_HIDE, ewWaitUntilTerminated, ResultCode);
  Exec(ExpandConstant('{sys}\taskkill.exe'), '/F /IM PDKS.exe', '', SW_HIDE, ewWaitUntilTerminated, ResultCode);
  Sleep(500);
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
begin
  Result := '';
  NeedsRestart := False;
  StopAppsBeforeCopy;
end;

procedure CurStepChanged(CurStep: TSetupStep);
begin
  if CurStep = ssPostInstall then
  begin
    WriteDotEnv;
    ConfigureService;
  end;
end;

function InitializeUninstall: Boolean;
var
  ResultCode: Integer;
begin
  Result := True;
  Exec('sc.exe', 'stop {#MyServiceName}', '', SW_HIDE, ewWaitUntilTerminated, ResultCode);
  Sleep(1000);
end;
