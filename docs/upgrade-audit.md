# Upgrade audit: a player's data and our old copies (MechWarrior 1 Rebuild)

What an upgrade to 1.2.0 does with everything a player has from an earlier release (1.0.0 to 1.1.2): where their
data lives, what happens to each kind of install, and the gaps found and fixed. The rule for this release: no
player loses a save, and no old copy of ours is left behind where we can tell it is ours. When in doubt, the data
is kept.

## 1. Where a player's data lives

The player's folder is SDL's per-user folder for `BattleTech` / `MechWarrior 1 Rebuild` (src/Setup/Setup.h,
`kOrganisation`, `kApplication`). It has the same name in every release, 1.0.0 to 1.2.0:

| Platform | The player's folder |
| --- | --- |
| Windows | `%APPDATA%\BattleTech\MechWarrior 1 Rebuild\` |
| macOS | `~/Library/Application Support/BattleTech/MechWarrior 1 Rebuild/` |
| Linux | `$XDG_DATA_HOME/BattleTech/MechWarrior 1 Rebuild/` (`~/.local/share/...`) |

It holds:

- **saves:** `STEM.GAM`, 8.3 names. The game reads and writes saves only here (src/include/mechwarrior/game_files.h:
  `create_save`, `list_saves`; a `.GAM` name opens from here, any other name from the game files).
- **settings and keys:** `MechWarrior.ini` (music, combat speed, the game files in use as `game_folder=`). The
  program's own `MechWarrior.ini` beside it holds only the release's timing defaults and is replaced by updates.
- **the story:** `story/`, imported once from the player's `MW_EGA.EXE`.
- **the log:** `mechwarrior.log`.
- **screenshots:** F12 captures, beside the saves.
- **up to 1.1.2, the setup's copy of the game:** `install/`, a copy the setup made of a download, a disc, an image,
  or a picked folder.

Folders renamed or moved between versions:

- The previews kept the player's folder in `BattleTechReverse/MechWarrior`. It is copied in once
  (`settle_user_folder`, carry-over) and left as it was.
- The test installs used `MicroProse/MechWarrior 1 Rebuild`. It is moved across once (`move_once`), and
  `MicroProse` is removed only if that left it empty.
- 1.2.0: the setup's `install/` moves from the player's folder into the game's folder
  (`<game folder>/install`, beside the program), at the first start that has a game folder. This happens only while
  it is the copy in use and carries our mark (`mechwarrior-install.txt`). On the same disk it is a rename; across
  disks a copy with its room checked first, then the old one removed. A copy that can't be moved stays in use where
  it is.

**The original's own saves.** The DOS game writes its campaigns as `STEM.GAM` beside its program, so a player's
DOS copy holds the saves they played with (the 1989 copy the project knows holds three, from 1992). Until 1.2.0 no
release read them: the rebuild reads saves only from the player's folder. They sat in two places:

- in the player's own copy, read where it is;
- in `install/`, when the setup copied a DOS folder there: the kit's copy takes the whole folder.

1.2.0 brings them across (section 3, gap 1).

## 2. Every install kind, and what upgrading to 1.2.0 does

Every row's saves are in the player's folder. No install, update, uninstall or move here reads or writes it, except
the update's backup: the kit's backup copies the saves, the story and the settings first (`MwSetupBackupList`). The
game never writes into its game files (`never_written`, `read_only_install`).

| Install kind | Where the new copy lands | Our old copy removed? | Saves reached? |
| --- | --- | --- | --- |
| Windows Setup 1.0.0–1.0.2 (for every user, `%ProgramFiles%\MechWarrior 1 Rebuild`, no record of its files) | The new Setup offers `%ProgramFiles%\BattleTech\MechWarrior 1 Rebuild` and keeps the install for every user (`UsePreviousPrivileges`). | Yes, by exact name, and only where `unins000.exe` shows a Setup's folder (`RemoveOldCopy`): the files this version ships and the 12 only those versions shipped. Anything else a player put there stays; the folders go only when empty. | Yes: the player's folder is unchanged. |
| Windows Setup 1.1.0–1.1.2 (for every user, the same default; with `rebuild-files.sha256`) | Run by hand: as above. Through 1.1.x's in-game update, which runs the new Setup silently with no `/DIR`: in place. 1.2.0's own update later passes the family folder (the kit's `setup_move_dir`, `old_defaults`), and the Setup moves it there. | Yes, by the old copy's own record (`RemoveOldCopy`). The one AppId keeps one registered install: Inno re-registers it where it now is, so no old entry stays behind. | Yes. |
| Windows Setup in a folder the player chose | The same folder. | Inno replaces its own files; nothing else is touched. | Yes. |
| Windows zip, unzipped by the player | In place, by the in-game update (1.1.1 and later): a folder swap that keeps `install/` and the mark. 1.1.0's zip can't update itself and needs a new download. | A player's own unzip of an older zip carries no mark, so a new copy put elsewhere (a Setup, another unzip) leaves it alone. The notes say so. | Yes. |
| macOS dmg, the app dragged to Applications (every release up to 1.1.2) | In place, by the in-game update (1.1.0 and later), which reads the old-name flat image. At the next plain start the app moves into `/Applications/BattleTech/MechWarrior 1 Rebuild/` (the kit's `move_loose_mac_app_at_start`). | Nothing is left behind: the app is moved, not copied. | Yes. |
| macOS: 1.0.x (no in-game update), or a player who drags 1.2.0's folder in beside the old app | The new folder, `/Applications/MechWarrior 1 Rebuild/` | **No.** Gap 2: the old app stays beside it. | Yes: both copies read the one player's folder. |
| Linux AppImage | In place, by the in-game update: the file is replaced. The game files go into `<the AppImage's folder>/MechWarrior 1 Rebuild files/install`, else the player's folder. | The old file is the one replaced. A second download kept elsewhere is the player's own. | Yes. |
| Linux tar.gz folder | In place, by the in-game update: a folder swap that keeps `install/` and the mark. | As the zip. | Yes. |
| Launcher-installed | The launcher's `<games root>/MechWarrior 1 Rebuild/mw1r`, updated by the launcher. | The launcher's own. | Yes. |

## 3. Gaps, and what was done

1. **The original's own saves were never brought across (fixed).** A player's DOS saves stayed in their copy, or
   in `install/`, and never showed in the game. They were also at risk there: the uninstaller's "also remove the
   copy of the game it set up", or a new setup into `install/` (`swap_in_folder`), takes `install/` away whole.
   - From 1.2.0, `setup::import_dos_saves` (src/Setup/Setup.h) copies every `STEM.GAM` in the game files in use
     into the player's folder. It runs at every start's settle, before any setup of that start can replace a copy,
     from the copy `MechWarrior.ini` names and from the setup's old `install/` beside the saves, even when that one is
     no longer in use. It runs again once the game files are resolved, for a copy picked at that start.
   - Each save is written as `NAME.part`, its SHA-256 checked against the source's, then renamed into place.
   - It is never written over a save already there: a different save by that name (in any case) is kept, and the
     original's stays where it is, said in the log.
   - It is never removed from the game files: a player's own copy is never changed.
   - Each save looked at is listed in `imported-saves.txt`, so it comes across once. A save the player deletes in
     the game doesn't come back; one the DOS game changes later is looked at again.
   - A log line for each save: copied, already there, kept, or failed and tried again at the next start.
   - The saves load: `save_roundtrip` with `MW1O_DOS_SAVES` re-encodes each to the same block.
2. **A Mac app left beside the new folder (open: needs the kit).** The new app could find a loose app of ours (our
   bundle id, every file listed in its own `rebuild-files.sha256`) in an Applications folder at its plain start, and
   move it to the Trash. This belongs in the kit beside `move_loose_mac_app_at_start`, for every game. Waiting for a
   decision; until then the notes tell a Mac player to drag the old app to the Trash, or to update from the game's
   menu instead.
3. **An `install/` in the player's folder that isn't in use (kept).** A copy the setup made, if the player then
   picked another copy, stays in the player's folder: 1.2.0 moves only the copy in use. Its saves now come across
   (gap 1). The copy itself is kept: the menu's GAME FILES can pick it again, and it is about 1 MB.
4. **Checked, no gap:**
   - An update or a reinstall never writes over a save in `install/`. The game never writes there, Inno writes only
     its own files, the folder update keeps `install/` whole, and a new setup goes into a new folder or replaces our
     own marked one (gap 1 now brings its saves across first).
   - Only the uninstaller's question removes `install/`, and only when the player answers yes.

## The MW3 audit's checks

1. **Files made from the original's files, following them into the game's folder: not applicable.** The only thing
   made from them is the story, imported from `MW_EGA.EXE` into the player's folder's `story/` and read from there,
   wherever the game files are. The game writes nothing beside its game files (`never_written`).
2. **Folders the game writes inside an all-users Setup's `{app}`: done.** Only `install/`, which the setup writes,
   has `users-modify` and `uninsneveruninstall` ([Dirs] in tools/package/installer.iss). The game writes saves,
   settings, the log and screenshots only in the player's folder.
3. **The update's backup: done.** `MwSetupBackupList` covers the saves (`*.GAM`), the story and `MechWarrior.ini`,
   which holds every setting and the keys. The log and screenshots are not backed up; no update touches the player's
   folder.
4. **Old default folders the Setup doesn't move: done.** The update's `old_defaults` names
   `%ProgramFiles%\MechWarrior 1 Rebuild`. The Setup it runs moves that copy into the family folder and removes the
   old one by its record (`RemoveOldCopy`), under the one AppId. 1.1.x's updates pass no folder, so those copies
   stay in place until 1.2.0's own update moves them.
5. **Files players put in place: done.** The only place players are told to put files is their own copy of the
   game. It is read where it is, never moved (the `install/` move takes only our marked copy) and never deleted. The
   folder update refuses a folder that holds files its record doesn't name, so nothing of a player's in our program
   folder goes with a swap. The uninstaller removes only its own files, and `install/` only when the player says
   yes.
6. **The DOS saves: found and fixed (gap 1).** An update, a reinstall or a GAME FILES repick never writes the
   original's files over a save. The setup copies only into a new folder or replaces our own marked one, and the game
   never writes into its game files. But a repick, a launcher's setup or the uninstaller's question can take away a
   copy holding the original's saves. They are now brought into the player's folder before any of those can run.

## 4. Tests

- `setup` (tests/setup_test.cpp, `dos_saves`), on stand-in bytes:
  - a save copied;
  - a different save by that name kept;
  - the same save not copied again;
  - names that aren't 8.3 saves, folders and `DATA.DEF` left out;
  - the originals untouched, and no `.part` left;
  - a second start looking at nothing again;
  - a deleted save not coming back;
  - a changed one coming across;
  - no game folder, and a game folder that is the player's folder.
- Break: writing over a save already there fails two cases.
- `setup_download` (`dos_saves_at_settle`): a save in the copy `MechWarrior.ini` names, and one in the setup's old
  `install/`, both come across at the settle and both stay where they were. Break: the copy in use not looked at
  fails it.
- The real program, an installed start whose game files are the 1989 copy, with its three real saves:
  - each comes across byte for byte, the copy's own left unchanged, a log line for each;
  - the three load through `save_roundtrip` (`MW1O_DOS_SAVES`).
- At the release gate (`claude-files/scratch/install-matrix/gate-list.md`), each install kind's upgrade from 1.1.2
  with a real save in the player's folder and one in the old copy:
  - the Setup (for every user from the old default, and in a chosen folder);
  - the zip and the tar.gz by the in-game update;
  - the Mac app by the in-game update, then its move;
  - the AppImage;
  - the launcher.
  After each, the new copy lists and loads both saves, and our old copy is gone, but where gap 2 or a player's own
  unzip says it stays.
