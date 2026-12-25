# Building a package

Nothing publishes from this repository: there is no release workflow, and a
release (a preview included) is made only when the project decides to. The
workflows build and check packages; a person publishes them.

## The workflows

- `linux.yml` builds the Linux package on every push to main, and by hand.
  It runs the packaging unit tests first.
- `windows.yml` builds the Windows package by hand only (Windows runners
  cost twice as much). Run it before a milestone.
- `build.yml` builds the headless Windows configuration, by hand only.

Each package workflow uploads its archive as a workflow artifact
(`release-linux`, `release-windows`); none creates a tag or a release.

Windows uses MSVC x64 on Windows Server 2022. Linux uses GCC on Ubuntu 24.04
x86-64; what it builds needs glibc 2.38 and GCC 13's libstdc++, by the symbol
versions in the files, so it is a check only: a release's Linux packages are
built in the Ubuntu 22.04 base ("The Linux release's system"). SDL 3.4.12 is pinned by commit (`f87239e71e42`), as Inception's: 3.2.0's
controller scan made a Linux start take minutes where /sys is slow (WSL: about 3 minutes to the
game, 2 s with SDL's HIDAPI and udev scans turned off; 1.4.0's smoke ran with them off). CMake
3.31.6 is pinned for the older dependency build scripts. SDL is
bundled as a shared library. Windows also bundles the MSVC CRT.
Linux requires compatible system C/C++ runtime, desktop and audio libraries.

## What a package holds

`tools/build_package.py` builds the program and stages:
- the program, `mw1r` (`mw1r.exe`; `Contents/MacOS/mw1r` in the Mac app;
  `usr/bin/mw1r` in the AppImage), and its shared libraries. The build's
  target and file stay `mechwarrior`, which the tools and traces run; the
  package names it;
- `data/`: our rules (`data/rules`) and screen layout (`data/ui`), which the
  game reads beside the program; packaging refuses a tree without them;
- `MechWarrior.ini`, `LICENSE`, a `README.txt` and the licence notices.

No original game files, saves or story files are packaged.
On the first run the game reads the player's copy's programs once (MW_MAIN.EXE,
BTECH.EXE and MW_EGA.EXE, in a revision `SUPPORTED_VERSIONS.md` lists) and
writes a `story/` folder into the save directory; from then on it plays from
`story/`, `data/` and the game's resource files, and never opens a program
(`docs/phase2/PLAN.md` section 9).

## Starting without a game folder

An installed copy is started with no arguments (a shortcut, a double-click).
It plays from the `game_folder` line of the player's own `MechWarrior.ini`
while that folder is still the game, else from the copy in the game's folder
(`install/` beside the program: see below), else from the player's own copy
(`install/` in the save directory). With none, re-kit's setup
screen opens first (`src/SDL/SDLSetup.cpp`, `src/Setup`), in the rebuild's
theme (`data/setup`). On a first start (nothing chosen yet) its own search
looks on the computer and sets a copy it finds up at once; after a chosen
folder went missing, the copy found is offered first. FIND THE GAME looks on
the computer, then asks; the
player picks their copy of MechWarrior (its `BTECH.EXE` or `MW_MAIN.EXE`, its
folder through one of its files, or the archive it came in, such as a .zip);
"Use these game files?" copies it into the game's folder's `install/`, or
with CHANGE FOLDER into a folder of the game's own (marked `game=mw1r`). The
game's folder is where a release's program is (re-kit's
`game_location`, its DESIGN.md "Where a game lives"): the Setup's folder, a
zip's or tarball's folder holding only the package's files (its
`rebuild-files.sha256`), an AppImage's folder in the BattleTech family folder,
or the folder the dmg's app was put in alone. Once a copy is set up there the
folder is marked `game=mw1r`, and the family folder is recorded when it
already sits in one. A build that is no release, or a folder holding other
files, uses `install/` in the save directory instead; the log says which and
why. A Mac app started from directly in an Applications folder first moves
into `<family folder>/MechWarrior 1 Rebuild/` and starts again from there.
A copy an earlier release set up in the save directory's `install/` (its
`mechwarrior-install.txt`) moves once into the game's folder's `install/` on
the first start that has one, while it is the copy in use; `game_folder` is
pointed at it. A player's own copy, or a folder that is already there, stays
where it is. The save directory itself moved first, out of an older
`MicroProse/` folder. The original, folder or archive, is only read. A copy needs `MW_MAIN.EXE` until
the story is imported. The log (`mechwarrior.log`) and F12 captures go beside
the saves. With a game folder on the command line nothing changes. A hidden
run never opens the screen, except a check's (`REKIT_SETUP_FRAMES`, driven by
the kit's `REKIT_SETUP_*` hooks, still with no picker).

The launcher asks the program through the kit's contract:
`mw1r --status` prints one JSON line (game `mech1`; files `ready`,
`missing` or `incomplete`; `story import` pending until done), exits 0 and
writes nothing; `mw1r --setup` sets the game up and exits 0 ready,
1 cancelled or 2 failed (the reason as `{"error": ...}` on stdout).
`tests/status_setup_test.py` checks both on the built program.

### The setup served to the launcher

`mw1r --setup` followed by `--describe`, `--search`, `--look <pick>`,
`--install <pick> [--folder <dir>]` or `--shared [--folder <dir>]` is the
setup for the launcher's own screens (the kit's `rekit/sdl/setup_serve.h`;
`--status` says `"setup": 2`, the 2 for `--shared`).
It opens no window and no picker. It answers on stdout with JSON lines and
nothing else, the last one with `done`, and exits 0 (ready), 1 (cancelled) or
2 (failed). `MwSetupServe` (`src/SDL/SDLSetup.cpp`) answers with the setup
screen's recipe, so what is found, the words for it, the sentence for a pick
that can't be used, the file check's short note and the install are the
screen's.

- The folder a served install went to is remembered in `MechWarrior.ini`, as
  after the screen. So is a looked-at copy that is in place already.
- `--search` passes over the copy in use and the player's own install. It
  answers the player's own when that is ready and the copy in use isn't.
- `--folder` names the game's own folder: the kit marks it, refuses one that
  holds other things or is another game's, and installs to its `install`.
- `--shared` copies another family game's install of the catalog's 1989
  download (the MW1 Remake's, say) instead of the launcher downloading it
  again: each file is checked against `src/Setup/SourceFiles1989.h` and the
  copy is remembered as after an install. With none to copy from it answers
  "no other game holds these original files", exit 2, and the launcher
  downloads as before.
- A `cancel` line on stdin stops a look or an install at its next progress
  step. What was copied is removed; a folder named with `--folder` keeps the
  kit's mark. A launcher that closes the pipe stops nothing.
- Wrong arguments get one `done` line saying what is wrong, and exit 2. Any
  other `--` word after `--setup` (a later launcher's, or one of the kit's this
  game doesn't answer) gets one `done` line, "not a setup this game answers",
  and exit 2: it never starts the game or the screen and writes nothing. The
  kit decides what is a verb (`rekit::sdl::serves_setup`): `--then-play` and
  the launcher's start options (`--write-dir`, `--hidden`, `--windowed` and the
  like) are not, and as this game has no start options they get the usage and
  exit 2. Anything else after `--setup` is the usage and exit 2 too. So is an ask with a
  test's hook (`MECHWARRIOR_SETUP_PICK`, `REKIT_SETUP_GO`) set and
  `MECHWARRIOR_SAVE_DIRECTORY` not: one line, exit 2.
- What a look or an install says besides its answer (the file check's line)
  goes to `setup.log` in the save directory, anew each time.
- One install at a time into a folder: `install.lock` beside it is locked
  while the copy is made, and removed after. A second one is refused. A game
  that is playing from the folder isn't asked.
- No program record is written.

`tools/package/served_setup.py` asks a built or packaged program through
pipes, as the launcher does, with a video driver that doesn't exist.
`status_setup` and every package's smoke test run it. Without the game's
folder, the parts that need a copy are skipped and named.

The save directory is `MECHWARRIOR_SAVE_DIRECTORY`, or SDL's per-user folder:
`%APPDATA%\BattleTech\MechWarrior 1 Rebuild` on Windows,
`~/Library/Application Support/BattleTech/MechWarrior 1 Rebuild` on macOS and
`~/.local/share/BattleTech/MechWarrior 1 Rebuild` on Linux (or under
`$XDG_DATA_HOME`): the family's folder, re-kit's `rekit::kFamilyOrg`.
Nothing is written into the install folder. Each start settles it in this
order (`setup::settle_user_folder`):

1. The BattleTech folder has something in it: used as it is.
2. Else a test version's `MicroProse/MechWarrior 1 Rebuild` has: renamed
   across once (`rekit::move_once`, never a copy), and `MicroProse` removed
   only if that leaves it empty. If the rename fails (another drive, a file in
   use), that start uses the MicroProse folder and the next start tries again.
3. Else the previews' `BattleTechReverse/MechWarrior` is copied in once (a
   marker file; nothing overwritten, the old folder left as it was).

Packages link libarchive, zlib and liblzma statically, built from pinned
sources: `tools/deps/build_archive.sh mac|linux` (into `build-deps/`) and
`tools/windows/build_deps_archive.cmd` (into `deps\archive`, clang-cl).

The music soundfont is cut from FluidR3 GM at build time. Its pinned source
is fetched once per machine, beside the libarchive step:
`tools/deps/fetch_soundfont.sh` (Windows: `python tools\soundfont\subset.py
fetch`), into `build-deps/soundfont`, or `MW1O_SOUNDFONT_SOURCE` names a copy.
Configure refuses without it; the build never downloads. A package without
the subset hashing as `data/music/soundfont_subset.sha256` pins, or without
its `COPYING` and `README`, is refused.

## Names and installers

A release is tagged `mw1r-vX.Y.Z`, only when the project decides to; the
label below is that tag (or any other name for a test build: a name with
`-test` in it, so it is never taken for a release). The label is the program's
version too (`MECHWARRIOR_VERSION`, the `version` `--status` reports), a
release tag's number alone (`mw1r-v1.0.0` reports `1.0.0`); the Mac app's
Info.plist and the Windows Setup show the same. Packaging with a
release's label is refused unless the tree is a git checkout at that tag with
nothing changed, added or missing (ignored files don't count). A release's
files are named `Mech1-v<X.Y.Z>-<platform>` and `Mech1-Setup-v<X.Y.Z>.exe`
(any other label's `Mech1-<label>-...`; the kit's DESIGN.md, Release file
names):

| Platform | Made on | Files |
|---|---|---|
| Windows x64 | Windows, MSVC | `Mech1-v<X.Y.Z>-win64.zip`, and with `--installer` `Mech1-Setup-v<X.Y.Z>.exe` (Inno Setup) |
| macOS | a Mac | `Mech1-v<X.Y.Z>-mac.dmg` and its flat old-name image (below) (`MechWarrior 1 Rebuild.app`; a release's signed with a Developer ID and notarized, a check build's ad hoc), universal (x86_64 and arm64), macOS 12 and later |
| Linux x86-64 | Linux or WSL | `Mech1-v<X.Y.Z>-linux-x86_64.tar.gz`, and with `--installer` `Mech1-v<X.Y.Z>-x86_64.AppImage` |

**Old names (2026-11-28).** Every release up to 1.1.2 was
`MW1-Rebuild-mw1r-v<X.Y.Z>-<platform>` (`-win64.zip`, `-Setup.exe`, `-mac.dmg`,
`-x86_64.AppImage`, `-linux-x86_64.tar.gz`), and each of those copies asks its
update for that exact name. So every release also carries its files under the
old names: `tools/package/old_names.py <folder>` makes byte copies before
`sums.py`, and `old_names.py --check <folder>` after it fails unless every new
name has its old one, both in `SHA256SUMS`. The Mac's is no byte copy: a
released copy's update takes only an .app at the image's root, so
`build_package.py` makes `MW1-Rebuild-<label>-mac.dmg` as its own flat image of
the same signed app, notarized too. The signed catalog's `mw1r` entry gives
the new names in `files` (`assets` keeps the old ones, which launchers up to
2.2.0 read). A row of `old_names.py`'s list goes when the download counts show
its old name is no longer fetched.

    python tools/build_package.py --sdl SDL_SOURCE --label LABEL [--game GAME] [--installer] [--appimage-tools DIR]

- **Windows**: the program is linked as a GUI program
  (`MECHWARRIOR_WINDOWS_GUI`), so no console window opens, with its icon
  (`tools/package/mechwarrior.ico`). `--installer` runs Inno Setup's `iscc`
  (on the PATH, scoop's `extras/inno-setup`, or Program Files) on
  `tools/package/installer.iss`. Setup installs for this user by default
  into the BattleTech family folder (`%LOCALAPPDATA%\Programs\BattleTech\
  MechWarrior 1 Rebuild`, or where `battletech-root.txt` records the other
  games), or for every user into `%ProgramFiles%\BattleTech` when asked, with
  Start-menu and desktop shortcuts and an uninstaller that leaves the save
  directory and the game files it set up (`install\`, removed only when the
  player says so). Its AppId is this project's own and stays the same every
  version, so a new Setup upgrades in place: a folder the player chose stays,
  an earlier version's default (`Program Files\MechWarrior 1 Rebuild`) moves
  into the family folder and its old files go (by its `rebuild-files.sha256`;
  1.0.0 to 1.0.2 had none, so by the names this version and they shipped),
  and a silent run with no `/DIR` (an earlier version's in-game update) stays
  where it is. The [Code] is the one the three games' Setups share, these
  names changed. After the new files it deletes what earlier previews and
  test versions left there and no version ships now, by exact name; a player who
  installs into a folder holding another program's file of such a name would
  lose that file.
  **A Setup stopped part way.** Windows shutting down ends a Setup where it
  is, and nothing is taken back. So:
  - `mw1r.exe` is the last file written. Until then the old game is there,
    with some of the new version's files beside it, and updates again.
  - Nothing is removed before that, and `data` and `licenses` are never
    emptied: a player's file may be in them. **A file a version no longer
    ships must be added, by its exact name, to `RemoveEarlierFiles`** in
    `installer.iss`. Every release from 1.0.0 to 1.4.1 was compared: the
    setup's old font (until 1.1.1) is on it, with what the previews and test
    versions left.
  - The next Setup, and the uninstaller, remove the half-written files
    (`is-*.tmp`) a stopped one left in the program's own folders, never in
    `install`. The next Setup also removes a stopped first install's
    uninstaller, which has an empty list and can't run.
  - The folder gets the game's mark before the first file, once the Setup's
    own check has passed it, so a first install that was stopped can be
    finished. The mark only names the game; a copy counts as installed by its
    program. A Setup that fails and takes its files back takes the mark too.
  - `MechWarrior.ini` beside the program holds the release's defaults and is
    replaced by every update; the player's own is the one in the save
    directory.
  - re-kit's `tools/windows/stopped_setup_cases.ps1` stops a stand-in Setup
    after its first, middle, last but one and last file and checks all of
    this, with the Setup before it as the break.

  **Uninstalling** removes what the packages brought and keeps a player's
  file, with its folder:
  - Nothing is deleted whole. Inno removes the files the last Setup installed,
    `[Code]` the ones earlier versions had (`RemoveEarlierFiles`) and the
    folders of ours left empty. A shortcut that gets another name must be
    removed there by its old one.
  - `UninstallLogMode=overwrite` must stay: Inno would otherwise add an
    update's list to the one before, and every list until BT-219 deletes
    `data` whole.
  - With a player's file left in the folder its mark stays too, so the next
    Setup takes the folder again.
  - The game files in `install` are removed only when the player says so.
    An `install` that is a link to another place stays: `[Code]` removes only an
    empty folder, and Inno (`uninsneveruninstall`) none.
- **macOS**: the libraries go to `Contents/Frameworks` named `@rpath`, `data/`
  and `MechWarrior.ini` to `Contents/Resources` (SDL's base path); the
  libraries, the program and the app are signed with
  `tools/package/mechwarrior.entitlements` (no exceptions to the hardened
  runtime) and checked with `codesign --verify --deep --strict`, before the
  smoke test, so what is started is what ships. The dmg holds the game's
  folder, `MechWarrior 1 Rebuild/` with only the app in it, a link to
  Applications and the read-me: the folder dragged to Applications is the
  game's folder, where its game files go (`install/`, beside the app). The
  old-name image (`MW1-Rebuild-<label>-mac.dmg`, Old names) is flat, the app at
  its top: released copies' updates take only an app there, and kit 5f8c7b9's
  takes either.
  - Without a signing identity (a check build, CI), everything is signed ad
    hoc and the first start needs right-click, Open.
  - With one, re-kit's `tools/macos/sign_notarize.sh` signs instead
    (`sign_app`): a Developer ID, the hardened runtime and a timestamp. It
    then signs the dmg, notarizes it, and staples the ticket to the dmg and
    the app (`notarize_dmg`), and the `.sha256` is written after that. Who
    signs comes only from the environment, set on the command itself and
    never written down: `RE_SIGN_IDENTITY` (the keychain's Developer ID
    Application identity, by its SHA-1) and `RE_NOTARY_PROFILE` (a
    `notarytool` keychain profile). The kit's `check` runs first, so a build
    that couldn't be notarized stops before anything is built.
- **Linux**: `--appimage-tools DIR` names the folder with
  `linuxdeploy-x86_64.AppImage`, `appimagetool-x86_64.AppImage` and
  `runtime-x86_64`, which `tools/deps/get_appimage_tools.sh DIR` fetches; each
  is refused unless it has the hash pinned there. The
  AppImage holds `usr/bin/mw1r` with `data/` and `MechWarrior.ini`
  beside it, and the notices in `usr/share/doc/mw1r`, the AppImage runtime's
  (`tools/package/appimage-runtime`) among them. Packaging unpacks it with
  `--appimage-extract` and starts the program from the unpacked folder, as the
  launcher does.

For the BattleTech launcher, a program built with a release's tag
(`MECHWARRIOR_RELEASE_TAG`, which packaging sets from the label) holds
`MW3-PROGRAM-VERSION:<tag>` in its file, and each start with a player at it
writes `rebuild-program.txt` (game, program, version) into the player's folder,
so the launcher finds a copy installed without it. Any other label's program
holds no such string and writes nothing; packaging refuses a program whose
stamp is not its label's.

Every installer's contents pass `tools/package/check_paths.py`: no local path
or user name in any file, and no file of the game, by name. Each file gets a `.sha256` beside it; for a release,
`python3 -I tools/package/sums.py <folder>` writes one `SHA256SUMS` over all
the platforms' files.

## The smoke test

Packaging ends by extracting the archive and starting the program from it:
- with `--help` it must print its usage (a start with no arguments asks for
  the game folder);
- with a game folder (`--game DIR`, or `MW1O_GAME`), it also runs the first
  run headless from an empty save directory and must import the story and
  reach the game's first input wait before it is stopped. The game folder is
  only read and is never packaged. CI has no game folder, so this half runs
  only where one is given.

On a Mac these runs start a temporary copy of the app
(`tools/package/background_app.py`): a program inside an app comes up in the
foreground, whatever the hidden run's settings say, so the copy's Info.plist
says `LSBackgroundOnly`, and it is signed ad hoc again. The app's own signature
is checked first, and the app is only read. For a run by hand, make the copy and
start its program; `x86_64` after the folder makes it the Intel half alone,
which Rosetta runs on an Apple silicon Mac:

    python3 -I tools/package/background_app.py "MechWarrior 1 Rebuild.app" FOLDER [x86_64]

To run the same checks on a package already extracted (on any platform with a
game folder):

    python3 tools/build_package.py --smoke DIR/MechWarrior-LABEL-PLATFORM --game "$GAME"

On a Mac, `--smoke "MechWarrior 1 Rebuild.app" --arch x86_64` runs the Intel half.

The packaging unit tests (no build, no game files):

    python -m unittest discover -s tools -p 'test_build_package.py' -v

## The Linux release's system

A program asks for the glibc and the C++ library it was built with, or newer: one built on Ubuntu 24.04 doesn't start
on Ubuntu 22.04 or Debian 12. So the Linux packages of a release are built in the setup kit's Ubuntu 22.04 base, a
system in a folder (re-kit's `tools/linux/build_base.sh` and `docs/linux-base.md`, from its commit e086c05; a
checkout of the kit's own until `extern/re-kit` is pinned that far):

    BASE="<kit>/tools/linux/build_base.sh <folder> --show DIR --show SDL --show GAME"
    <kit>/tools/linux/build_base.sh <folder> make <folder for its packages>      # once
    $BASE run tools/deps/build_archive.sh linux                                  # here too: not one built on 24.04
    $BASE run python3 -I tools/build_package.py --sdl SDL --label mw1r-vX.Y.Z --game GAME --installer --appimage-tools DIR
    <kit>/tools/linux/build_base.sh <folder> check <the AppImage, unpacked>      # nothing newer than the base's glibc

`check` doesn't say that a package starts. **Before a release, start the AppImage itself, not its unpacked folder,**
hidden on clean copies of Ubuntu 22.04, Debian 12 and Ubuntu 24.04, not in the base, which has every library.

The copies need a screen of their own (Xvfb, `SDL_VIDEO_DRIVER=x11`). A battle, with `tools/trace/scripts/combat_cockpit.keys`
(its comments taken out) as `CTL/feed.txt` (docs/DEBUG_INPUT.md):

    SDL_AUDIO_DRIVER=dummy RE_KIT_TEST=1 MECHWARRIOR_SAVE_DIRECTORY=SAVES MECHWARRIOR_DEBUG_CONTROL_DIRECTORY=CTL \
      MECHWARRIOR_DEBUG_BIOS_TICKS=0 MECHWARRIOR_DEBUG_VIRTUAL_CLOCK=1 <the AppImage> GAME CAPTURES

`CTL/status.json`'s `feed` must say done with no error; the program goes on until it is stopped.

## Making a release

By hand, when the project owner has cleared it and not before. The gate
(`phase5/GATE_PLAN.md`) is run on the candidate, one commit of main, before
any of this. What fails a step stops the release.

1. Choose the version, `mw1r-vX.Y.Z`, and the commit. Finish its notes,
   `release-notes/mw1r-vX.Y.Z.md`, on main, with every line marked CHECK in
   them confirmed or taken out. In `README.md`, the status
   line and the launcher's sentence say what is true then. Copy `DEPLOY.md` if the family's has changed. The project owner reads the notes
   and the README. If main moved, the steps of the gate it can affect run again.
2. Tag that commit on each building machine, locally: `git tag mw1r-vX.Y.Z`.
   Nothing is pushed yet. Packaging refuses this label in any other tree.
3. Build the packages from the tag, each in a clean checkout with its
   submodules and with the game given, so the smoke test does its first run:

       # macOS, RE_SIGN_IDENTITY and RE_NOTARY_PROFILE set on this command alone
       tools/deps/build_archive.sh mac
       python3 -I tools/build_package.py --sdl SDL --label mw1r-vX.Y.Z --game GAME
       # Linux (or WSL), each line in the Ubuntu 22.04 base ("The Linux release's system")
       tools/deps/build_archive.sh linux
       tools/deps/get_appimage_tools.sh DIR
       python3 -I tools/build_package.py --sdl SDL --label mw1r-vX.Y.Z --game GAME --installer --appimage-tools DIR
       # Windows
       tools\windows\build_deps_archive.cmd
       python -I tools\build_package.py --sdl SDL --label mw1r-vX.Y.Z --game GAME --installer

   SDL is the pinned commit (`.github/workflows/linux.yml` names it). Visual
   Studio's `cmake` must be the first on Windows' PATH. Each run must end with
   its smoke test, the first run (also with a copy found on the computer,
   set up at once) and the served setup passed, none skipped.
   The dmg must also pass `spctl -a -vv -t install` and
   `xcrun stapler validate`.
4. Put the six packages in one empty folder (`Mech1-v<X.Y.Z>-win64.zip`,
   `Mech1-Setup-v<X.Y.Z>.exe`, `Mech1-v<X.Y.Z>-mac.dmg`, the flat
   `MW1-Rebuild-mw1r-v<X.Y.Z>-mac.dmg`, `Mech1-v<X.Y.Z>-x86_64.AppImage` and
   `Mech1-v<X.Y.Z>-linux-x86_64.tar.gz`), check each against its `.sha256`,
   then make the old names' copies, write the one list and check both names:

       python3 -I tools/package/old_names.py FOLDER
       python3 -I tools/package/sums.py FOLDER
       python3 -I tools/package/old_names.py --check FOLDER

5. Check each package by hand on its system ("Before calling a package
   validated", below), from the file that will be uploaded. `Setup.exe` is the
   exception: it isn't run before the release. It carries the AppId every
   version shares, so where a copy of the game is installed it would replace
   that copy, and its uninstaller would remove it. Its twin is run instead: the
   same packaged folder and label, compiled from a copy of `installer.iss` with
   a test AppId and a test name (so its folder and shortcuts are its own too).
   The twin is installed into its own folder, its files compared with the
   packaged folder's, the smoke test run on it with both copies of the game,
   and it is uninstalled; a copy that was installed before must be unchanged.
   What this leaves unproved is the release file itself, beyond its hash.
6. Push the tag: `git push origin mw1r-vX.Y.Z`.
7. Publish, with the notes as the text:

       gh release create mw1r-vX.Y.Z --verify-tag --title "MechWarrior 1 Rebuild X.Y.Z" \
         --notes-file NOTES <the ten files: each package under both names> SHA256SUMS

   Not a draft and not a prerelease: the launcher takes only a published, full
   release, and installs nothing without the package's line in `SHA256SUMS`.
8. Download every asset again from the release, and check it against
   `SHA256SUMS`.
9. On a clean games folder, the launcher's INSTALL must take the game, set it
   up and start it; with an older copy there, UPDATE must.

## Before calling a package validated

The smoke test establishes loading, the first-run import and startup only.
Before a package goes to anyone, check by hand on each platform: SDL
initialisation, the campaign, a combat and its return, input and audio.
What was checked on each platform for the last release, and what nobody has
played yet, is in [RUNTIME_STATUS.md](RUNTIME_STATUS.md).
