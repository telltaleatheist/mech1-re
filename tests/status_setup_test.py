"""The launcher contract on the built program (re-kit DESIGN.md):
`mechwarrior --status` prints one JSON line, exits 0, opens no window and
writes nothing; `mechwarrior --setup` exits 0 ready, 1 cancelled, 2 failed
(the reason as {"error": ...} on stdout) and never opens a picker in a hidden
run. With MW1O_GAME (and MW1O_BTECH_1990) a copy is set up from a folder and
the next --status finds it ready, and again through the kit's setup screen,
hidden and driven by its REKIT_SETUP_* hooks (MW1's theme, its log lines). Every run has its own player folder
(MECHWARRIOR_SAVE_DIRECTORY) in the work folder; nothing of the game is kept.
Prints names and counts only.

    status_setup_test.py --program build/mechwarrior --work build/status_setup_work
"""
import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tools", "package"))
import served_setup  # noqa: E402

failures = 0
WORK = None  # the test's own folder: every run's user folders inside it (BT-122)
# The user folders a run's program and the kit read (the kit's tests/own_home.h, user_vars).
USER_VARS = ("HOME", "USERPROFILE", "XDG_DATA_HOME", "XDG_CONFIG_HOME", "APPDATA", "LOCALAPPDATA") + \
    (("CFFIXED_USER_HOME",) if sys.platform == "darwin" else ())


def check(ok, what):
    global failures
    print(("ok   " if ok else "FAIL ") + what)
    if not ok:
        failures += 1


def tree(root):
    out = []
    for d, _, files in os.walk(root):
        out += [os.path.relpath(os.path.join(d, f), root) for f in files]
        out.append(os.path.relpath(d, root) + "/")
    return sorted(out)


def own_home(home):
    """Every user folder in USER_VARS at `home` (XDG_DATA_HOME at its share, XDG_CONFIG_HOME at its config)."""
    return {n: os.path.join(home, "share") if n == "XDG_DATA_HOME" else os.path.join(home, "config") if n == "XDG_CONFIG_HOME"
            else home for n in USER_VARS}


def guarded(env):
    """Refused, and the test stopped, when a run's user folder is missing or outside the test's folder."""
    work = os.path.normcase(os.path.realpath(WORK)) + os.sep
    out = [n for n in USER_VARS if not env.get(n) or not (os.path.normcase(os.path.realpath(env[n])) + os.sep).startswith(work)]
    if out:
        print("FAIL refused: %s outside the test's folder %s (BT-122)" % (", ".join("%s=%s" % (n, env.get(n, "(unset)")) for n in out), WORK))
        sys.exit(1)


def real_places():
    """The machine's own family folders, as the user's environment names them (before the sandbox)."""
    home = os.path.expanduser("~")
    if os.name == "nt":
        return [os.path.join(os.environ.get("APPDATA", ""), "BattleTech"),
                os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs", "BattleTech")]
    if sys.platform == "darwin":
        return [os.path.join(home, "Library", "Application Support", "BattleTech"), "/Applications/BattleTech",
                os.path.join(home, "Applications", "BattleTech")]
    return [os.path.join(os.environ.get("XDG_DATA_HOME") or os.path.join(home, ".local", "share"), "BattleTech"),
            os.path.join(home, "BattleTech")]


def look(places):
    out = {}
    for top in places:
        out[top] = os.path.isdir(top)
        for d, dirs, files in os.walk(top):
            for f in files + dirs:
                q = os.path.join(d, f)
                try:
                    s = os.lstat(q)
                    out[q] = (s.st_size, s.st_mtime_ns)
                except OSError:
                    out[q] = None
    return out


def run(program, args, env, timeout=60):
    guarded(env)
    t = time.monotonic()
    p = subprocess.run([program] + args, env=env, capture_output=True, text=True, timeout=timeout)
    return p, time.monotonic() - t


def then_play(program, args, env, timeout=60):
    """--setup --then-play (the menu's CHANGE): it plays once the setup is done, so it is stopped once its log, beside
    the saves, names the game files it plays from (or it has ended). The log's lines."""
    return start(program, ["--setup", "--then-play"] + args, env, timeout)


def start(program, args, env, timeout=60):
    """A start that plays (hidden, through the test's drivers), stopped once its log names the game files. The log's
    lines, then what it printed (the kit's setup screen says its steps on stdout). Without a save folder the log is the
    one under the run's HOME (a fresh sandbox's: the player's folder, wherever the platform puts it)."""
    if "MECHWARRIOR_SAVE_DIRECTORY" in env:
        log = os.path.join(env["MECHWARRIOR_SAVE_DIRECTORY"], "mechwarrior.log")
    else:
        log = os.path.join(env["HOME"], "no-log-yet")
    if os.path.exists(log):
        os.remove(log)
    guarded(env)
    printed = tempfile.TemporaryFile()
    p = subprocess.Popen([program] + args, env=env, stdout=printed, stderr=subprocess.STDOUT)
    end = time.monotonic() + timeout
    lines = []
    while time.monotonic() < end:
        done = p.poll() is not None
        if "MECHWARRIOR_SAVE_DIRECTORY" not in env:
            log = next((os.path.join(d, "mechwarrior.log") for d, _, fs in os.walk(env["HOME"]) if "mechwarrior.log" in fs), log)
        lines = open(log, errors="replace").read().splitlines() if os.path.exists(log) else []
        if done or any(l.startswith("setup: game files ") and not l.startswith("setup: game files into ") for l in lines):
            break
        time.sleep(0.2)
    if p.poll() is None:
        p.kill()
    p.wait()
    printed.seek(0)
    said = printed.read().decode("utf-8", "replace").splitlines()
    printed.close()
    return (open(log, errors="replace").read().splitlines() if os.path.exists(log) else lines) + said


def find_any_case(folder, name):
    for f in os.listdir(folder):
        if f.lower() == name.lower():
            return os.path.join(folder, f)
    return None


# The stamp the launcher reads in the program's file, and the record of where the program is. The start that plays is
# stopped by a configuration file that isn't there, before SDL is started: no window, no sound.
def stamps(a, work, base):
    def stamp(program):
        return set(re.findall(rb"MW3-PROGRAM-VERSION:([^\0]*)\0", open(program, "rb").read()))

    check(stamp(a.stamped) == {b"mw1r-v0.0.1"}, "the stamped program holds its tag")
    check(stamp(a.program) == ({a.tag.encode()} if a.tag else set()), "this build's program holds %s" % (a.tag or "no stamp"))

    shown = {}

    def start(name, program, args, hidden, **more):
        user = os.path.join(work, "record-" + name)
        os.makedirs(user)
        # The reason is shown to the player (src/SDL/SDLNotice.h): into a file here, so no box opens on Windows.
        notice = os.path.join(work, "notice-%s.txt" % name)
        env = dict(base, MECHWARRIOR_SAVE_DIRECTORY=user, MECHWARRIOR_TIMING_CONFIG=os.path.join(work, "absent.ini"),
                   MECHWARRIOR_NOTICE_FILE=notice, SDL_MAC_BACKGROUND_APP="1")
        env.update(more)
        if not hidden:
            env.pop("MW1O_HIDDEN"), env.pop("SDL_VIDEO_DRIVER")
        p, _ = run(program, args, env)
        shown[name] = open(notice, encoding="utf-8").read() if os.path.exists(notice) else None
        record = os.path.join(user, "rebuild-program.txt")
        return p.returncode, open(record, encoding="utf-8").read() if os.path.exists(record) else None

    absent = os.path.join(work, "no game here")
    code, text = start("plays", a.stamped, [absent], False)
    lines = (text or "").splitlines()
    check(code == 2 and len(lines) == 4 and lines[0].startswith("# ") and lines[1] == "game=mw1r" and lines[3] == "version=mw1r-v0.0.1"
          and lines[2].startswith("program=") and os.path.samefile(lines[2][8:], a.stamped), "a release's start records its program")
    check(start("hidden", a.stamped, [absent], True) == (2, None), "break: a hidden start records nothing")
    check(start("status", a.stamped, ["--status"], False) == (0, None), "break: --status records nothing")
    check(start("help", a.stamped, ["--help"], False) == (0, None), "break: --help records nothing")
    code, text = start("setup", a.stamped, ["--setup"], False)
    check(code == 2 and text is None, "break: --setup records nothing")
    check(start("served", a.stamped, ["--setup", "--describe"], False) == (0, None), "break: a served ask records nothing")
    # With a configuration that can be read, so the exit is the option's and not the configuration's.
    ini = os.path.join(work, "tick.ini")
    open(ini, "w").write("combat_tick_ms=60\n")
    for name, args in (("option", ["--no-such-option"]), ("version", ["--version"]), ("status x", ["--status", "x"]), ("late", [absent, "--no-such-option"]),
                       ("short", ["-x"]), ("help x", ["--help", "x"]), ("pilot", ["--support-pilot"])):
        user = os.path.join(work, "record-" + name)
        code, text = start(name, a.stamped, args, False, MECHWARRIOR_TIMING_CONFIG=ini)
        check(code == 2 and text is None and os.listdir(user) == [], "an unknown option (%s): exit 2, nothing written" % name)
        check("--help" in (shown[name] or ""), "and it is shown, with what to do")
    code, text = start("usage", a.stamped, ["a", "b", "c", "d"], False)
    check(code == 2 and text is None, "break: a start that is refused its arguments records nothing")
    p, _ = run(a.stamped, ["--no-such-option"], dict(base, MECHWARRIOR_SAVE_DIRECTORY=os.path.join(work, "record-hidden")))
    check(p.returncode == 2 and p.stdout == "" and "Usage: mw1r" in p.stderr and "--no-such-option" in p.stderr, "an unknown option prints the usage, on stderr")
    check(all(shown[n] is not None for n in ("plays", "usage", "option")), "a refused start shows its reason")
    check(shown["plays"] is not None and "absent.ini" in shown["plays"], "and what is wrong")
    check(all(shown[n] is None for n in ("hidden", "status", "help", "setup", "served")), "break: a hidden start, --status, --help, --setup and a served ask show nothing")
    # Paths with any character in them: the program's folder, the player's, a file it can't open.
    far = os.path.join(work, "Spiel \u00e9\u00df\u65e5\u672c")
    os.makedirs(far)
    copy = shutil.copy2(a.stamped, far)
    for f in os.listdir(os.path.dirname(a.stamped)):
        if f.lower().endswith(".dll"):
            shutil.copy2(os.path.join(os.path.dirname(a.stamped), f), far)
    code, text = start("far \u00e9\u65e5", copy, [absent], False, MECHWARRIOR_TIMING_CONFIG=os.path.join(far, "absent.ini"))
    lines = (text or "").splitlines()
    check(code == 2 and len(lines) == 4 and lines[2].startswith("program=") and os.path.samefile(lines[2][8:], copy),
          "a program and a player's folder with other characters: the record names the program in UTF-8")
    check(far in (shown["far \u00e9\u65e5"] or ""), "and the reason names the folder")
    if not a.tag:
        check(start("untagged", a.program, [absent], False) == (2, None), "break: a build that is no release records nothing")


def game_folder(a, work, base, game):
    """The game's folder L (rekit::game_location): a release in a package's own folder sets the original's files up in
    L/install and marks L as this game's; in a folder that holds other files they go to the player's folder's install/
    as before. The stamped program stands in for a release: a Mac app in a folder of its own, or a folder with its
    package's list of files (rebuild-files.sha256)."""
    def same(x, y):
        try:
            return os.path.samefile(x, y)
        except OSError:
            return False

    def package(name, extra=None):
        place = os.path.join(work, name)
        if sys.platform == "darwin":
            where = os.path.join(place, "MechWarrior 1 Rebuild.app", "Contents", "MacOS")
            os.makedirs(where)
            program = shutil.copy2(a.stamped, where)
        else:
            os.makedirs(place)
            program = shutil.copy2(a.stamped, place)
            for f in os.listdir(os.path.dirname(a.stamped)):
                if f.lower().endswith(".dll"):
                    shutil.copy2(os.path.join(os.path.dirname(a.stamped), f), place)
            with open(os.path.join(place, "rebuild-files.sha256"), "w", newline="\n") as m:
                for f in sorted(os.listdir(place)):
                    if f != "rebuild-files.sha256":
                        m.write("%s  %s\n" % (hashlib.sha256(open(os.path.join(place, f), "rb").read()).hexdigest(), f))
        if extra:
            open(os.path.join(place, extra), "w").write("the player's own\n")
        return place, program

    home = os.path.join(work, "gf-home")
    os.makedirs(home)
    env = dict(base, HOME=home, APPDATA=home, LOCALAPPDATA=home, XDG_DATA_HOME=os.path.join(home, "share"), CFFIXED_USER_HOME=home,
               MECHWARRIOR_SETUP_PICK=game)
    place, program = package("Game Place")
    user = os.path.join(work, "gf-user")
    p, _ = run(program, ["--setup"], dict(env, MECHWARRIOR_SAVE_DIRECTORY=user))
    install = os.path.join(place, "install")
    check(p.returncode == 0 and os.path.isfile(os.path.join(install, "BTECH.EXE")) and not os.path.exists(os.path.join(user, "install")),
          "a release in its package's folder sets the files up in that folder's install/, not the player's (%d)" % p.returncode)
    check("setup: the game's folder: %s (" % place in p.stderr, "and logs the game's folder and why")
    mark = os.path.join(place, "rebuild-game-folder.txt")
    check(os.path.isfile(mark) and "game=mw1r\n" in open(mark).read(), "the game's folder is marked as mw1r's")
    ini = os.path.join(user, "MechWarrior.ini")
    said = open(ini).read() if os.path.exists(ini) else ""
    check(any(l.startswith("game_folder=") and same(l[len("game_folder="):].strip(), install) for l in said.splitlines()),
          "MechWarrior.ini's game_folder names it")
    p, _ = run(program, ["--status"], dict(env, MECHWARRIOR_SAVE_DIRECTORY=user))
    st = json.loads(p.stdout.strip().splitlines()[-1]) if p.stdout.strip() else {}
    where = st.get("files", {}).get("where", "")
    check(st.get("files", {}).get("state") == "ready" and where and same(where, install), "--status: ready, where = L/install")
    record = os.path.join(home, "Library", "Application Support") if sys.platform == "darwin" else \
        home if sys.platform == "win32" else os.path.join(home, "share")
    record = os.path.join(record, "BattleTech", "battletech-root.txt")
    check(not os.path.exists(record), "break: a game's folder outside a BattleTech folder records no family folder")
    family, program = package(os.path.join("Family", "BattleTech", "MechWarrior 1 Rebuild"))
    p, _ = run(program, ["--setup"], dict(env, MECHWARRIOR_SAVE_DIRECTORY=os.path.join(work, "gf-family")))
    said = open(record).read() if os.path.exists(record) else ""
    check(p.returncode == 0 and os.path.isfile(os.path.join(family, "install", "BTECH.EXE")) and
          any(l.startswith("root=") and same(l[5:].strip(), os.path.dirname(family)) for l in said.splitlines()),
          "one inside a BattleTech folder records it as the family folder (%s)" % said.strip().replace("\n", "; "))
    other, program = package("Other Place", extra="notes.txt")
    user = os.path.join(work, "gf-other")
    p, _ = run(program, ["--setup"], dict(env, MECHWARRIOR_SAVE_DIRECTORY=user))
    check(p.returncode == 0 and os.path.isfile(os.path.join(user, "install", "BTECH.EXE")) and not os.path.exists(os.path.join(other, "install"))
          and not os.path.exists(os.path.join(other, "rebuild-game-folder.txt")),
          "break: a package's folder holding other files: the player's folder's install/, the folder neither filled nor marked (%d)" % p.returncode)
    check("holds other files" in p.stderr, "and the log says why")
    p, _ = run(a.program, ["--setup"], dict(env, MECHWARRIOR_SAVE_DIRECTORY=os.path.join(work, "gf-dev")))
    check(p.returncode == 0 and os.path.isfile(os.path.join(work, "gf-dev", "install", "BTECH.EXE")),
          "break: a build that is no release: the player's folder's install/ (%d)" % p.returncode)

    # An earlier copy this setup made in the player's folder's install/ moves once into the game's folder's install/.
    # The development build stands in for the earlier release that set it up there.
    def earlier(name, remember=None, marker=True):
        user = os.path.join(work, name)
        p, _ = run(a.program, ["--setup"], dict(env, MECHWARRIOR_SAVE_DIRECTORY=user))
        old = os.path.join(user, "install")
        if not marker:
            os.remove(os.path.join(old, "mechwarrior-install.txt"))
        if remember:
            ini = os.path.join(user, "MechWarrior.ini")
            lines = [l for l in open(ini).read().splitlines() if not l.startswith("game_folder=")]
            open(ini, "w", newline="\n").write("\n".join(lines + ["game_folder=" + remember]) + "\n")
        return user, old, p.returncode == 0 and os.path.isfile(os.path.join(old, "BTECH.EXE"))

    def ini_folder(user):
        ini = os.path.join(user, "MechWarrior.ini")
        for l in (open(ini).read().splitlines() if os.path.exists(ini) else []):
            if l.startswith("game_folder="):
                return l[len("game_folder="):].strip()
        return ""

    unpicked = {k: v for k, v in env.items() if k != "MECHWARRIOR_SETUP_PICK"}
    user, old, made = earlier("gf-move")
    remembered = ini_folder(user)
    check(made and same(remembered, old), "an earlier copy in the player's folder's install/, remembered (%s)" % remembered)
    place, program = package("Move Place")
    log = start(program, [], dict(unpicked, MECHWARRIOR_SAVE_DIRECTORY=user))
    install = os.path.join(place, "install")
    check(os.path.isfile(os.path.join(install, "BTECH.EXE")) and os.path.isfile(os.path.join(install, "mechwarrior-install.txt"))
          and not os.path.exists(old), "a release started with a game's folder moves it into L/install, the old one gone")
    check(any(l.startswith("setup: moved the game files from ") for l in log) and
          any(l.startswith("setup: game files ") and same(l[len("setup: game files "):].strip(), install) for l in log),
          "logs the move and plays from L/install")
    check(same(ini_folder(user), install), "game_folder now names L/install (%s)" % ini_folder(user))
    check(os.path.isfile(os.path.join(place, "rebuild-game-folder.txt")), "and L is marked as the game's")
    p, _ = run(program, ["--status"], dict(unpicked, MECHWARRIOR_SAVE_DIRECTORY=user))
    st = json.loads(p.stdout.strip().splitlines()[-1]) if p.stdout.strip() else {}
    check(st.get("files", {}).get("state") == "ready" and same(st.get("files", {}).get("where", ""), install),
          "--status after it: ready in L/install")
    # A copy missing a file the program opens (finding 2) is never played: a hidden start fails, saying why.
    cockpit = find_any_case(install, "COCKPIT.BMP")
    os.rename(cockpit, cockpit + ".kept")
    log = start(program, [], dict(unpicked, MECHWARRIOR_SAVE_DIRECTORY=user, MW1O_HIDDEN="1"))
    check(not any(l.startswith("setup: game files ") for l in log) and
          any("can't be played" in l and "COCKPIT.BMP" in l for l in log),
          "a data file missing (COCKPIT.BMP): a hidden start doesn't play, the log says why (%s)" %
          next((l for l in log if "COCKPIT" in l or "No copy" in l), "no line"))
    log = os.path.join(user, "mechwarrior.log")
    if os.path.exists(log):
        os.remove(log)
    p, _ = run(program, [], dict(unpicked, MECHWARRIOR_SAVE_DIRECTORY=user, REKIT_SETUP_FRAMES="30", SDL_VIDEO_DRIVER="dummy"))
    said = p.stdout + (open(log, errors="replace").read() if os.path.exists(log) else "")  # a start logs to the file
    shown = [l for l in said.splitlines() if l.startswith("setup: screen files: ")]
    check(shown and "QUIT" in shown[0] and "PLAY" not in shown[0] and "setup: game files " not in said,
          "a start with a player (a check's screen): the setup opens on it without PLAY (%s)" % (shown[0] if shown else "no screen"))
    p, _ = run(program, ["--status"], dict(unpicked, MECHWARRIOR_SAVE_DIRECTORY=user))
    st = json.loads(p.stdout.strip().splitlines()[-1]) if p.stdout.strip() else {}
    check(st.get("files", {}).get("state") == "incomplete" and "COCKPIT.BMP" in json.dumps(st),
          "--status: incomplete, naming it (%s)" % st.get("files", {}))
    os.rename(cockpit + ".kept", cockpit)

    user, old, made = earlier("gf-own", remember=game)
    place, program = package("Own Place")
    log = start(program, [], dict(unpicked, MECHWARRIOR_SAVE_DIRECTORY=user))
    check(made and os.path.isfile(os.path.join(old, "BTECH.EXE")) and not os.path.exists(os.path.join(place, "install")) and
          same(ini_folder(user), game) and not any("moved the game files" in l for l in log),
          "break: the player's own copy in use (game_folder elsewhere): the earlier install/ stays, nothing moved")

    user, old, made = earlier("gf-unmarked", marker=False)
    place, program = package("Unmarked Place")
    log = start(program, [], dict(unpicked, MECHWARRIOR_SAVE_DIRECTORY=user))
    check(made and os.path.isfile(os.path.join(old, "BTECH.EXE")) and not os.path.isfile(os.path.join(place, "install", "BTECH.EXE")) and
          not any("moved the game files" in l for l in log),
          "break: an install/ this setup didn't make (no mechwarrior-install.txt): not moved")


def found_first_run(a, work, base, game):
    """A first start with a copy already on this computer (a stand-in home's MechWarrior folder), nothing chosen yet and
    no click: the kit's own first-start search finds it and sets it up at once, with no confirm, and the game plays
    from it. (Before, the game's own search handed the find to the screen to look at, with INSTALL to press.)"""
    home = os.path.join(work, "ff-home")
    copy = os.path.join(home, "MechWarrior")
    shutil.copytree(game, copy)
    user = os.path.join(work, "ff-user")
    env = {k: v for k, v in base.items() if k != "MECHWARRIOR_SETUP_PICK"}
    env.update(HOME=home, APPDATA=home, LOCALAPPDATA=home, XDG_DATA_HOME=os.path.join(home, "share"), CFFIXED_USER_HOME=home,
               MECHWARRIOR_SAVE_DIRECTORY=user, SDL_VIDEO_DRIVER="dummy", REKIT_SETUP_FRAMES="200000")
    lines = start(a.program, [], env, timeout=120)
    at = [l[len("setup: start: a copy found at "):].strip() for l in lines if l.startswith("setup: start: a copy found at ")]
    install = os.path.join(user, "install")
    check(at and os.path.samefile(at[0], copy), "a first start: the kit's search finds the copy (%s)" % (at[0] if at else "not said"))
    plays = [l[len("setup: game files "):].strip() for l in lines
             if l.startswith("setup: game files ") and not l.startswith("setup: game files into ")]
    check(not any(l.startswith("setup: screen confirm") for l in lines) and os.path.isfile(os.path.join(install, "BTECH.EXE")) and
          plays and os.path.exists(plays[0]) and os.path.samefile(plays[0], install),
          "set up at once, no confirm, and it plays from the copy set up (%s)" % (plays[0] if plays else "never played"))
    # After a chosen folder went missing, the search's find is offered first: the confirm, to copy in or pass over.
    gone = os.path.join(work, "ff-gone")
    os.makedirs(gone)
    open(os.path.join(gone, "MechWarrior.ini"), "w").write("game_folder=" + os.path.join(work, "ff-moved-away") + "\n")
    said = "\n".join(start(a.program, [], dict(env, MECHWARRIOR_SAVE_DIRECTORY=gone, REKIT_SETUP_FRAMES="60"), timeout=120))
    check("setup: screen confirm" in said and "setup: start: a copy found at" not in said and
          not os.path.exists(os.path.join(gone, "install")),
          "break: the chosen folder gone: the find is offered (the confirm), nothing set up unasked")


# An earlier Setup's folder no uninstaller points to (src/Setup/OldInstalls.h): a plain start that plays clears a twin
# of one, named by MECHWARRIOR_OLD_INSTALL_FOLDERS, before it looks for the game; a run naming only its save folder
# looks at none. No game is needed: the hidden start ends at the setup it can't show. The twins are outside the
# program's folder (the work folder is in the build's, which the kit never clears as an earlier one).
def old_installs(a, work, base):
    with tempfile.TemporaryDirectory(prefix="mw1r-old-installs-") as twins:
        old_installs_in(a, work, base, twins)


def old_installs_in(a, work, base, twins):
    def twin(name):
        folder = os.path.join(twins, name, "MechWarrior 1 Rebuild")
        os.makedirs(os.path.join(folder, "data"))
        files = {"mw1r.exe": b"an earlier program", os.path.join("data", "hub.json"): b"{}"}
        for f, data in files.items():
            open(os.path.join(folder, f), "wb").write(data)
        open(os.path.join(folder, "unins000.dat"), "wb").write(b"inno")
        open(os.path.join(folder, "rebuild-files.sha256"), "w", newline="\n").write(
            "".join("%s  %s\n" % (hashlib.sha256(d).hexdigest(), f.replace(os.sep, "/")) for f, d in files.items()))
        return folder

    folder = twin("named")
    env = dict(base, MECHWARRIOR_SAVE_DIRECTORY=os.path.join(work, "user-old"), MECHWARRIOR_OLD_INSTALL_FOLDERS=folder)
    out = start(a.program, [], env)
    said = [l for l in out if l.startswith("setup: The earlier MechWarrior 1 Rebuild folder ")]
    check(not os.path.exists(folder) and len(said) == 1 and said[0].endswith(" was removed."),
          "a start that plays removes an earlier Setup's folder (%s)" % (said[0][7:] if said else "not said"))
    if not said:
        print("\n".join("     " + l for l in out[-12:]))
    left = twin("unnamed")
    out = start(a.program, [], dict(env, MECHWARRIOR_OLD_INSTALL_FOLDERS=""))
    check(os.path.exists(os.path.join(left, "mw1r.exe")) and not any("The earlier" in l for l in out),
          "break: a run that names its save folder only looks at no folder of the machine's")
    home = os.path.join(work, "home-old-installs")  # a fresh one: no save folder named, the player's folder under it
    os.makedirs(os.path.join(home, "share"))
    out = start(a.program, [], dict(base, RE_KIT_TEST="1", MECHWARRIOR_OLD_INSTALL_FOLDERS="", HOME=home, APPDATA=home,
                                    LOCALAPPDATA=home, XDG_DATA_HOME=os.path.join(home, "share"), CFFIXED_USER_HOME=home))
    check(os.path.exists(os.path.join(left, "mw1r.exe")) and
          "setup: old installs: none looked at (a check names no folders)" in out and not any("The earlier" in l for l in out),
          "break: a check (RE_KIT_TEST) without its own save folder looks at no folder of the machine's")
    under = {"win32": [], "darwin": ["Library", "Application Support"]}.get(sys.platform, ["share"])
    mine = os.path.join(home, *under, "BattleTech", "MechWarrior 1 Rebuild")
    check(os.path.isdir(mine), "a check without its own save folder keeps its player's folder in the check's home (BT-149): " + mine)


def copies_in_reach(program):
    """The game copies the setup's search would find beside the program (rekit::install_candidates, find_install):
    its folder and the one above, each and their folders looked into two levels down. A copy left there (another
    work folder's) answers the screens in its place, so the run says where it is and stops. Only a real one counts:
    the revisions given (MW1O_BTECH_1990, MW1O_BTECH_REFERENCE) by their SHA-256, else any BTECH.EXE of 100 KB or
    more (the checks' stand-ins are a few bytes, and the program takes no revision it doesn't know)."""
    known = set()
    for k in ("MW1O_BTECH_1990", "MW1O_BTECH_REFERENCE"):
        if os.environ.get(k) and os.path.isfile(os.environ[k]):
            known.add(hashlib.sha256(open(os.environ[k], "rb").read()).hexdigest())

    def real(path):
        try:
            if known:
                return hashlib.sha256(open(path, "rb").read()).hexdigest() in known
            return os.path.getsize(path) >= 100000
        except OSError:
            return False

    found = []
    for place in dict.fromkeys([os.path.dirname(os.path.abspath(program)), os.path.dirname(os.path.dirname(os.path.abspath(program)))]):
        try:
            subs = sorted(os.path.join(place, d) for d in os.listdir(place) if not d.startswith(".") and os.path.isdir(os.path.join(place, d)))
        except OSError:
            continue
        for top in [place] + subs:
            level = [top]
            for depth in range(3):
                nxt = []
                for f in level:
                    try:
                        names = os.listdir(f)
                    except OSError:
                        continue
                    if any(n.lower() == "btech.exe" and real(os.path.join(f, n)) for n in names):
                        found.append(f)
                        continue
                    if depth < 2:
                        nxt += sorted(os.path.join(f, n) for n in names if os.path.isdir(os.path.join(f, n)) and not os.path.islink(os.path.join(f, n)))
                level = nxt
    return sorted(set(found))


def main():
    # What the program answers may hold any character, and a Windows log's code page doesn't.
    sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace")
    ap = argparse.ArgumentParser()
    ap.add_argument("--program", required=True)
    ap.add_argument("--stamped", required=True, help="the same program built with the tag mw1r-v0.0.1")
    ap.add_argument("--tag", default="", help="the release tag --program was built with, if any")
    ap.add_argument("--work", required=True)
    a = ap.parse_args()
    work = os.path.abspath(a.work)
    shutil.rmtree(work, ignore_errors=True)  # the test's own folder
    os.makedirs(work)
    global WORK
    WORK = work
    real = real_places()
    real_before = look(real)
    base = dict(os.environ)
    for k in ("MECHWARRIOR_SAVE_DIRECTORY", "MECHWARRIOR_SETUP_PICK", "REKIT_SETUP_FRAMES", "REKIT_SETUP_GO",
              "REKIT_SETUP_FIND", "REKIT_SETUP_PICKER", "REKIT_SETUP_FILES_TO", "REKIT_SETUP_SHOT"):
        base.pop(k, None)
    base["MW1O_HIDDEN"] = "1"
    # No run sees the machine's own folders: the player's folder, the family's settings and records, the shared
    # originals all follow HOME (APPDATA, LOCALAPPDATA, USERPROFILE on Windows; CFFIXED_USER_HOME for the Mac's own
    # lookups). Runs that want an empty home of their own still set theirs. guarded() refuses a run that leaves one out.
    sandbox = os.path.join(work, "sandbox-home")
    os.makedirs(os.path.join(sandbox, "share"))
    base.update(own_home(sandbox))
    near = copies_in_reach(a.program)
    check(not near, "no copy of the game is in the search's reach of the program%s" %
          ("" if not near else ": " + ", ".join(near) + " (move it away from the build's folder and its parent)"))
    if near:
        return 1
    base["SDL_VIDEO_DRIVER"] = "offscreen"
    base["SDL_AUDIO_DRIVER"] = "dummy"

    # --status with an empty home: one JSON line, exit 0, nothing written, fast.
    home = os.path.join(work, "home")
    os.makedirs(home)
    env = dict(base, **own_home(home))
    before = tree(work)
    p, took = run(a.program, ["--status"], env)
    lines = [l for l in p.stdout.splitlines() if l.strip()]
    check(p.returncode == 0, "--status exits 0")
    check(len(lines) == 1, "--status prints one line (%d)" % len(lines))
    st = json.loads(lines[0]) if len(lines) == 1 else {}
    check(st.get("kit") == 1 and st.get("game") == "mech1", "--status: kit 1, game mech1")
    check(st.get("files", {}).get("state") in ("missing", "ready", "incomplete"), "--status: a state")
    check(st.get("setup") == 2, "--status: the setup is served, --shared too (setup 2)")
    check("story import" in st.get("first_run", {}).get("pending", []), "--status: the story import pending")
    check(tree(work) == before, "break: --status wrote nothing (no player folder, no log)")
    check(took < 5, "--status answered in %.2f s" % took)

    # --setup in a hidden run, nothing picked: failed, the reason as JSON, no picker.
    user = os.path.join(work, "user-a")
    env = dict(base, MECHWARRIOR_SAVE_DIRECTORY=user)
    p, _ = run(a.program, ["--setup"], env)
    check(p.returncode == 2, "break: hidden --setup with nothing picked exits 2 (%d)" % p.returncode)
    check('{"error": ' in p.stdout, "hidden --setup says why as JSON")

    # A pick that is not the game: failed.
    notgame = os.path.join(work, "notgame")
    os.makedirs(notgame)
    open(os.path.join(notgame, "README.TXT"), "w").write("x")
    p, _ = run(a.program, ["--setup"], dict(env, MECHWARRIOR_SETUP_PICK=notgame))
    check(p.returncode == 2 and '{"error": ' in p.stdout, "break: a pick that is not the game exits 2")
    check(not os.path.exists(os.path.join(user, "install")), "break: nothing installed from it")

    # The setup screen, hidden: MW1's header and theme; no picker (unattended), a check's answer stands in.
    # FIND's search finds nothing; the screen on SDL's dummy driver (offscreen needs GL for a window on a Mac).
    alone = dict(own_home(home), SDL_VIDEO_DRIVER="dummy")
    screen = dict(env, **alone, REKIT_SETUP_FRAMES="5", REKIT_SETUP_FIND="1", REKIT_SETUP_GO="1",
                  REKIT_SETUP_PICKER="path:" + os.path.join(notgame, "README.TXT"))
    p, _ = run(a.program, ["--setup"], screen)
    out = p.stdout.splitlines()
    check(p.returncode == 1, "break: the screen with a pick that is not the game ends cancelled (%d)" % p.returncode)
    check("setup: screen files: PICK A FILE, PICK A FOLDER, SEARCH AGAIN, QUIT" in out and "setup: header MECHWARRIOR 1" in out,
          "the screen's log: the files screen (no copy found), MW1's header")
    check("setup: the file picker asked for" in out and not any(l.startswith("setup: screen confirm") for l in out),
          "break: not the game, not offered")
    check("setup: font the kit's Saira Condensed Bold" in out and not any("not used" in l for l in out),
          "the kit's face, and no theme item of MW1's left unused")
    check(not os.path.exists(os.path.join(user, "install")), "break: nothing installed from the screen either")
    kit_words = "No copy of MechWarrior 1 was found in"
    check(any(kit_words in l for l in out), "break: no recognise answer: the kit's sentence")
    # What the recogniser knows a pick to be is said on the screen, plain.
    fake = os.path.join(work, "fakebtech")
    os.makedirs(fake)
    open(os.path.join(fake, "BTECH.EXE"), "wb").write(b"x" * 1000)
    p, _ = run(a.program, ["--setup"], dict(screen, REKIT_SETUP_PICKER="path:" + os.path.join(fake, "BTECH.EXE")))
    out = p.stdout.splitlines()
    said = [l for l in out if "BTECH.EXE was found there, but it is a revision this program doesn't know" in l]
    check(p.returncode == 1 and said and not any(kit_words in l for l in out), "an unknown BTECH.EXE is named on the screen")
    p, _ = run(a.program, ["--setup"], dict(env, MECHWARRIOR_SETUP_PICK=fake))
    check(p.returncode == 2 and "a revision this program doesn't know" in p.stdout, "a scripted pick of it says so too")

    old_installs(a, work, base)

    # The file check, on a copy with nothing but the two programs of the game: said, and the player goes on.
    game = os.environ.get("MW1O_GAME")
    btech = os.environ.get("MW1O_BTECH_1990")
    if game and btech:
        pick = os.path.join(work, "pick", "MECHWAR")
        os.makedirs(pick)
        shutil.copyfile(btech, os.path.join(pick, "BTECH.EXE"))
        shutil.copyfile(find_any_case(game, "MW_MAIN.EXE"), os.path.join(pick, "MW_MAIN.EXE"))
        user = os.path.join(work, "user-b")
        env = dict(base, MECHWARRIOR_SAVE_DIRECTORY=user)
        p, _ = run(a.program, ["--setup"], dict(env, MECHWARRIOR_SETUP_PICK=os.path.join(pick, "BTECH.EXE")))
        check(p.returncode == 0, "--setup from a pick of BTECH.EXE exits 0 (%d)" % p.returncode)
        check("setup: files: missing: " in p.stdout and "It can't be played without them: choose another copy." in p.stderr,
              "a scripted pick's missing files are logged and said, and it is installed all the same")
        install = os.path.join(user, "install")
        check(os.path.isfile(os.path.join(install, "BTECH.EXE")), "the copy is in the player's folder's install")
        check(os.path.isfile(os.path.join(pick, "BTECH.EXE")), "the player's original is left as it was")
        ini = open(os.path.join(user, "MechWarrior.ini")).read() if os.path.exists(os.path.join(user, "MechWarrior.ini")) else ""
        check("game_folder=" in ini, "game_folder saved to MechWarrior.ini")
        before = tree(work)
        p, took = run(a.program, ["--status"], env)
        st = json.loads(p.stdout.strip().splitlines()[-1]) if p.stdout.strip() else {}
        files = st.get("files", {})
        check(files.get("state") == "incomplete" and os.path.normcase(os.path.normpath(files.get("where", ""))) ==
              os.path.normcase(os.path.normpath(install)), "--status after the setup: incomplete (files missing), where = the install")
        check(files.get("data") == "1990-01-22", "--status: the revision")
        check(p.stdout.count("\n") == 1 and files.get("missing") == ["files the game needs are missing: MW_EGA.EXE, 6X6.FNT, FOX88.FNT and 114 more"],
              "--status: what is missing, named (%s)" % files.get("missing"))
        check(tree(work) == before, "break: --status wrote nothing after a setup either")
        check(took < 1.0, "--status found the game in %.2f s (< 1 s)" % took)

        # Choosing again: what is amiss with the copy in use, and a pick of it stays on the find screen.
        again = dict(env, **alone, REKIT_SETUP_FRAMES="60", REKIT_SETUP_FIND="1", REKIT_SETUP_GO="1",
                     REKIT_SETUP_PICKER="path:" + os.path.join(install, "BTECH.EXE"))
        p, _ = run(a.program, ["--setup"], again)
        out = p.stdout.splitlines()
        check(any(l.startswith("setup: notice The files in use: Missing: MW_EGA.EXE, 6X6.FNT, FOX88.FNT and 114 more.") for l in out),
              "the screen says what is amiss with the files in use")
        check(p.returncode == 1 and "setup: status Those are the files in use. Pick another copy." in out and
              not any(l.startswith("setup: screen confirm") for l in out), "a pick of the copy in use stays on the find screen (%d)" % p.returncode)

        # Another copy in use: a pick of the player's own goes back to it; a pick of that other one stays.
        ini = os.path.join(user, "MechWarrior.ini")
        text = open(ini).read()
        open(ini, "w").write(re.sub(r"(?m)^game_folder=.*$", lambda m: "game_folder=" + pick, text))
        p, _ = run(a.program, ["--setup"], dict(again, REKIT_SETUP_PICKER="path:" + os.path.join(pick, "BTECH.EXE")))
        check(p.returncode == 1 and "setup: status Those are the files in use. Pick another copy." in p.stdout.splitlines(),
              "another copy in use, picked: stays on the find screen (%d)" % p.returncode)
        p, _ = run(a.program, ["--setup"], again)
        check(p.returncode == 0 and "Those are the files in use" not in p.stdout and
              os.path.normpath(install) in os.path.normpath(open(ini).read()), "the player's own copy, picked: switched to (%d)" % p.returncode)

        # The menu's CHANGE: --setup --then-play, the files in use after it. Set up again: the game plays the new
        # files; cancelled or failed: the ones it had (that folder, else the remembered one).
        # From here the copy in use is whole: a copy with files missing is never played.
        for f in os.listdir(game):
            if os.path.isfile(os.path.join(game, f)) and not find_any_case(install, f):
                shutil.copyfile(os.path.join(game, f), os.path.join(install, f.upper()))
        play = dict(env, **alone, SDL_AUDIO_DRIVER="dummy")
        had = "setup: game files " + install
        out = then_play(a.program, [install], play)
        check("setup: cancelled; the game starts with the files it had" in out and had in out,
              "then-play, cancelled (no player): the game starts with the files it had")
        out = then_play(a.program, [install], dict(play, MECHWARRIOR_SETUP_PICK=os.path.join(notgame, "README.TXT")))
        check("setup: failed; the game starts with the files it had" in out and had in out,
              "then-play, a pick that isn't the game: the game starts with the files it had")
        out = then_play(a.program, [], play)
        check("setup: cancelled; the game starts with the files it had" in out and had in out,
              "then-play with no folder given, cancelled: the remembered folder")
        text = open(ini).read()
        open(ini, "w").write(re.sub(r"(?m)^game_folder=.*$", lambda m: "game_folder=" + pick, text))
        out = then_play(a.program, [pick], dict(again, SDL_AUDIO_DRIVER="dummy"))
        check(had in out and not any("the files it had" in l for l in out) and
              os.path.normpath(install) in os.path.normpath(open(ini).read()),
              "then-play, another copy picked on the screen: the game starts with it, remembered")
        p, _ = run(a.program, ["--setup", "--then-play", install, "more"], env)
        check(p.returncode == 2 and "more arguments than it knows" in p.stderr, "then-play with more words: refused (%d)" % p.returncode)

        # The same copy through the setup screen (hidden): found, offered, installed; and into a picked folder.
        user = os.path.join(work, "user-c")
        env = dict(base, MECHWARRIOR_SAVE_DIRECTORY=user)
        screen = dict(env, **alone, REKIT_SETUP_FRAMES="200", REKIT_SETUP_FIND="1", REKIT_SETUP_GO="1",
                      REKIT_SETUP_PICKER="path:" + os.path.join(pick, "BTECH.EXE"))
        p, _ = run(a.program, ["--setup"], screen)
        out = p.stdout.splitlines()
        check(p.returncode == 0, "the screen: --setup exits 0 (%d)" % p.returncode)
        check("setup: screen confirm: MECHWAR, INSTALL, CHANGE FOLDER, BACK" in out and
              "setup: work: INSTALLING MECHWARRIOR 1" in out, "the screen's log: offered, then installing")
        check(any(l.startswith("setup: found plate: ") and "MechWarrior 1 (1990-01-22). 117 files missing: the first start can't import the story, and more. "
                  "It can't be played without them." in l for l in out),
              "the screen's offer says what is missing, in short")
        check(any(" files copied into " in l and "Missing: MW_EGA.EXE, 6X6.FNT, FOX88.FNT and 114 more." in l for l in out),
              "and so does what it says when it is set up")
        check(os.path.isfile(os.path.join(user, "install", "BTECH.EXE")), "the screen's copy in the player's folder")
        games = os.path.join(work, "games")
        os.makedirs(os.path.join(games, "something else"))
        user = os.path.join(work, "user-d")
        p, _ = run(a.program, ["--setup"], dict(screen, MECHWARRIOR_SAVE_DIRECTORY=user, REKIT_SETUP_FILES_TO=games))
        folder = os.path.join(games, "MechWarrior 1 Rebuild")
        mark = os.path.join(folder, "rebuild-game-folder.txt")
        check(p.returncode == 0 and os.path.isfile(os.path.join(folder, "install", "BTECH.EXE")),
              "CHANGE FOLDER: a folder of the game's own made in a pick holding other things (%d)" % p.returncode)
        check(os.path.isfile(mark) and "\ngame=mw1r\n" in open(mark).read(), "its mark: game=mw1r")
        check(os.listdir(os.path.join(games, "something else")) == [], "what was there is left as it was")
    else:
        print("skip the game parts: MW1O_GAME and MW1O_BTECH_1990 not both set")

    # The setup as the launcher asks for it, through pipes.
    skipped = 0
    for passed, what in served_setup.checks(a.program, base, os.path.join(work, "served"), game if game and btech else None):
        if passed is None:
            print("skip served: " + what)
            skipped += 1
        else:
            check(passed, "served: " + what)
    print("served: %d parts skipped" % skipped)

    stamps(a, work, base)
    if os.environ.get("MW1O_GAME"):
        game_folder(a, work, base, os.environ["MW1O_GAME"])
        found_first_run(a, work, base, os.environ["MW1O_GAME"])

    shutil.rmtree(work, ignore_errors=True)
    real_after = look(real)
    moved = sorted(q for q in set(real_before) | set(real_after) if real_before.get(q, "none") != real_after.get(q, "none"))
    for q in moved[:20]:
        print("  a real place changed: %s" % q)
    check(not moved, "break: no real family folder made, changed or removed (%d entries in %s)" % (len(real_before), ", ".join(real)))
    print("%s (%d failed)" % ("FAILED" if failures else "passed", failures))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
