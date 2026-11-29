"""Build and smoke-test a redistributable runtime, without original game data.

    build_package.py --sdl SDL_SOURCE --label LABEL [--game GAME_DIR] [--setup-appid GUID]
    build_package.py --smoke EXTRACTED_PACKAGE_DIR [--game GAME_DIR] [--arch x86_64]

The package holds the program, its libraries, our data/ (rules and screen
layout, which play reads beside the program, and the music soundfont the
build cuts), the configuration and the notices; never the original game's files. The smoke test starts the
extracted archive: with --help it must print its usage, and it must answer the
launcher's asks about the setup (package/served_setup.py). With a game
folder (--game, or MW1O_GAME) it also runs the first run headless from a
scratch save directory and must import the story and reach the game's first
input wait (the debug control's status.json) before it is stopped. --smoke
runs the same checks on a package already extracted. --setup-appid builds a
test package whose program and Setup both carry a stand-in AppId (and the Setup
stand-in names: its title, shortcuts and family record), so it can be
installed and its Setup's path tried beside a real install; never a release's.
"""
import argparse
import contextlib
import hashlib
import json
import os
from pathlib import Path
import plistlib
import re
import shutil
import signal
import struct
import subprocess
import sys
import tarfile
import tempfile
import time
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parent / "package"))
import background_app  # noqa: E402
import served_setup  # noqa: E402

# Our data beside the program: each folder must hold JSON files.
DATA_FOLDERS = ("data/rules", "data/ui")
FIRST_RUN_SECONDS = 120


def stage_data(root, stage):
    """Copies root/data into the package, refusing a tree without the rules or the layout."""
    for folder in DATA_FOLDERS:
        if not list((root / folder).glob("*.json")):
            raise RuntimeError(f"Missing game data: {folder}/*.json")
    shutil.copytree(root / "data", stage / "data")


def resources_of(executable):
    """Where the program finds data/ and MechWarrior.ini: beside it, or a Mac app's Contents/Resources."""
    if executable.parent.name == "MacOS" and executable.parent.parent.name == "Contents":
        return executable.parent.parent / "Resources"
    return executable.parent


def check_usage(executable):
    # --help, not a bare start: without a game folder an installed copy opens the setup.
    result = subprocess.run([str(executable), "--help"], cwd=executable.parent, capture_output=True, text=True, timeout=30)
    if result.returncode != 0 or f"Usage: {PROGRAM}" not in result.stdout:
        raise RuntimeError(f"Packaged executable failed to load: {result.returncode}\n{result.stdout}\n{result.stderr}")


def check_first_run(executable, game, timeout=FIRST_RUN_SECONDS):
    """Starts the package on `game` with an empty save directory: it must import
    the story (story/import.json) and reach its first input wait (status.json)."""
    home = resources_of(executable)
    for folder in DATA_FOLDERS:
        if not list((home / folder).glob("*.json")):
            raise RuntimeError(f"The package has no {folder}")
    with tempfile.TemporaryDirectory(prefix="mw1-first-run-") as scratch:
        scratch = Path(scratch)
        saves, control, captures = (scratch / d for d in ("saves", "control", "captures"))
        for d in (saves, control, captures):
            d.mkdir()
        headless = ({"MW1O_HIDDEN": "1", "SDL_MAC_BACKGROUND_APP": "1"} if sys.platform == "darwin"
                    else {"SDL_VIDEO_DRIVER": "offscreen"})  # a background app on macOS: never activated
        env = dict(os.environ, **headless, SDL_AUDIO_DRIVER="dummy", RE_KIT_TEST="1",
                   MECHWARRIOR_SAVE_DIRECTORY=str(saves), MECHWARRIOR_DEBUG_CONTROL_DIRECTORY=str(control))
        log_path = scratch / "run.log"
        with open(log_path, "wb") as log:
            game_process = subprocess.Popen([str(executable), str(Path(game).resolve()), str(captures)],
                                            cwd=executable.parent, env=env, stdout=log, stderr=subprocess.STDOUT)
            reached = False
            deadline = time.monotonic() + timeout
            try:
                while time.monotonic() < deadline and game_process.poll() is None:
                    try:
                        json.loads((control / "status.json").read_text(encoding="latin-1"))
                        reached = (saves / "story" / "import.json").is_file()
                    except (OSError, ValueError):
                        pass
                    if reached:
                        break
                    time.sleep(0.1)
            finally:
                if game_process.poll() is None:
                    if os.name == "nt":
                        game_process.terminate()
                    else:
                        game_process.send_signal(signal.SIGTERM)
                    try:
                        game_process.wait(10)
                    except subprocess.TimeoutExpired:
                        game_process.kill()
                        game_process.wait()
        if not reached:
            tail = log_path.read_text(encoding="latin-1", errors="replace").splitlines()[-10:]
            what = "exited with code {}".format(game_process.returncode) if game_process.returncode not in (None, -signal.SIGTERM) else "timed out"
            raise RuntimeError("Packaged first run did not import the story and reach the game ("
                               + what + "):\n" + "\n".join(tail))
    print(f"First run from the package: story imported, the game reached its first input wait")


def check_found_first_run(executable, game, timeout=FIRST_RUN_SECONDS, release=False):
    """A first start with a copy already on this computer and no click: the setup's own first-start search finds it and
    sets it up at once ("start: a copy found at"), with no confirm, and the game imports the story and reaches its
    first input wait. The copy is in a stand-in home's MechWarrior folder (HOME); on Windows, whose search has no home
    folder, beside a copy of the program's folder. The search names it on every system ("start: a copy found at": on
    Windows up to 1.2.0 a library's write to stderr's handle could write over that line in the log, now one appending
    handle, src/Support/LogStreams.cpp). (mw1r 1.1.2 and before searched first themselves and showed the find
    with INSTALL to press.) It is set up in the player's folder's install/, or with `release` (a release's program in a
    folder holding only its package: package_place) in the game's folder's install/, which is then marked this game's,
    and nothing is set up in the player's folder."""
    with tempfile.TemporaryDirectory(prefix="mw1-found-") as scratch:
        scratch = Path(scratch)
        saves, control, home = scratch / "saves", scratch / "control", scratch / "home"
        for d in (saves, control, home):
            d.mkdir()
        headless = ({"MW1O_HIDDEN": "1", "SDL_MAC_BACKGROUND_APP": "1"} if sys.platform == "darwin"
                    else {"SDL_VIDEO_DRIVER": "offscreen"})
        env = dict(os.environ, **headless, SDL_AUDIO_DRIVER="dummy", RE_KIT_TEST="1", REKIT_SETUP_FRAMES="200000",
                   MECHWARRIOR_SAVE_DIRECTORY=str(saves), MECHWARRIOR_DEBUG_CONTROL_DIRECTORY=str(control))
        env.pop("MECHWARRIOR_SETUP_PICK", None)
        program = Path(executable)
        if sys.platform == "win32":
            copy = scratch / "MechWarrior"
            program = scratch / "package" / program.name
            shutil.copytree(Path(executable).parent, program.parent)
        else:
            copy = home / "MechWarrior"
            env.update(HOME=str(home), CFFIXED_USER_HOME=str(home), XDG_DATA_HOME=str(home / "share"))
        shutil.copytree(game, copy)
        log_path = scratch / "run.log"
        reached = False
        with open(log_path, "wb") as log:
            game_process = subprocess.Popen([str(program)], cwd=scratch, env=env, stdout=log, stderr=subprocess.STDOUT)
            deadline = time.monotonic() + timeout
            try:
                while time.monotonic() < deadline and game_process.poll() is None:
                    try:
                        json.loads((control / "status.json").read_text(encoding="latin-1"))
                        reached = (saves / "story" / "import.json").is_file()
                    except (OSError, ValueError):
                        pass
                    if reached:
                        break
                    time.sleep(0.1)
            finally:
                if game_process.poll() is None:
                    if os.name == "nt":
                        game_process.terminate()
                    else:
                        game_process.send_signal(signal.SIGTERM)
                    try:
                        game_process.wait(10)
                    except subprocess.TimeoutExpired:
                        game_process.kill()
                        game_process.wait()
        said = log_path.read_text(encoding="latin-1", errors="replace")
        for extra in (saves / "mechwarrior.log",):
            if extra.is_file():
                said += extra.read_text(encoding="latin-1", errors="replace")
        prefix = "setup: start: a copy found at "
        at = [line[len(prefix):].strip() for line in said.splitlines() if line.startswith(prefix)]
        found_it = bool(at) and Path(at[0]).resolve() == copy.resolve()
        confirm = "setup: screen confirm" in said
        place = package_place(program) if release else None
        if release and place is None:
            raise RuntimeError(f"Packaged first run with a copy found: {program} is in no folder of its package's own")
        where = place / "install" if release else saves / "install"
        set_up = (where / "BTECH.EXE").is_file()
        named = copied_from(where)
        marked = not release or marked_game_folder(place)
        player_left = not release or not (saves / "install").exists()
        if not reached or not found_it or confirm or not set_up or not marked or not player_left:
            raise RuntimeError(f"Packaged first run with a copy found: reached the game {reached}, found line "
                               f"{at[0] if at else None}, the install's record names {named}, confirm shown {confirm}, set up in {where} {set_up}, "
                               f"the game's folder marked {marked}, nothing in the player's install/ {player_left}:\n" +
                               "\n".join(said.splitlines()[-15:]))
    print("First run from the package with a copy on this computer: found and set up at once (no confirm)" +
          (", in the game's folder's install/, the folder marked this game's, nothing in the player's folder's" if release
           else "") + ", story imported, the game reached its first input wait")


def copied_from(install):
    """The copy the install's record (kInstallMarker, "Copied from <folder> by the setup") names, or None."""
    try:
        text = (Path(install) / INSTALL_MARKER).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None
    match = re.match(r"Copied from (.+?)[\\/]? by the setup", text)
    return Path(match.group(1)) if match else None


def check_served_setup(executable, game):
    """The setup as the launcher asks for it (tools/package/served_setup.py). Without the game the parts that need a
    copy are skipped, and said to be."""
    with tempfile.TemporaryDirectory(prefix="mw1-served-") as scratch:
        done, skipped = 0, []
        for passed, what in served_setup.checks(executable, os.environ, Path(scratch), game):
            if passed is None:
                skipped.append(what)
            elif not passed:
                raise RuntimeError("The packaged program's served setup: " + what)
            else:
                done += 1
    print(f"Served setup from the package: {done} checks passed, " + (f"{len(skipped)} PARTS SKIPPED (no game given):" if skipped else "none skipped"))
    for what in skipped:
        print("  skipped: " + what)


def cdhash(bundle):
    """The code directory hash codesign reports for a signed bundle or binary."""
    said = subprocess.run(["codesign", "-dvvv", str(bundle)], capture_output=True, text=True).stderr
    found = re.search(r"(?m)^CDHash=([0-9a-f]+)$", said)
    return found.group(1) if found else None


def check_own_signature(executable, architecture=None):
    """A Mac app's own program, as signed, loads its libraries and answers --status, hidden. A release's signature has
    the hardened runtime, which the background copy can't keep (background_app.py), so this starts the app as signed:
    an unlaunched ditto copy of it, with the same code directory hash. The built app itself is never started: once its
    code is notarized, macOS protects a launched bundle and the staple that follows can't be written (Error 73).
    --status opens no window, so the run is no foreground app."""
    app = background_app.app_of(executable)
    with tempfile.TemporaryDirectory(prefix="mw1-own-signature-") as scratch:
        copy = Path(scratch) / "app" / app.name
        copy.parent.mkdir()
        subprocess.run(["ditto", str(app), str(copy)], check=True)
        if cdhash(copy) is None or cdhash(copy) != cdhash(app):
            raise RuntimeError(f"The app's copy for its own start isn't signed as the app is: {cdhash(copy)} vs {cdhash(app)}")
        home = Path(scratch) / "home"
        home.mkdir()
        env = {**os.environ, "HOME": str(home), "MECHWARRIOR_SAVE_DIRECTORY": str(home), "MW1O_HIDDEN": "1",
               "SDL_MAC_BACKGROUND_APP": "1", "SDL_VIDEO_DRIVER": "dummy", "SDL_AUDIO_DRIVER": "dummy", "RE_KIT_TEST": "1"}
        program = copy / Path(executable).relative_to(app)
        args = (["arch", f"-{architecture}"] if architecture else []) + [str(program), "--status"]
        result = subprocess.run(args, env=env, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60)
    if result.returncode != 0:
        raise RuntimeError(f"The app's own program failed to start as signed: {result.returncode}\n{result.stderr[-2000:]}")


STRANGER = "not-the-package.txt"
INSTALL_MARKER = "mechwarrior-install.txt"  # src/Setup/Setup.h kInstallMarker
GAME_FOLDER_MARK = "rebuild-game-folder.txt"  # the kit's rekit::kGameFolderMark
FOLDER_KEY = "mw1r"  # setup::kFolderKey


def release_program(executable):
    """Whether `executable` is a release's program: it holds a release tag's stamp (check_stamp)."""
    return re.search(rb"MW3-PROGRAM-VERSION:mw1r-v\d+\.\d+\.\d+\0", Path(executable).read_bytes()) is not None


def package_place(executable):
    """The folder a release's program takes for the game's own when it holds only the package (the kit's
    game_location, its DESIGN.md "Where a game lives"): a Mac app's folder, or the program's folder when the package's
    record is in it (a zip's, a tarball's, an unpacked AppImage's). None for any other program. The kit judges what the
    folder holds; this names the folder the checks expect it to judge."""
    app = background_app.app_of(executable)
    if app is not None:
        return Path(app).parent
    folder = Path(executable).parent
    return folder if (folder / FILES_RECORD).is_file() else None


def marked_game_folder(folder):
    """`folder` carries this game's mark (the kit's mark_game_folder)."""
    mark = Path(folder) / GAME_FOLDER_MARK
    return mark.is_file() and f"game={FOLDER_KEY}\n" in mark.read_text(encoding="utf-8", errors="replace")


def place_root(place):
    """What a copy of the package's folder `place` must hold for its program to start: the whole AppDir when `place` is
    an unpacked AppImage's usr/bin (its libraries are in usr/lib), else `place` itself."""
    appdir = place.parent.parent
    if place.name == "bin" and place.parent.name == "usr" and os.path.lexists(appdir / "AppRun"):
        return appdir
    return place


@contextlib.contextmanager
def place_copy(executable, place, stranger):
    """The program in a copy of its package's folder `place` (place_root), `place` holding one file that isn't the
    package's when `stranger`: a release's program there sees no game's folder and uses the player's folder's install/,
    as a test build always does."""
    root = place_root(place)
    with tempfile.TemporaryDirectory(prefix="mw1-place-") as scratch:
        to = Path(scratch) / root.name
        shutil.copytree(root, to, symlinks=True)
        if stranger:
            (to / place.relative_to(root) / STRANGER).write_text("Not one of the package's files.\n", encoding="utf-8")
        yield to / Path(executable).relative_to(root)


def same_path(a, b):
    return os.path.normcase(os.path.realpath(str(a))) == os.path.normcase(os.path.realpath(str(b)))


def setup_folder(executable):
    """The program is in a Windows Setup's folder (its uninstaller beside it). The game's folder is then the one the
    Setup's uninstall key names (the kit's game_location), which no copy of the folder carries."""
    return (Path(executable).parent / "unins000.exe").is_file()


def nothing_set_up(install):
    """No game files in `install`: it isn't there, or it is empty, as the Windows Setup makes it beside the program
    (installer.iss [Dirs]) for the game to fill."""
    return not install.exists() or (install.is_dir() and not any(install.iterdir()))


def check_setup_place(executable):
    """A release installed by its Setup sets the game up in the Setup's folder's install/: the served setup's --describe,
    asked of the installed program where it is, says it would go there and writes nothing. The Setup's own empty
    install/ stays empty. (A first start with a copy found isn't run here: Windows' search finds a copy beside a copy of
    the program's folder, and a copy of a Setup's folder is no Setup's install.)"""
    install = Path(executable).parent / "install"
    if not nothing_set_up(install):
        raise RuntimeError(f"A release installed by its Setup: {install} already holds files")
    with tempfile.TemporaryDirectory(prefix="mw1-setup-place-") as scratch:
        user = Path(scratch) / "user"
        (Path(scratch) / "home").mkdir()
        d = served_setup.ask(executable, ["--describe"], served_setup.asking_env(os.environ, user))
        into = d.last.get("into", "")
        if not (d.clean() and d.code == 0 and into and same_path(into, install)):
            raise RuntimeError(f"A release installed by its Setup: --describe would set the game up in {into!r}, "
                               f"wanted {install} ({d})")
        if user.exists() or not nothing_set_up(install):
            raise RuntimeError("A release installed by its Setup: --describe wrote something")
    print("Served setup of a release installed by its Setup: it would set the game up in the Setup's folder's install/")


def check_release_place(executable, game):
    """A release's program in a folder holding only its package (package_place) sets the game up in that folder's
    install/, the game's folder: the served setup's --describe says it would go there and writes nothing, and a first
    start with a copy on this computer sets it up there, marks the folder this game's and leaves the player's folder's
    install/ alone (check_found_first_run, release)."""
    place = package_place(executable)
    with tempfile.TemporaryDirectory(prefix="mw1-release-") as scratch:
        user = Path(scratch) / "user"
        (Path(scratch) / "home").mkdir()
        d = served_setup.ask(executable, ["--describe"], served_setup.asking_env(os.environ, user))
        into = d.last.get("into", "")
        if not (d.clean() and d.code == 0 and into and same_path(into, place / "install")):
            raise RuntimeError(f"A release in its package's folder: --describe would set the game up in {into!r}, "
                               f"wanted {place / 'install'} ({d})")
        if user.exists() or not nothing_set_up(place / "install"):
            raise RuntimeError("A release in its package's folder: --describe wrote something")
    print("Served setup of a release in its package's folder: it would set the game up in that folder's install/")
    if game:
        check_found_first_run(executable, game, release=True)


def smoke(executable, game, architecture=None):
    """The checks on a package's program. A Mac app's runs are its background copy's (background_app.py): the app itself
    would come up in the foreground. Its own program starts once, with --status (check_own_signature). `architecture`:
    one half of a Mac app's program. A release's program in a folder holding only its package uses that folder for the
    game's files: the checks of the player's folder run from a copy of the folder holding one more file, and
    check_release_place on an untouched copy."""
    if sys.platform == "darwin" and background_app.app_of(executable) is not None:
        check_own_signature(executable, architecture)
    with background_app.runnable(executable, architecture) as program:
        check_usage(program)
        place = package_place(program) if release_program(program) else None

        def player_folder_checks(program):
            check_served_setup(program, game)
            if game:
                check_first_run(program, game)
                check_found_first_run(program, game)

        if place is None:
            player_folder_checks(program)
            return
        with place_copy(program, place, stranger=True) as elsewhere:
            print("A release: the checks of the player's folder run beside a file that isn't the package's")
            player_folder_checks(elsewhere)
        if setup_folder(program):
            check_setup_place(program)
            return
        with place_copy(program, place, stranger=False) as untouched:
            check_release_place(untouched, game)


# re-setup-kit's Mac signing (its README, Mac signing): a Developer ID, the hardened runtime and
# notarization. Who signs comes from the environment alone (RE_SIGN_IDENTITY, RE_NOTARY_PROFILE),
# never from here; without an identity the package is signed ad hoc, as a check build is.
SIGNER = "extern/re-setup-kit/tools/macos/sign_notarize.sh"


def developer_id():
    """Whether a Developer ID signs this package: RE_SIGN_IDENTITY (or MW3_SIGN_IDENTITY, which the
    kit reads when it is unset) names one."""
    return bool(os.environ.get("RE_SIGN_IDENTITY") or os.environ.get("MW3_SIGN_IDENTITY"))


def sign_app(root, app, frameworks, exe, entitlements):
    """The app's signature. With a Developer ID, the kit's `app` alone: every library, the program,
    then the app, with the hardened runtime and a timestamp (it replaces any signature they had).
    Without one, ad hoc (no name in the signature). Then checked either way."""
    if developer_id():
        run(str(root / SIGNER), "app", str(app), "--entitlements", entitlements)
    else:
        for lib in sorted(frameworks.iterdir()):
            run("codesign", "--force", "--sign", "-", str(lib))
        run("codesign", "--force", "--sign", "-", "--entitlements", entitlements, str(exe))
        run("codesign", "--force", "--sign", "-", "--entitlements", entitlements, str(app))
    run("codesign", "--verify", "--deep", "--strict", str(app))


def notarize_app(root, app):
    """With a Developer ID, the kit's `notarize`: the app notarized and its ticket stapled before any image is made of
    it, so every image carries a stapled app. Nothing has started the app (the smoke's own start runs a ditto copy:
    check_own_signature). Without one, nothing."""
    if developer_id():
        run(str(root / SIGNER), "notarize", str(app))


def notarize_dmg(root, dmg, app):
    """With a Developer ID, the kit's `dmg`: the dmg signed, notarized (refused unless Apple accepts
    it), its ticket stapled to it and to the app, and Gatekeeper's verdict checked. Without one,
    nothing: a check build's dmg isn't signed."""
    if developer_id():
        run(str(root / SIGNER), "dmg", str(dmg), str(app))


def run(*args, **kwargs):
    return subprocess.run(args, check=True, **kwargs)


# The release's files (2026-11-28, the kit's DESIGN.md, Release file names): Mech1-v<X.Y.Z>-<platform> and
# Mech1-Setup-v<X.Y.Z>.exe. Every release up to 1.1.2 was MW1-Rebuild-<tag>-<platform>, and released copies ask their
# update for that exact name: tools/package/old_names.py puts byte copies under those names in each release, and the
# Mac's old-name image is its own flat one (package_mac).
STEM = "Mech1"
OLD_STEM = "MW1-Rebuild"
APP_NAME = "MechWarrior 1 Rebuild"
PROGRAM = "mw1r"  # the shipped program (the build's target stays mechwarrior, which the tools and traces run)
BUNDLE_ID = "io.github.mech1re.mechwarrior"  # its own, so it never replaces another game's settings
README = (
    "MechWarrior 1 Rebuild\n\n"
    "A rebuild of MechWarrior (1989)'s program. Your own copy of the game is required and is\n"
    "not included: no game data or saves are in this package.\n\n"
    "The first time it starts without your game, it asks for your copy of MechWarrior: its\n"
    "BTECH.EXE, any file in its folder, or the archive it came in (a .zip, for example), or\n"
    "the launcher asks for it on its own screens. It copies the game into your own folder, or\n"
    "the one you choose, and plays from there; your copy is never changed. It plays the 1989\n"
    "release and the one of 1990-01-22.\n"
    "Your settings (MechWarrior.ini), saves, the copied game and the log (mechwarrior.log)\n"
    "live in your own folder:\n"
    "  Windows: %APPDATA%\\BattleTech\\MechWarrior 1 Rebuild\n"
    "  macOS:   ~/Library/Application Support/BattleTech/MechWarrior 1 Rebuild\n"
    "  Linux:   ~/.local/share/BattleTech/MechWarrior 1 Rebuild\n"
    "A folder from a test version (MicroProse/MechWarrior 1 Rebuild) is moved there once;\n"
    "saves from the earlier previews (BattleTechReverse/MechWarrior) are copied there once.\n\n"
    "Keys: arrows and Enter; in combat - and + change the speed (1x to 4x); F12 saves a\n"
    "screenshot beside your saves; Ctrl+Escape quits. Shift+Alt+F1 (Cmd+Shift+F1 on a Mac)\n"
    "opens a menu over the game, which waits meanwhile: the game files, updates, a file\n"
    "check, reset settings and where to report a problem; Esc goes back. (On Windows, if the\n"
    "keyboard-layout hotkey Alt+Shift is on, those keys may also switch the layout.)\n\n"
    "From a command line: mw1r <game folder> [capture folder] starts on that folder; mw1r\n"
    "--setup sets the game up again; mw1r --help lists the rest.\n\n"
    "MechWarrior (1989) was developed by Dynamix and published by Activision. This rebuild is\n"
    "a fan project, not affiliated with any of them or with any holder of rights in the game.\n"
    "It is built on Elthial's MechWarrior SDL port. LICENSE and the licenses folder say what\n"
    "covers it and what doesn't.\n")


def platform_name():
    if os.name == "nt":
        return "win64"
    if sys.platform == "darwin":
        return "mac"
    return "linux-x86_64"


def program_version(label):
    """The version the program reports (--status): a release tag's X.Y.Z (mw1r-v1.0.0 -> 1.0.0), else the label."""
    found = re.fullmatch(r"mw1r-v(\d+\.\d+\.\d+)", label)
    return found.group(1) if found else label


def file_stem(label):
    """Mech1-v1.2.0 for the release tag mw1r-v1.2.0, Mech1-<label> for any other build."""
    version = program_version(label)
    return f"{STEM}-v{version}" if version != label else f"{STEM}-{label}"


def setup_stem(label):
    """The Setup's name without .exe: Mech1-Setup-v1.2.0 for mw1r-v1.2.0, Mech1-Setup-<label> for any other build."""
    version = program_version(label)
    return f"{STEM}-Setup-v{version}" if version != label else f"{STEM}-Setup-{label}"


def old_name(label, suffix):
    """The name every release up to 1.1.2 used: MW1-Rebuild-<label>-<suffix> (suffix "mac.dmg", "Setup.exe", ...)."""
    return f"{OLD_STEM}-{label}-{suffix}"


def release_tag(label):
    """The tag stamped in the program for the launcher (src/Setup/BuildTag.cpp): the label when it is a release's, else ""."""
    return label if re.fullmatch(r"mw1r-v\d+\.\d+\.\d+", label, re.ASCII) else ""


def check_stamp(binary, label):
    """The launcher reads a program's version from this string in its file: a release holds its tag, no other build any."""
    data = binary.read_bytes()
    stamps = set(re.findall(rb"MW3-PROGRAM-VERSION:([^\0]*)\0", data))
    wanted = {release_tag(label).encode()} if release_tag(label) else set()
    if stamps != wanted:
        raise RuntimeError(f"The program's version stamp is {sorted(stamps)}, wanted {sorted(wanted)}")


def check_release_tree(root, label):
    """A release's package is made from its tag and nothing else: the tree is at that tag, with no file changed,
    added or missing (the submodules' too). Any other label packages whatever is there."""
    tag = release_tag(label)
    if not tag:
        return

    def git(*args):
        try:
            return subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True, check=True).stdout.strip()
        except (OSError, subprocess.CalledProcessError) as e:
            why = (getattr(e, "stderr", None) or str(e)).strip()
            raise RuntimeError(f"{tag} can only be packaged from its tag in a git tree: {why}") from None

    if Path(git("rev-parse", "--show-toplevel")).resolve() != Path(root).resolve():
        raise RuntimeError(f"{tag} can only be packaged from its tag in a git tree: {root} is not the top of one")
    head, tagged = git("rev-parse", "HEAD"), git("rev-parse", "--verify", f"refs/tags/{tag}^{{commit}}")
    if head != tagged:
        raise RuntimeError(f"{tag} is {tagged[:9]}, but the tree is at {head[:9]}")
    changed = git("status", "--porcelain", "--untracked-files=normal").splitlines()
    if changed:
        raise RuntimeError(f"{tag} can't be packaged from a tree with changes: " + "; ".join(line.strip() for line in changed[:5])
                           + (" ..." if len(changed) > 5 else ""))


def check_setup_appid(label, appid):
    """A stand-in AppId (a GUID in capitals, no braces) only for a build that is no release's."""
    if appid is None:
        return
    if not re.fullmatch(r"[0-9A-F]{8}-[0-9A-F]{4}-[0-9A-F]{4}-[0-9A-F]{4}-[0-9A-F]{12}", appid, re.ASCII):
        raise ValueError(f"--setup-appid is a GUID in capitals, without braces: {appid}")
    if release_tag(label):
        raise ValueError(f"{label} is a release's: it has the release's own AppId, never a stand-in")


def setup_stand_ins(appid):
    """The Setup's defines for a stand-in AppId (tools/package/installer.iss): the AppId and, from it, the title its
    Apps entry, shortcuts and folder take and its family record's file name, so its install leaves the real ones alone;
    none for the release's own."""
    if not appid:
        return []
    short = appid[:8]
    return [f"/DAppGuid={appid}", f"/DAppTitle=MechWarrior 1 Rebuild stand-in {short}",
            f"/DRootRecordName=battletech-root-stand-in-{short}.txt"]


def configure_and_build(root, build, sdl, label, appid=None):
    args = ["cmake", "-S", str(root), "-B", str(build),
            "-DMECHWARRIOR_BUILD_SDL=ON", f"-DMECHWARRIOR_SDL_SOURCE_DIR={sdl}", "-DMECHWARRIOR_TRIM_PATHS=ON",
            f"-DMECHWARRIOR_VERSION={program_version(label)}", f"-DMECHWARRIOR_RELEASE_TAG={release_tag(label)}"]
    # Always given, so a build folder a stand-in build left in the cache goes back to the release's AppId.
    args += [f"-DMECHWARRIOR_SETUP_APPID={appid}"] if appid else ["-UMECHWARRIOR_SETUP_APPID"]
    if os.name == "nt":
        args += ["-A", "x64", "-DMECHWARRIOR_WINDOWS_GUI=ON"]
    elif sys.platform == "darwin":
        args += ["-G", "Ninja", "-DCMAKE_BUILD_TYPE=Release", "-DCMAKE_OSX_DEPLOYMENT_TARGET=12.0",
                 "-DCMAKE_OSX_ARCHITECTURES=" + ";".join(MAC_ARCHITECTURES)]
    else:
        args += ["-DCMAKE_BUILD_TYPE=Release", "-DCMAKE_BUILD_RPATH=$ORIGIN",
                 "-DCMAKE_BUILD_RPATH_USE_ORIGIN=ON"]
    run(*args)
    run("cmake", "--build", str(build), "--config", "Release", "--target", "mechwarrior", "--parallel", "4")
    return build / "Release/mechwarrior.exe" if os.name == "nt" else build / "mechwarrior"


# libarchive, zlib and liblzma, linked in statically (tools/deps/build_archive.sh, tools/windows/build_deps_archive.cmd
# put their licences in <prefix>/share/licenses): <folder>/<file> -> the name in licenses/.
ARCHIVE_LICENCES = {"libarchive-3.7.9/COPYING": "libarchive-COPYING", "zlib-1.3.1/LICENSE": "zlib-LICENSE",
                    "xz-5.8.1/COPYING": "xz-COPYING", "xz-5.8.1/COPYING.0BSD": "xz-COPYING.0BSD"}


def archive_licences(build, notices):
    """The archive libraries' licences into `notices`. A build without the pinned static libarchive (none, or a
    system one) is refused: the setup could not read a download, and its licences would be missing."""
    cache = build / "CMakeCache.txt"
    lib = ""
    if cache.is_file():
        for line in cache.read_text(encoding="utf-8", errors="replace").splitlines():
            if line.startswith("REKIT_LIBARCHIVE_LIB:"):
                lib = line.split("=", 1)[1].strip()
    if not lib or lib.endswith("-NOTFOUND"):
        raise RuntimeError("Missing libarchive: build it first (tools/deps/build_archive.sh, "
                           "tools/windows/build_deps_archive.cmd) so the setup reads downloads")
    licences = Path(lib).parent.parent / "share/licenses"
    for source, name in ARCHIVE_LICENCES.items():
        if not (licences / source).is_file():
            raise RuntimeError(f"Missing licence: {licences / source} (libarchive {lib} is not the pinned static build)")
        shutil.copy2(licences / source, notices / name)


# The music soundfont the build cuts from FluidR3 GM (tools/soundfont/subset.py), and its licence texts.
SOUNDFONT = "FluidR3_GM-subset.sf2"
SOUNDFONT_LICENCES = ("FluidR3_GM-COPYING.txt", "FluidR3_GM-README.txt")


def stage_soundfont(root, build, resources, notices):
    """The build's soundfont into data/music, refused unless it hashes as data/music pins; its licences into `notices`."""
    bank = build / "soundfont" / SOUNDFONT
    if not bank.is_file():
        raise RuntimeError(f"Missing soundfont: {bank} (fetch its source once: tools/deps/fetch_soundfont.sh)")
    pinned = (root / "data/music/soundfont_subset.sha256").read_text(encoding="utf-8").split()[0]
    digest = hashlib.sha256(bank.read_bytes()).hexdigest()
    if digest != pinned:
        raise RuntimeError(f"Soundfont {bank} hashes {digest}, data/music/soundfont_subset.sha256 pins {pinned}")
    shutil.copy2(bank, resources / "data/music" / SOUNDFONT)
    for name in SOUNDFONT_LICENCES:
        source = root / "data/music" / name
        if not source.is_file():
            raise RuntimeError(f"Missing licence: {source}")
        shutil.copy2(source, notices / name)


# Libraries the game no longer uses (S9): an old build folder's copy must not ship.
REMOVED_LIBRARIES = ("mt32emu", "nukedopl")


def shipped_libraries(files):
    """One name for each library: a versioned one's links and copies (libSDL3.so, .so.0, .so.0.2.0; the build has a
    second .so.0.2.0 beside the program) are one file, shipped under the name the program loads it by (.so.0)."""
    copies = {}
    for file in sorted(files):
        if file.is_file():
            copies.setdefault(file.read_bytes(), []).append(file)
    return {found[0].resolve(): next((f.name for f in found if re.search(r"\.so\.\d+$", f.name)), found[0].name)
            for found in copies.values()}


# What every package holds the licence or notice of, in its licenses/ folder.
NOTICES = ("NOTICE.md", "THIRD_PARTY_NOTICES.md", "SDL-LICENSE.txt", "hidapi-LICENSE-bsd.txt", "re-setup-kit-LICENSE",
           "stb-LICENSE", "miniz-LICENSE", "monocypher-LICENCE.md", "re-setup-kit-OFL.txt", "TinySoundFont-LICENSE")


def kit_notice_files(build):
    """The files the kit lists for a package beside the program (REKIT_NOTICE_FILES in the build's CMake cache: its
    built-in fonts' licence), each into licenses/ as re-setup-kit-<name>. None listed is refused."""
    cache = (build / "CMakeCache.txt").read_text(encoding="utf-8", errors="replace")
    found = re.search(r"^REKIT_NOTICE_FILES:INTERNAL=(.*)$", cache, re.M)
    files = [Path(f) for f in found.group(1).split(";") if f] if found else []
    if not files:
        raise RuntimeError(f"The kit lists no notice files in {build / 'CMakeCache.txt'} (REKIT_NOTICE_FILES)")
    return {"re-setup-kit-" + f.name: f for f in files}


def check_notices(licenses):
    """The notices are in the finished package itself (`licenses`, its folder), not only staged for it."""
    wanted = [*NOTICES, *ARCHIVE_LICENCES.values(), *SOUNDFONT_LICENCES]
    missing = [n for n in wanted if not (licenses / n).is_file() or not (licenses / n).stat().st_size]
    if missing:
        raise RuntimeError("Missing notices in the package: " + ", ".join(missing))


def require_libraries(folder, sdl_name):
    """SDL3 is in `folder`, and none of REMOVED_LIBRARIES."""
    if not list(folder.glob(sdl_name)):
        raise RuntimeError(f"Missing runtime dependency: {sdl_name}")
    stale = sorted(f.name for f in folder.rglob("*") if any(name in f.name.lower() for name in REMOVED_LIBRARIES))
    if stale:
        raise RuntimeError("Removed libraries in the package (an old build folder?): " + ", ".join(stale))


def stage_common(root, build, sdl, resources):
    """The configuration, our data, the read-me and the notices, into `resources`
    (beside the program, or a Mac app's Contents/Resources)."""
    # setup-kit-settings.json: the setup kit's settings for this game (its report page, its catalogs), where the kit
    # looks (the program's folder: SDL_GetBasePath), before the files record lists it.
    for source in [root / "LICENSE", root / "MechWarrior.ini", root / "setup-kit-settings.json"]:
        shutil.copy2(source, resources / source.name)
    stage_data(root, resources)
    notices = resources / "licenses"
    notices.mkdir()
    shutil.copytree(root / "docs/LICENSES", notices / "project")
    for source in [root / "docs/NOTICE.md", root / "docs/THIRD_PARTY_NOTICES.md", sdl / "LICENSE.txt"]:
        prefix = "SDL-" if source.parent == sdl else ""
        shutil.copy2(source, notices / (prefix + source.name))
    archive_licences(build, notices)
    stage_soundfont(root, build, resources, notices)
    # The setup kit's own third-party code (stb, miniz, Monocypher) and its fonts' licence, and hidapi, which SDL compiles in and which we use under its
    # BSD-style licence: a package without their licences is refused.
    kit = root / "extern/re-setup-kit"
    for name, source in [("re-setup-kit-LICENSE", kit / "LICENSE"), ("stb-LICENSE", kit / "third_party/stb/LICENSE"),
                         ("miniz-LICENSE", kit / "third_party/miniz/LICENSE"),
                         ("monocypher-LICENCE.md", kit / "third_party/monocypher/LICENCE.md"),
                         *kit_notice_files(build).items(),
                         ("hidapi-LICENSE-bsd.txt", sdl / "src/hidapi/LICENSE-bsd.txt"),
                         ("TinySoundFont-LICENSE", root / "extern/TinySoundFont/LICENSE")]:
        if not source.is_file():
            raise RuntimeError(f"Missing licence: {source}")
        shutil.copy2(source, notices / name)
    (resources / "README.txt").write_text(README, encoding="utf-8")


# The MSVC runtime DLLs the program and SDL3 load (docs/THIRD_PARTY_NOTICES.md names them).
MSVC_RUNTIME = ("msvcp140.dll", "vcruntime140.dll", "vcruntime140_1.dll")


def dumpbin_imports(dumpbin, file):
    lines = subprocess.run([str(dumpbin), "/nologo", "/dependents", str(file)], capture_output=True, text=True, check=True).stdout
    return re.findall(r"^\s+(\S+\.dll)\s*$", lines, re.MULTILINE)


# The program's code page on Windows (2026-11-29). SDL gives every path as UTF-8 and the program reads those bytes in
# its ANSI code page; the manifest's activeCodePage makes that UTF-8 (Windows 10 1903 on). Without it a user or folder
# name outside the system's code page ("José" on some systems, any CJK name on most) is read wrong, and nothing else
# would notice: so every program in a Windows package must carry it, read from the PE's own manifest resource.
UTF8_CODE_PAGE = re.compile(rb"<activeCodePage\b[^>]*>\s*UTF-8\s*</activeCodePage>")


def pe_manifests(data):
    """The RT_MANIFEST resources (type 24) of a PE file's bytes, each as bytes; [] when it has none."""
    if data[:2] != b"MZ" or len(data) < 0x40:
        raise RuntimeError("Not a Windows program (no MZ header)")
    pe = struct.unpack_from("<I", data, 0x3C)[0]
    if data[pe:pe + 4] != b"PE\0\0":
        raise RuntimeError("Not a Windows program (no PE header)")
    sections, optional_size = struct.unpack_from("<H", data, pe + 6)[0], struct.unpack_from("<H", data, pe + 20)[0]
    optional = pe + 24
    magic = struct.unpack_from("<H", data, optional)[0]
    directories = optional + (112 if magic == 0x20B else 96)
    rva = struct.unpack_from("<I", data, directories + 2 * 8)[0]  # the resource directory
    if not rva:
        return []
    table = optional + optional_size

    def offset(address):
        for i in range(sections):
            virtual_size, virtual, raw_size, raw = struct.unpack_from("<IIII", data, table + 40 * i + 8)
            if virtual <= address < virtual + max(virtual_size, raw_size):
                return raw + address - virtual
        raise RuntimeError("A resource outside the program's sections")

    base = offset(rva)

    def entries(at):
        named, ids = struct.unpack_from("<HH", data, base + at + 12)
        return [struct.unpack_from("<II", data, base + at + 16 + 8 * i) for i in range(named + ids)]

    found = []
    for kind, names in entries(0):
        if kind != 24 or not names & 0x80000000:
            continue
        for _, languages in entries(names & 0x7FFFFFFF):
            if not languages & 0x80000000:
                continue
            for _, leaf in entries(languages & 0x7FFFFFFF):
                if not leaf & 0x80000000:
                    address, size = struct.unpack_from("<II", data, base + leaf)
                    start = offset(address)
                    found.append(data[start:start + size])
    return found


def check_utf8_code_pages(folder):
    """Every program (.exe) in a Windows package's folder carries the UTF-8 code page in its manifest."""
    programs = sorted(f for f in Path(folder).iterdir() if f.suffix.lower() == ".exe")
    if not programs:
        raise RuntimeError(f"No program in {folder}")
    without = [p.name for p in programs if not any(UTF8_CODE_PAGE.search(m) for m in pe_manifests(p.read_bytes()))]
    if without:
        raise RuntimeError("No UTF-8 code page in the manifest of " + ", ".join(without) +
                           " (a user or folder name outside the system's code page would be read wrong)")
    print("UTF-8 code page: " + ", ".join(p.name for p in programs))


def check_windows_imports(folder, imports, system=None):
    """Every DLL a program or DLL in `folder` loads is in it or part of Windows; the MSVC runtime only counts in
    the folder (a player may not have it)."""
    system = system or Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32"
    files = [f for f in sorted(folder.iterdir()) if f.suffix.lower() in (".exe", ".dll")]
    here = {f.name.lower() for f in files}
    missing = []
    for file in files:
        for dll in (d.lower() for d in imports(file)):
            windows = re.match(r"(api|ext)-ms-win-", dll) or (
                not re.match(r"(vcruntime|msvcp|concrt|vccorlib)\d", dll) and (system / dll).is_file())
            if dll not in here and not windows:
                missing.append(f"{file.name} needs {dll}")
    if missing:
        raise RuntimeError("Not in the package: " + ", ".join(missing))


# The launcher has one dmg for every Mac.
MAC_ARCHITECTURES = ("x86_64", "arm64")


def check_architectures(files, archs=None):
    """Every one of `files` holds both architectures (`archs` gives a file's, lipo's by default)."""
    archs = archs or (lambda file: subprocess.run(["lipo", "-archs", str(file)], capture_output=True, text=True, check=True).stdout.split())
    wrong = [f"{file.name} ({' '.join(found) or 'none'})" for file in files
             if set(found := archs(file)) != set(MAC_ARCHITECTURES)]
    if wrong:
        raise RuntimeError("Not universal: " + ", ".join(wrong))


# The record of a package's own files the in-game menu's CHECK MY FILES reads (the kit's include/rekit/manifest.h).
FILES_RECORD = "rebuild-files.sha256"
FILES_MANIFEST = "extern/re-setup-kit/tools/files_manifest.py"


def write_files_record(root, folder):
    """FILES_RECORD at the top of `folder`, by the kit's tool, on the finished folder: after its last file is in place,
    before anything packs or seals it (the zip, the Setup, the AppImage, a Mac app's signature). The program finds it
    in its own folder (SDL_GetBasePath: a Mac app's Contents/Resources, an AppImage's usr/bin)."""
    subprocess.run([sys.executable, "-I", str(root / FILES_MANIFEST), str(folder)], check=True, stdout=subprocess.DEVNULL)


def check_files_record(folder):
    """`folder`'s FILES_RECORD names every file in it (but itself), each with its SHA-256, and nothing that is gone."""
    record = folder / FILES_RECORD
    if not record.is_file():
        raise RuntimeError(f"No {FILES_RECORD} in {folder}")
    named = {}
    for line in record.read_text(encoding="utf-8").splitlines():
        found = re.fullmatch(r"([0-9a-f]{64})  (.+)", line)
        if not found:
            raise RuntimeError(f"{record}: not a record line: {line!r}")
        named[found.group(2)] = found.group(1)
    there = {f.relative_to(folder).as_posix() for f in folder.rglob("*")
             if f.is_file() and not f.is_symlink() and f.name != FILES_RECORD}
    wrong = sorted(set(named) ^ there) + sorted(n for n in set(named) & there
                                               if hashlib.sha256((folder / n).read_bytes()).hexdigest() != named[n])
    if wrong:
        raise RuntimeError(f"{record} doesn't match its folder: " + ", ".join(wrong[:10]))


def check_paths(root, folder, *extra):
    """No local path, user name or file of the game in anything shipped (tools/package/check_paths.py), nor the folders
    the build ran in (`extra`: the tree and SDL's source, which __FILE__ would name)."""
    run(sys.executable, "-I", str(root / "tools/package/check_paths.py"), str(folder),
        *[str(Path(p).resolve()) for p in extra])


def package(root, build, sdl, output, label, game=None, installer=False, tools=None, appid=None):
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", label):
        raise ValueError("Invalid package label")
    check_setup_appid(label, appid)
    check_release_tree(root, label)
    if platform_name() == "mac":
        return package_mac(root, build, sdl, output, label, game)
    windows = platform_name() == "win64"
    name = f"{file_stem(label)}-{platform_name()}"
    stage = output / name
    if stage.exists():
        shutil.rmtree(stage)
    stage.mkdir(parents=True)
    binary = configure_and_build(root, build, sdl, label, appid)
    check_stamp(binary, label)
    program = PROGRAM + (".exe" if windows else "")
    shutil.copy2(binary, stage / program)
    for lib, library_name in shipped_libraries(build.rglob("*.dll" if windows else "*.so*")).items():
        destination = stage / library_name
        if destination.exists() and destination.read_bytes() != lib.read_bytes():
            raise RuntimeError(f"Conflicting runtime libraries: {library_name}")
        shutil.copy2(lib, destination)
    if windows:
        vswhere = Path(os.environ["ProgramFiles(x86)"]) / "Microsoft Visual Studio/Installer/vswhere.exe"
        vs = Path(subprocess.check_output([str(vswhere), "-latest", "-products", "*", "-requires",
                  "Microsoft.VisualStudio.Component.VC.Tools.x86.x64", "-property", "installationPath"], text=True).strip())
        crt_dirs = sorted((vs / "VC/Redist/MSVC").glob("*/x64/Microsoft.VC*.CRT"))
        if not crt_dirs:
            raise RuntimeError("Cannot locate redistributable MSVC runtime")
        for dll in MSVC_RUNTIME:
            shutil.copy2(crt_dirs[-1] / dll, stage / dll)
        dumpbins = sorted((vs / "VC/Tools/MSVC").glob("*/bin/Hostx64/x64/dumpbin.exe"))
        if not dumpbins:
            raise RuntimeError("Cannot locate dumpbin")
        check_windows_imports(stage, lambda file: dumpbin_imports(dumpbins[-1], file))
    require_libraries(stage, "SDL3.dll" if windows else "libSDL3.so*")
    stage_common(root, build, sdl, stage)
    check_paths(root, stage, root, sdl)
    write_files_record(root, stage)  # the zip, the tarball and the Setup carry it
    archive = output / (name + (".zip" if windows else ".tar.gz"))
    if windows:
        with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as target:
            for file in sorted(stage.rglob("*")):
                if file.is_file():
                    target.write(file, file.relative_to(output))
    else:
        with tarfile.open(archive, "w:gz") as target:
            target.add(stage, arcname=name)
    # Exercise the archive's actual layout rather than the build directory.
    extracted = output / "smoke"
    if extracted.exists():
        shutil.rmtree(extracted)
    extracted.mkdir()
    if windows:
        with zipfile.ZipFile(archive) as source:
            source.extractall(extracted)
    else:
        with tarfile.open(archive) as source:
            source.extractall(extracted, filter="data")
    executable = extracted / name / program
    check_notices(extracted / name / "licenses")
    check_files_record(extracted / name)
    if windows:
        check_utf8_code_pages(extracted / name)
    if not windows:
        run("ldd", str(executable))
    smoke(executable, game)
    write_digest(archive)
    print(f"Packaged and startup-checked {archive}")
    if installer:
        if windows:
            windows_installer(root, stage, output, label, sdl, appid)
        else:
            appimage(root, stage, output, label, tools, game, sdl)
    return archive


def write_digest(file):
    digest = hashlib.sha256(file.read_bytes()).hexdigest()
    # Bytes: text would end in CRLF on Windows, and `sha256sum -c` elsewhere would look for a name ending in CR.
    (file.parent / (file.name + ".sha256")).write_bytes(f"{digest}  {file.name}\n".encode("utf-8"))


def find_iscc():
    found = shutil.which("iscc")
    if found:
        return found
    programs = [os.environ.get("ProgramFiles(x86)"), os.environ.get("ProgramFiles")]
    folders = [Path(base) / f"Inno Setup {version}" for version in (7, 6) for base in programs if base]
    folders.insert(2, Path(os.path.expandvars(r"%USERPROFILE%\scoop\apps\inno-setup\current")))
    for folder in folders:
        if (folder / "ISCC.exe").is_file():
            return str(folder / "ISCC.exe")
    raise RuntimeError("Inno Setup's ISCC.exe not found (scoop install inno-setup, or jrsoftware.org)")


def windows_installer(root, stage, output, label, sdl, appid=None):
    """Mech1-Setup-v<X.Y.Z>.exe (setup_stem) from the staged folder (tools/package/installer.iss)."""
    stem = setup_stem(label)
    iscc = find_iscc()
    banner = subprocess.run([iscc, "/?"], capture_output=True, text=True)
    print(f"{next(iter((banner.stdout + banner.stderr).splitlines()), 'Inno Setup')} ({iscc})")
    run(iscc, "/Qp", f"/DAppVersion={program_version(label)}", f"/DDist={stage.resolve()}", f"/DStem={stem}",
        *setup_stand_ins(appid), f"/O{output.resolve()}", str(root / "tools/package/installer.iss"))
    setup = output / f"{stem}.exe"
    if not setup.is_file():
        raise RuntimeError(f"Inno Setup made no {setup.name}")
    write_digest(setup)
    print(f"Installer {setup}")


def appimage_tools():
    """The AppImage's tools and runtime with the SHA-256 tools/deps/get_appimage_tools.sh pins for each: what ships
    must not move under a package (unnamed, appimagetool would download the latest runtime)."""
    script = (Path(__file__).resolve().parent / "deps/get_appimage_tools.sh").read_text(encoding="utf-8")
    pins = dict(re.findall(r"^get (\S+) https://\S+ ([0-9a-f]{64})$", script, re.M))
    if set(pins) != {"linuxdeploy-x86_64.AppImage", "appimagetool-x86_64.AppImage", "runtime-x86_64"}:
        raise RuntimeError(f"tools/deps/get_appimage_tools.sh pins {sorted(pins)}, not the three tools")
    return pins


def check_appimage_tools(tools):
    """Every file of appimage_tools() is in `tools` with its pinned hash."""
    for name, wanted in appimage_tools().items():
        file = tools / name
        if not file.is_file():
            raise RuntimeError(f"Missing AppImage tool: {file} (wanted sha256 {wanted})")
        found = hashlib.sha256(file.read_bytes()).hexdigest()
        if found != wanted:
            raise RuntimeError(f"AppImage tool {file} hashes {found}, wanted {wanted}")


def appimage(root, stage, output, label, tools, game, sdl):
    """Mech1-v<X.Y.Z>-x86_64.AppImage: usr/bin/mw1r with data/ and MechWarrior.ini beside it
    (SDL_GetBasePath), the notices in usr/share/doc (the runtime's in licenses/appimage-runtime), the libraries by linuxdeploy. Needs `tools` holding
    appimage_tools()' files, each with its pinned hash."""
    if not tools:
        raise RuntimeError("--appimage-tools DIR (linuxdeploy, appimagetool and the runtime) is needed for the AppImage")
    tools = Path(tools).resolve()
    check_appimage_tools(tools)
    appdir = output / "AppDir"
    if appdir.exists():
        shutil.rmtree(appdir)
    bin_dir, doc = appdir / "usr/bin", appdir / f"usr/share/doc/{PROGRAM}"
    bin_dir.mkdir(parents=True)
    doc.mkdir(parents=True)
    shutil.copy2(stage / PROGRAM, bin_dir / PROGRAM)
    for name in ("MechWarrior.ini", "setup-kit-settings.json"):
        shutil.copy2(stage / name, bin_dir / name)
    shutil.copytree(stage / "data", bin_dir / "data")
    for name in ("LICENSE", "README.txt"):
        shutil.copy2(stage / name, doc / name)
    shutil.copytree(stage / "licenses", doc / "licenses")
    shutil.copytree(root / "tools/package/appimage-runtime", doc / "licenses/appimage-runtime")
    env = dict(os.environ, APPIMAGE_EXTRACT_AND_RUN="1", ARCH="x86_64",
               LD_LIBRARY_PATH=str(stage.resolve()) + os.pathsep + os.environ.get("LD_LIBRARY_PATH", ""))
    run(str(tools / "linuxdeploy-x86_64.AppImage"), "--appdir", str(appdir), "-e", str(bin_dir / PROGRAM),
        "-d", str(root / "tools/package/mechwarrior.desktop"), "-i", str(root / "tools/package/mechwarrior.png"), env=env)
    check_paths(root, appdir, root, sdl)
    write_files_record(root, bin_dir)  # after linuxdeploy (it changes the program), before the image; before the smoke too
    smoke(bin_dir / PROGRAM, game)
    image = output / f"{file_stem(label)}-x86_64.AppImage"
    run(str(tools / "appimagetool-x86_64.AppImage"), "--runtime-file", str(tools / "runtime-x86_64"), str(appdir), str(image), env=env)
    result = subprocess.run([str(image.resolve()), "--help"], capture_output=True, text=True, timeout=60, env=env)
    if result.returncode != 0 or f"Usage: {PROGRAM}" not in result.stdout:
        raise RuntimeError(f"The AppImage did not start: {result.returncode}\n{result.stderr}")
    # As the launcher takes it: unpacked by itself, the program started from the unpacked folder.
    unpacked = output / "appimage-unpacked"
    if unpacked.exists():
        shutil.rmtree(unpacked)
    unpacked.mkdir()
    subprocess.run([str(image.resolve()), "--appimage-extract"], cwd=unpacked, stdout=subprocess.DEVNULL, check=True, timeout=600)
    program = unpacked / "squashfs-root/usr/bin" / PROGRAM
    check_files_record(program.parent)
    check_stamp(program, label)
    check_notices(unpacked / f"squashfs-root/usr/share/doc/{PROGRAM}/licenses")
    smoke(program, game)
    write_digest(image)
    print(f"AppImage {image}")


def mac_plist(label, minos):
    """The app's Info.plist; its version is the program's (program_version)."""
    version = program_version(label)
    return {"CFBundleName": APP_NAME, "CFBundleDisplayName": APP_NAME, "CFBundleIdentifier": BUNDLE_ID,
            "CFBundleExecutable": PROGRAM, "CFBundleIconFile": "mechwarrior", "CFBundlePackageType": "APPL",
            "CFBundleShortVersionString": version, "CFBundleVersion": version, "CFBundleDevelopmentRegion": "en",
            "CFBundleInfoDictionaryVersion": "6.0", "LSMinimumSystemVersion": minos,
            "LSApplicationCategoryType": "public.app-category.games", "NSHighResolutionCapable": True,
            "NSHumanReadableCopyright": "A fan rebuild, built on Elthial's SDL port; MechWarrior is a "
                                        "trademark of its owners. Needs your own copy of MechWarrior (1989)."}


def build_rpaths(otool_lines):
    """The LC_RPATH paths in `otool -l`'s lines, each once, in order. A path is everything between "path " and
    " (offset N)", so a folder whose name has a space is kept whole."""
    found = (re.match(r"\s*path (.*) \(offset \d+\)$", otool_lines[i + 2])
             for i, line in enumerate(otool_lines) if "cmd LC_RPATH" in line and i + 2 < len(otool_lines))
    return list(dict.fromkeys(m.group(1) for m in found if m))


def stage_dmg(stage, app, readme, folder):
    """A disk image's folder: the game's folder `folder` holding only the app (so the folder dragged to Applications is
    the game's: the kit's DESIGN.md, Where a game lives), or with folder None the app itself at the top (flat: the
    old-name image, which released copies' updates read). The Applications link and the read-me beside it. Returns
    the app's path in it."""
    if stage.exists():
        shutil.rmtree(stage)
    stage.mkdir()
    holder = stage / folder if folder else stage
    holder.mkdir(exist_ok=True)
    run("ditto", str(app), str(holder / app.name))
    (stage / "Applications").symlink_to("/Applications")
    shutil.copy2(readme, stage / "Read me.txt")
    return holder / app.name


def package_mac(root, build, sdl, output, label, game):
    """MechWarrior 1 Rebuild.app and Mech1-v<X.Y.Z>-mac.dmg (with its flat old-name copy, MW1-Rebuild-<label>-mac.dmg): the program in Contents/MacOS, data/,
    MechWarrior.ini and the notices in Contents/Resources (SDL_GetBasePath), the libraries in
    Contents/Frameworks named @rpath, every binary universal (x86_64 and arm64), signed ad hoc or with a
    Developer ID and the dmg notarized (sign_app, notarize_dmg)."""
    if developer_id():  # refused before anything is built when it couldn't be notarized
        run(str(root / SIGNER), "check")
    binary = configure_and_build(root, build, sdl, label)
    check_stamp(binary, label)
    app = output / f"{APP_NAME}.app"
    if app.exists():
        shutil.rmtree(app)
    macos, frameworks, resources = (app / "Contents" / d for d in ("MacOS", "Frameworks", "Resources"))
    for d in (macos, frameworks, resources):
        d.mkdir(parents=True)
    exe = macos / PROGRAM
    shutil.copy2(binary, exe)

    def dependencies(file):
        lines = subprocess.run(["otool", "-L", str(file)], capture_output=True, text=True, check=True).stdout.splitlines()
        return sorted({l.strip().split(" (")[0] for l in lines[1:] if l.startswith(("\t", " "))})

    def system(path):
        return path.startswith(("/System/", "/usr/lib/"))

    copied, todo = {}, [exe]
    while todo:
        file = todo.pop()
        for dep in dependencies(file):
            leaf = Path(dep).name
            if system(dep) or dep in copied or dep.startswith(("@executable_path", "@loader_path")) or leaf == file.name:
                continue  # (a library lists its own install name too)
            if dep.startswith("@rpath/"):
                found = [p for p in build.rglob(leaf) if p.is_file() or p.is_symlink()]
                if not found:
                    raise RuntimeError(f"{dep}: not in {build}")
                source = found[0].resolve()
            else:
                raise RuntimeError(f"{file.name} loads {dep} from outside the build: build its own copy")
            target = frameworks / leaf
            if not target.exists():
                shutil.copy2(source, target)
                target.chmod(0o644)
                run("install_name_tool", "-id", f"@rpath/{leaf}", str(target), stderr=subprocess.DEVNULL)
                todo.append(target)
            copied[dep] = leaf
    rpaths = subprocess.run(["otool", "-l", str(exe)], capture_output=True, text=True, check=True).stdout.splitlines()
    for rpath in build_rpaths(rpaths):
        run("install_name_tool", "-delete_rpath", rpath, str(exe))  # (listed once for each architecture, deleted in both)
    run("install_name_tool", "-add_rpath", "@executable_path/../Frameworks", str(exe))
    left = [d for f in [exe, *frameworks.iterdir()] for d in dependencies(f)
            if not (system(d) or d.startswith("@"))]
    if left:
        raise RuntimeError("still outside the app: " + ", ".join(sorted(set(left))))
    require_libraries(frameworks, "libSDL3*")
    check_architectures([exe, *sorted(frameworks.iterdir())])

    stage_common(root, build, sdl, resources)
    iconset = output / "mechwarrior.iconset"
    if iconset.exists():
        shutil.rmtree(iconset)
    iconset.mkdir()
    png = root / "tools/package/mechwarrior.png"
    for n in (16, 32, 128, 256, 512):
        for scale, suffix in ((1, ""), (2, "@2x")):
            run("sips", "-z", str(n * scale), str(n * scale), str(png), "--out",
                str(iconset / f"icon_{n}x{n}{suffix}.png"), stdout=subprocess.DEVNULL)
    run("iconutil", "-c", "icns", str(iconset), "-o", str(resources / "mechwarrior.icns"))
    shutil.rmtree(iconset)
    minos = re.search(r"minos (\S+)", subprocess.run(["otool", "-l", str(exe)], capture_output=True, text=True,
                                                      check=True).stdout)
    with open(app / "Contents/Info.plist", "wb") as f:
        plistlib.dump(mac_plist(label, minos.group(1) if minos else "12.0"), f)
    # The record of Contents/Resources, where the program looks (SDL_GetBasePath), written before the signature seals
    # it: codesign refuses a plain file at the top of Contents, and Info.plist and the programs are the signature's.
    write_files_record(root, resources)
    # Signed before the smoke test, so a release's hardened runtime is what is started.
    sign_app(root, app, frameworks, exe, str(root / "tools/package/mechwarrior.entitlements"))
    check_files_record(resources)
    smoke(exe, game)
    notarize_app(root, app)  # stapled before the images are made of it

    dmg = output / f"{file_stem(label)}-mac.dmg"
    # Released copies (up to 1.1.2) update from MW1-Rebuild-<tag>-mac.dmg and take only an .app at its root: that
    # image stays flat, its own image of the same signed app, never a byte copy of the new one.
    flat = output / old_name(label, "mac.dmg")
    # The new image: "MechWarrior 1 Rebuild/" holding only the app (kit 5f8c7b9's update reads it), the Applications
    # link and the read-me beside it. The old-name image: flat.
    for image, stage_name, folder in ((dmg, "dmg", APP_NAME), (flat, "dmg-flat", None)):
        dmg_stage = output / stage_name
        if image.exists():
            image.unlink()
        staged = stage_dmg(dmg_stage, app, resources / "README.txt", folder)
        check_paths(root, dmg_stage, root, sdl)
        check_notices(staged / "Contents/Resources/licenses")
        check_files_record(staged / "Contents/Resources")
        run("hdiutil", "create", "-volname", APP_NAME, "-srcfolder", str(dmg_stage), "-ov", "-format", "UDZO", str(image),
            stdout=subprocess.DEVNULL)
        shutil.rmtree(dmg_stage)
    for image in (dmg, flat):
        notarize_dmg(root, image, app)  # stapling changes the dmg: its digest comes after
        write_digest(image)
    print(f"App: {app}\nDMG: {dmg}\nDMG (old name, flat): {flat}")
    return dmg


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--sdl", type=Path)
    parser.add_argument("--label")
    parser.add_argument("--smoke", type=Path, help="an extracted package directory: run the smoke test only")
    parser.add_argument("--arch", choices=MAC_ARCHITECTURES, help="with --smoke of a Mac app: run this half of it (default: the one that starts)")
    parser.add_argument("--installer", action="store_true",
                        help="also the installer: Setup.exe (Windows, Inno Setup) or AppImage (Linux); a Mac always makes its .dmg")
    parser.add_argument("--appimage-tools", type=Path, help="Linux: the folder with linuxdeploy and appimagetool")
    parser.add_argument("--game", type=Path, default=os.environ.get("MW1O_GAME"),
                        help="an original game folder for the first-run check (default MW1O_GAME; never packaged)")
    parser.add_argument("--setup-appid", help="a test build's stand-in AppId (GUID, capitals, no braces), the program's and the Setup's")
    options = parser.parse_args()
    if options.smoke:
        names = [PROGRAM + ".exe", PROGRAM, "Contents/MacOS/" + PROGRAM]
        executable = next((options.smoke / n for n in names if (options.smoke / n).is_file()), None)
        if not executable:
            parser.error(f"no {PROGRAM} program in {options.smoke}")
        smoke(executable.resolve(), options.game, options.arch)
    else:
        if not options.sdl or not options.label:
            parser.error("--sdl and --label are required to package")
        root = Path(__file__).resolve().parents[1]
        package(root, root / "build-package", options.sdl.resolve(), root / "dist", options.label, options.game,
                options.installer, options.appimage_tools, options.setup_appid)
