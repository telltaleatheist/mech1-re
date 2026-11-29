; The Windows installer for players: Inno Setup (jrsoftware.org, free), built
; by tools/build_package.py --installer from the package folder it has just
; staged:
;   iscc /DAppVersion=<version> /DDist=<package folder> /DStem=<Setup's name, no .exe> /O<out dir> tools\package\installer.iss
; It installs for this user by default into the BattleTech family folder,
; %LOCALAPPDATA%\Programs\BattleTech\MechWarrior 1 Rebuild (or where the other
; games are, battletech-root.txt), with a Start-menu shortcut (a desktop one
; ticked by default) and an uninstaller; for every user, into
; %ProgramFiles%\BattleTech, when asked. (re-setup-kit's DESIGN.md, Where a
; game lives.) The copy of the game the setup makes goes into install\ beside
; the program (an earlier version's moves there from the player's folder at its
; first start); the player's settings (MechWarrior.ini), saves, story\ and the
; log live in %APPDATA%\BattleTech\MechWarrior 1 Rebuild. The uninstaller and
; every update leave both alone.
; No file of the original game is in the installer.

#ifndef AppVersion
  #define AppVersion "dev"
#endif
#ifndef Dist
  #error Give /DDist=<the package folder> (build_package.py does).
#endif
#ifndef Stem
  #define Stem "Mech1-Setup-v" + AppVersion
#endif

[Setup]
; This project's own AppId, the same every version: a new installer upgrades
; the old install in place.
AppId={{56BFB0C4-541E-42DD-909E-874C8EDA0D47}
AppName=MechWarrior 1 Rebuild
AppVersion={#AppVersion}
AppVerName=MechWarrior 1 Rebuild {#AppVersion}
AppPublisher=MechWarrior 1 Rebuild (a fan project)
AppComments=MechWarrior (1989), reverse engineered and rebuilt. Built on Elthial's SDL port. It needs your own copy of the game.
; The folder: [Code] DefaultDir. The folder page every time, an upgrade's
; too: it offers the folder already installed to, unless that is an earlier
; version's default ({autopf}\MechWarrior 1 Rebuild), which moves into the
; family folder. A silent run with no /DIR (an earlier version's in-game
; update) stays where it is.
DefaultDirName={code:DefaultDir}
UsePreviousAppDir=no
DisableDirPage=no
DefaultGroupName=MechWarrior 1 Rebuild
DisableProgramGroupPage=yes
; For this user by default (no administrator rights); every user when picked
; in the first dialog or with /ALLUSERS. Over an earlier install the scope is
; that install's (earlier versions installed for every user by default): one
; install, one Add/Remove entry.
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog commandline
UsePreviousPrivileges=yes
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
SetupIconFile=mechwarrior.ico
UninstallDisplayIcon={app}\mw1r.exe
UninstallDisplayName=MechWarrior 1 Rebuild
; The Setup's file name without .exe: Mech1-Setup-v<version> (build_package.py's setup_stem).
OutputBaseFilename={#Stem}
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
#if FileExists(AddBackslash(Dist) + "LICENSE")
LicenseFile={#Dist}\LICENSE
#endif

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[Dirs]
; The original game's files the game sets up beside the program. The game runs
; unelevated, so in an all-users install every user may change it. Never
; removed by the uninstaller unasked ([Code], the last step).
Name: "{app}\install"; Permissions: users-modify; Flags: uninsneveruninstall

[Files]
Source: "{#Dist}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[InstallDelete]
; data\ is ours and replaced whole, so a file an earlier version shipped and
; this one dropped doesn't linger. Nothing else in {app} is touched.
Type: filesandordirs; Name: "{app}\data"
; An earlier version's program, before it was named mw1r.
Type: files; Name: "{app}\mechwarrior.exe"
; What the previews and test versions shipped and no version does now, by exact name:
; the libraries of the old music and the MSVC runtime DLLs nothing here loads.
Type: files; Name: "{app}\mt32emu-2.dll"
Type: files; Name: "{app}\nukedopl.dll"
Type: files; Name: "{app}\concrt140.dll"
Type: files; Name: "{app}\msvcp140_1.dll"
Type: files; Name: "{app}\msvcp140_2.dll"
Type: files; Name: "{app}\msvcp140_atomic_wait.dll"
Type: files; Name: "{app}\msvcp140_codecvt_ids.dll"
Type: files; Name: "{app}\vccorlib140.dll"
Type: files; Name: "{app}\vcruntime140_threads.dll"
Type: files; Name: "{app}\licenses\Munt-COPYING.LESSER.txt"
Type: files; Name: "{app}\licenses\Nuked-LICENSE"

[Icons]
Name: "{autoprograms}\MechWarrior 1 Rebuild"; Filename: "{app}\mw1r.exe"; WorkingDir: "{app}"; Comment: "MechWarrior (1989), rebuilt; built on Elthial's SDL port"
Name: "{autoprograms}\MechWarrior 1 Rebuild - Read me"; Filename: "{app}\README.txt"
Name: "{autodesktop}\MechWarrior 1 Rebuild"; Filename: "{app}\mw1r.exe"; WorkingDir: "{app}"; Comment: "MechWarrior (1989), rebuilt; built on Elthial's SDL port"; Tasks: desktopicon

[Run]
Filename: "{app}\mw1r.exe"; Description: "{cm:LaunchProgram,MechWarrior 1 Rebuild}"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
; Only what the installer put in {app}; the player's folder in %APPDATA% stays.
Type: filesandordirs; Name: "{app}\data"
Type: dirifempty; Name: "{app}"

[Messages]
UninstalledAll=%1 was removed from your computer.%n%nYour settings and saved games are kept in %APPDATA%\BattleTech\MechWarrior 1 Rebuild, and the copy of the game it set up in the install folder where it was installed. Delete them to remove them too. Your own copy of MechWarrior was never changed.

[CustomMessages]
RemoveGameFiles=Also remove the copy of the game it set up, in %1?%n%nYour own copy of MechWarrior is not there and is never changed.

[Code]
// The family folder (re-setup-kit's DESIGN.md, Where a game lives): every game's
// folder in one family root, the one battletech-root.txt records, so each game
// installs beside the others. Shared by the three games' Setups, these names
// changed.
const
  GameKey = 'mw1r';
  GameFolder = 'MechWarrior 1 Rebuild';
  OldDefault = 'MechWarrior 1 Rebuild';  // what every earlier Setup defaulted to, under {autopf}
  UninstallKey = 'Software\Microsoft\Windows\CurrentVersion\Uninstall\{56BFB0C4-541E-42DD-909E-874C8EDA0D47}_is1';

var
  PreviousLooked: Boolean;
  PreviousDir: String;

function SameDir(A, B: String): Boolean;
begin
  Result := (A <> '') and (B <> '') and (CompareText(RemoveBackslashUnlessRoot(A), RemoveBackslashUnlessRoot(B)) = 0);
end;

function RegisteredDir(Root: Integer; var Dir: String): Boolean;
var
  Found: String;
begin
  Result := RegQueryStringValue(Root, UninstallKey, 'Inno Setup: App Path', Found) and (Found <> '');
  if Result then Dir := Found;
end;

// The earlier install's folder, in either scope, "" for none.
function PreviousAppDir(): String;
begin
  if not PreviousLooked then begin
    PreviousLooked := True;
    PreviousDir := '';
    if not RegisteredDir(HKA, PreviousDir) then
      if not RegisteredDir(HKCU, PreviousDir) then
        if not RegisteredDir(HKLM64, PreviousDir) then
          RegisteredDir(HKLM32, PreviousDir);
  end;
  Result := PreviousDir;
end;

function IsOldDefault(Dir: String): Boolean;
begin
  Result := SameDir(Dir, ExpandConstant('{commonpf64}\') + OldDefault) or
            SameDir(Dir, ExpandConstant('{commonpf32}\') + OldDefault) or
            SameDir(Dir, ExpandConstant('{userpf}\') + OldDefault);
end;

function DirGiven(): Boolean;
var
  I: Integer;
begin
  Result := False;
  for I := 1 to ParamCount do
    if CompareText(Copy(ParamStr(I), 1, 5), '/DIR=') = 0 then Result := True;
end;

function FamilyRecord(): String;
begin
  Result := ExpandConstant('{userappdata}\BattleTech\battletech-root.txt');
end;

// battletech-root.txt's root and scope (key=value lines, unknown keys ignored).
function RecordedRoot(var Scope: String): String;
var
  Lines: TArrayOfString;
  I, Eq: Integer;
  Key: String;
begin
  Result := '';
  Scope := '';
  if LoadStringsFromFile(FamilyRecord(), Lines) then
    for I := 0 to GetArrayLength(Lines) - 1 do begin
      Eq := Pos('=', Lines[I]);
      if Eq > 0 then begin
        Key := Trim(Copy(Lines[I], 1, Eq - 1));
        if Key = 'root' then Result := Trim(Copy(Lines[I], Eq + 1, MaxInt))
        else if Key = 'scope' then Scope := Trim(Copy(Lines[I], Eq + 1, MaxInt));
      end;
    end;
end;

// The root a new install goes in: the recorded one while it is there or can be
// made again and is of this install's scope (never a per-user root for every
// user, never an all-users root for this user alone); else the default.
function FamilyRoot(): String;
var
  Scope: String;
begin
  Result := RecordedRoot(Scope);
  if (Result <> '') and not (DirExists(Result) or DirExists(ExtractFileDir(RemoveBackslashUnlessRoot(Result)))) then Result := '';
  if IsAdminInstallMode() and (Scope <> 'all') then Result := '';
  if not IsAdminInstallMode() and (Scope = 'all') then Result := '';
  if Result = '' then begin
    if IsAdminInstallMode() then Result := ExpandConstant('{commonpf}\BattleTech')
    else Result := ExpandConstant('{userpf}\BattleTech');
  end;
end;

function DefaultDir(Param: String): String;
var
  Previous: String;
begin
  Previous := PreviousAppDir();
  // An earlier version's in-game update runs this silently and restarts the
  // program from where it was: it stays there; its next update moves it.
  if WizardSilent() and not DirGiven() and (Previous <> '') then begin
    Result := Previous;
    exit;
  end;
  // A folder the player picked stays; an earlier default moves.
  if (Previous <> '') and not IsOldDefault(Previous) then begin
    Result := Previous;
    exit;
  end;
  Result := AddBackslash(FamilyRoot()) + GameFolder;
end;

// The names in a rebuild-files.sha256 ("<sha256>  <name>" lines) deleted from
// `Dir`, by exact name only.
procedure DeleteNamed(Dir, Listing: String);
var
  Lines: TArrayOfString;
  I, Cut: Integer;
  Name: String;
begin
  if not LoadStringsFromFile(Listing, Lines) then exit;
  for I := 0 to GetArrayLength(Lines) - 1 do begin
    Cut := Pos('  ', Lines[I]);
    if Cut > 0 then begin
      Name := Copy(Lines[I], Cut + 2, MaxInt);
      StringChangeEx(Name, '/', '\', True);
      if (Name <> '') and (Pos('..', Name) = 0) then DeleteFile(AddBackslash(Dir) + Name);
    end;
  end;
end;

// The earlier version's files left in its old default folder after this one
// went elsewhere: only what its own record (rebuild-files.sha256) names, and
// its uninstaller; the folders only when empty, as a player may have put
// things there. 1.0.0 to 1.0.2 wrote no record: for those, by exact name, the
// files this version ships (its own record) and the ones only they shipped
// (the [InstallDelete] list).
procedure RemoveOldCopy(Old: String);
var
  I: Integer;
  Gone: TArrayOfString;
begin
  if FileExists(AddBackslash(Old) + 'rebuild-files.sha256') then
    DeleteNamed(Old, AddBackslash(Old) + 'rebuild-files.sha256')
  else begin
    if not FileExists(AddBackslash(Old) + 'unins000.exe') then exit;  // no Setup's folder: nothing known to be ours
    DeleteNamed(Old, ExpandConstant('{app}\rebuild-files.sha256'));
    SetArrayLength(Gone, 12);
    Gone[0] := 'mechwarrior.exe'; Gone[1] := 'mt32emu-2.dll'; Gone[2] := 'nukedopl.dll'; Gone[3] := 'concrt140.dll';
    Gone[4] := 'msvcp140_1.dll'; Gone[5] := 'msvcp140_2.dll'; Gone[6] := 'msvcp140_atomic_wait.dll';
    Gone[7] := 'msvcp140_codecvt_ids.dll'; Gone[8] := 'vccorlib140.dll'; Gone[9] := 'vcruntime140_threads.dll';
    Gone[10] := 'licenses\Munt-COPYING.LESSER.txt'; Gone[11] := 'licenses\Nuked-LICENSE';
    for I := 0 to GetArrayLength(Gone) - 1 do DeleteFile(AddBackslash(Old) + Gone[I]);
  end;
  DeleteFile(AddBackslash(Old) + 'rebuild-files.sha256');
  DeleteFile(AddBackslash(Old) + 'unins000.exe');
  DeleteFile(AddBackslash(Old) + 'unins000.dat');
  DelTree(AddBackslash(Old) + 'data', True, False, True);  // only empty folders left in it
  DelTree(AddBackslash(Old) + 'licenses', True, False, True);
  RemoveDir(Old);
end;

procedure WriteUtf8(FileName: String; Lines: TArrayOfString);
var
  Temp: String;
begin
  Temp := FileName + '.new';
  if SaveStringsToUTF8FileWithoutBOM(Temp, Lines, False) then begin
    DeleteFile(FileName);
    if not RenameFile(Temp, FileName) then DeleteFile(Temp);
  end;
end;

procedure CurStepChanged(CurStep: TSetupStep);
var
  Mark, Root: TArrayOfString;
  Previous, App: String;
begin
  if CurStep <> ssPostInstall then exit;
  App := ExpandConstant('{app}');
  // The game's mark (re-setup-kit's game_folder.h, its words), and the family root.
  SetArrayLength(Mark, 2);
  Mark[0] := '# A game''s folder, made by a rebuild''s launcher or the game''s setup: its program and its game files.';
  Mark[1] := 'game=' + GameKey;
  WriteUtf8(AddBackslash(App) + 'rebuild-game-folder.txt', Mark);
  SetArrayLength(Root, 4);
  Root[0] := 'root=' + ExtractFileDir(RemoveBackslashUnlessRoot(App));
  if IsAdminInstallMode() then Root[1] := 'scope=all' else Root[1] := 'scope=user';
  Root[2] := 'by=' + GameKey;
  Root[3] := 'at=' + GetDateTimeString('yyyy-mm-dd', '-', ':');
  ForceDirectories(ExtractFileDir(FamilyRecord()));
  WriteUtf8(FamilyRecord(), Root);
  // An earlier default's copy, now installed elsewhere: its old files removed.
  Previous := PreviousAppDir();
  if (Previous <> '') and IsOldDefault(Previous) and not SameDir(Previous, App) then RemoveOldCopy(Previous);
end;

// The game folder's two marks, which [Code] and the game wrote (the uninstaller doesn't know them), and then the
// folder itself if that left it empty (RemoveDir takes only an empty one).
procedure RemoveMarks();
begin
  DeleteFile(ExpandConstant('{app}\rebuild-game-folder.txt'));
  DeleteFile(ExpandConstant('{app}\rebuild-games.txt'));
  RemoveDir(ExpandConstant('{app}'));
end;

// The copy of the game the setup made is kept unless the player asks, once,
// in an uninstall with a player at it (default No); a silent uninstall keeps it.
// The marks stay with a kept copy (they keep it found); with no copy they go.
procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  Install: String;
begin
  if CurUninstallStep <> usPostUninstall then exit;
  Install := ExpandConstant('{app}\install');
  if not DirExists(Install) then begin
    RemoveMarks();
    exit;
  end;
  if UninstallSilent() then exit;
  if MsgBox(FmtMessage(CustomMessage('RemoveGameFiles'), [Install]), mbConfirmation, MB_YESNO or MB_DEFBUTTON2) = IDYES then begin
    DelTree(Install, True, True, True);
    RemoveMarks();
  end;
end;
