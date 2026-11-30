**MechWarrior 1 Rebuild** is a fan rebuild of MechWarrior (Activision, 1989, developed by Dynamix) for today's Windows,
macOS and Linux. It is built on [Elthial's MechWarrior SDL port](https://github.com/Elthial/Mechwarrior-sdl-port), the
readable reconstruction of the original program, whose research and code it continues. It is not an emulator and not a
patched copy. It is unofficial and free, and not affiliated with or endorsed by any holder of rights in the game.

**1.3.0 tidies away old copies earlier Setups left behind, and the Setup keeps out of folders holding other files.** The
game itself plays as in 1.0.2.

## New in 1.3.0

- **Windows: old copies an earlier Setup left behind are cleared.** A MechWarrior 1 Rebuild folder from an earlier Setup
  that no uninstaller points to any more is tidied at the game's start and by the new Setup: only the files the Rebuild
  installed there, each checked against the record of what was installed, are removed. Anything else in it, your own
  files included, stays, and what stayed is said once in the menu's corner.
- **The Setup won't install into a folder holding other files,** such as the original game's. It takes the folder the
  game is installed in now, an empty or new one, or one already marked as this game's.
- **Windows: the game's log keeps every line.** A message written straight to the error stream could write over the
  lines before it.
- **The SETUP reminder shows at every start,** started from the launcher too, for a few seconds in the corner.
- **Started from the launcher, the game shows UPDATE AVAILABLE in its corner when the launcher knows of a newer
  version,** and sends you back to the launcher to get it. Started on its own, it keeps its own update check.
- **The game counts its installs and updates.** On its first start after an install or an update it sends one request
  to reverse-engineered.com: the game, the version it went from and to, who did it (the game, the launcher, or you
  with a Setup, disk image or zip) and where the files came from. No name, account, machine id or path. `send_counts=0`
  in `MechWarrior.ini`, in your own folder, turns it off.

## New in 1.2.0

- **Your saves from the original DOS game come across.** The first start finds the campaigns saved in your copy of
  MechWarrior (its `.GAM` files) and copies each into your saves folder, next to the Rebuild's own, without changing
  your copy. A save already there by the same name is kept, and a save is never removed from your copy.
- **The game lives in the BattleTech folder.** The Windows Setup now installs for you alone by default, into
  `%LOCALAPPDATA%\Programs\BattleTech\MechWarrior 1 Rebuild`, without asking for an administrator. Choose "for all
  users" to install into `%ProgramFiles%\BattleTech\MechWarrior 1 Rebuild`, or pick any other folder. On a Mac the
  folder is `/Applications/BattleTech/MechWarrior 1 Rebuild`. The other rebuilt BattleTech games and the launcher use
  the same BattleTech folder.
- **The original game's files sit with the game.** The copy the setup makes of your original game now goes into an
  `install` folder inside the game's own folder, beside the program, not into your personal folder. The copy earlier
  versions made is moved there once, at the first start. If the game's folder can't be written to, the copy stays in
  your personal folder, as before.
- **Installed for all users: every account can set the game up, and the install folder keeps its permissions.**
- **A copy with a file missing isn't played.** If the game files you chose lack a file the game needs, the setup window
  opens and names what is missing, with no PLAY button, instead of starting a game that would stop part way. A damaged
  file or one unlike the ones this project knows is still only pointed out, and you can go on.
- **A copy found at the first start is set up at once**, as these notes always said, instead of being shown with an
  INSTALL button to press.
- **The Setup:**
  - Only one copy is installed at a time. If the game is installed for all users, a Setup run for you alone says so
    and stops, and the other way round. There is one entry in Windows' installed apps.
  - Uninstalling asks whether to remove the original game's files too. The answer is No unless you choose Yes, and
    your saves and settings are never removed. No empty folder is left behind.
  - Folder names with letters outside English, such as accented letters, are handled correctly.
- **The Mac download holds the game's folder.** Open the dmg and drag the **MechWarrior 1 Rebuild** folder to
  Applications. The app sits in it, and the original game's files go beside it, in its `install` folder.
- **On a Mac, an app on its own in Applications moves into its folder by itself.** If the app sits straight in
  Applications (as earlier versions put it), the first start you make moves it into
  `/Applications/BattleTech/MechWarrior 1 Rebuild` (or into the same folder under your own Applications, if the main
  one can't be written to). A start by the launcher or for the setup never moves it.
- **New file names.** The downloads are now called `Mech1-v1.2.0-...` and `Mech1-Setup-v1.2.0.exe`. The same files
  are on this page under the old names too (`MW1-Rebuild-mw1r-v1.2.0-...`), because copies of 1.1.2 and earlier ask
  for those names when they update. Download either; they are the same program.

## Updating

Your saves and settings are in your personal folder, and no install, update or uninstall touches them:
`%APPDATA%\BattleTech\MechWarrior 1 Rebuild` on Windows, `~/Library/Application Support/BattleTech/MechWarrior 1 Rebuild`
on a Mac, `~/.local/share/BattleTech/MechWarrior 1 Rebuild` on Linux. An update from the menu over the game backs up
your saves, the story and your settings first.

- **Installed through the BattleTech launcher:** the launcher brings 1.3.0 itself, with its own update.
- **1.1.0 and later:** take 1.3.0 from the menu over the game (Shift+Alt+F1, Cmd+Shift+F1 on a Mac, then UPDATES and
  UPDATE NOW). It updates the copy where it is. The 1.1.0 Windows zip can't update itself: download 1.3.0 by hand once.
- **Windows Setup, run by hand:** a copy in the old default folder, `%ProgramFiles%\MechWarrior 1 Rebuild`, is moved to
  `%ProgramFiles%\BattleTech\MechWarrior 1 Rebuild`, still for all users. A copy in a folder you picked stays there.
- **If you unpacked an earlier version yourself and now use another copy, you can delete the old folder.** Your saves
  and settings aren't in it.
- **macOS:** after the menu's update, the next start you make moves the app into the BattleTech folder (above). If you
  drag the new dmg's folder to Applications instead, drag the old app to the Trash afterwards; your saves are not in
  it.

## Downloads

- **Windows (64-bit):** `Mech1-Setup-v1.3.0.exe` installs it with a Start-menu shortcut. `Mech1-v1.3.0-win64.zip` is
  the same program to unpack anywhere and run `mw1r.exe`. Neither is signed, so Windows may warn first: choose "More
  info", then "Run anyway".
- **macOS 12 or later (Apple silicon and Intel):** `Mech1-v1.3.0-mac.dmg`. Open it and drag the MechWarrior 1 Rebuild
  folder to Applications. The app is signed and notarized, so it opens like any other app.
- **Linux (x86-64; needs glibc 2.38 or later and GCC 13's libstdc++; tested on Ubuntu 24.04):**
  `Mech1-v1.3.0-x86_64.AppImage`: make it executable and run it. An AppImage needs FUSE's `fusermount`; on a system
  without it, start it with `APPIMAGE_EXTRACT_AND_RUN=1` set. `Mech1-v1.3.0-linux-x86_64.tar.gz` is the same program
  to unpack and run as `./mw1r`.
- **The old names** (`MW1-Rebuild-mw1r-v1.3.0-Setup.exe`, `-win64.zip`, `-mac.dmg`, `-x86_64.AppImage`,
  `-linux-x86_64.tar.gz`) are the same programs, for the updates of earlier copies. The old-name Mac image holds the
  app alone, as earlier versions' did.
- **`SHA256SUMS`** lists every file's SHA-256.

## Bring your own copy of the game

None of the game's files are in these downloads. The game needs your own copy of MechWarrior for DOS: the 1989 release
or the one of 1990-01-22. The first start finds a copy on your computer and sets it up at once, in a small window, or
you pick your copy in the setup window: its `BTECH.EXE`, any file in its folder, or the archive it came in. If files
are missing, damaged or unlike the ones this project knows, it says so first. Your copy is never changed.

The BattleTech launcher (1.5.0 or later) can install, set up and start the game too.

## Not yet played or heard by a person

Nobody has gone through these yet. Automated tests and recorded runs check parts of them:

- The whole story, from start to end, and every kind of contract with every Mech.
- Moving into the BattleTech folder: the Setup's move of an old default install, the first start's move of the
  original game's files, and the Mac app's move. Each was tested on stand-in copies, not yet on a player's computer.
- Your DOS saves coming across. The three saves in the 1989 copy this project knows come across byte for byte and
  load, in the tests.
- The Linux package, which is built and smoke-tested automatically.
- The Intel half of the Mac package. Its setup checks, a first start on each edition and one recorded battle passed under
  Rosetta, not on a real Intel Mac.
- Real game controllers: only simulated ones have been tested.
- The window on a real screen, on Windows, Linux or a Mac: resized, maximised or in full screen. Its drawing and its
  mouse were tested at many sizes, with hidden windows or none.
- A real reset or loss of a graphics device. The tests send what SDL would say, and refuse to draw.
- The message box that says why a start was refused: its text was checked, the box was not seen.
- Setting the game up on the launcher's screens.
- The menu over the game on a real screen, and its keys on real keyboards. It was tested on hidden windows, with its keys
  sent by the tests.
- Updating from the menu with a real release. The same updater has been tried on Windows (zip and installer) and on a
  Mac with Inception Rebuild's releases; on Linux it has not yet been tried with a real release.

Please report anything that looks or sounds wrong.

## Known differences from the original

- Combat doesn't run at the old PC's own speed but at a fixed one, which the - and + keys change.
- The graphics are the EGA version's. CGA and Tandy graphics aren't there, nor the AdLib, MT-32 and Tandy sound.
- The music's instruments are the soundfont's, chosen to be near the MT-32 version's.
- The game saves into your personal folder, not into its own folder as the original did. Your DOS saves are copied
  across (above).

## Known limits

- A battle that needs a file that is damaged in your copy stops with a message naming the file. The setup names the one
  damaged file this project knows of, and it can be set up again from a good copy.
- Only the two editions above play.
