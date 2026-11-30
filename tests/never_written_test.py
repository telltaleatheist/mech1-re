#!/usr/bin/env python3
"""The game's files are never written (plan: the write folder is the player's own).

    never_written_test.py --port BUILD/mechwarrior --work DIR

The original saved into its own folder; the port sends every write to the player's folder. This proves it on a
copy of MW1O_GAME that anything may write to (read_only_install proves play without the rights; this proves no write
is even tried): the story's import, a save and the load menu (the options trace), a campaign step (an offer taken:
campaign_contract) and a battle with its return (combat_retreat), each against its golden, and then a plain start
that plays from the copy as the remembered game folder (MechWarrior.ini game_folder), stopped once it names the
files. Before and after, every file and folder in the copy's parent folder is listed with its size, SHA-256 and
modification time: they must be the same, nothing added and nothing gone. Names and counts only.

Skipped (77) without MW1O_GAME.
"""
import argparse, hashlib, os, shutil, subprocess, sys, tempfile, time

SKIP = 77
TRACES = ["options", "campaign_contract", "combat_retreat"]


def listing(root):
    """Every entry under `root`, relative: (kind, size, SHA-256, mtime_ns); folders by kind and mtime only."""
    out = {}
    for folder, dirs, files in os.walk(root):
        for d in dirs:
            p = os.path.join(folder, d)
            out[os.path.relpath(p, root)] = ("dir", 0, "", os.stat(p).st_mtime_ns)
        for f in files:
            p = os.path.join(folder, f)
            with open(p, "rb") as h:
                digest = hashlib.sha256(h.read()).hexdigest()
            st = os.stat(p)
            out[os.path.relpath(p, root)] = ("file", st.st_size, digest, st.st_mtime_ns)
    return out


def changes(before, after):
    added = sorted(set(after) - set(before))
    gone = sorted(set(before) - set(after))
    changed = sorted(n for n in set(before) & set(after) if before[n] != after[n])
    return added, gone, changed


def start(port, user, timeout=120):
    """A plain start (no folder given): plays from game_folder, stopped once the log names the game files."""
    # On a home of its own (status_setup's rule): the family's settings and records follow HOME, never the machine's.
    home = os.path.join(os.path.dirname(user), "home")
    os.makedirs(os.path.join(home, "share"), exist_ok=True)
    env = dict(os.environ, MECHWARRIOR_SAVE_DIRECTORY=user, MW1O_HIDDEN="1", SDL_VIDEO_DRIVER="dummy",
               SDL_AUDIO_DRIVER="dummy", SDL_MAC_BACKGROUND_APP="1", RE_KIT_TEST="1", HOME=home, APPDATA=home,
               LOCALAPPDATA=home, XDG_DATA_HOME=os.path.join(home, "share"), CFFIXED_USER_HOME=home)
    env.pop("MECHWARRIOR_SETUP_PICK", None)
    log = os.path.join(user, "mechwarrior.log")
    printed = tempfile.TemporaryFile()
    p = subprocess.Popen([port], env=env, stdout=printed, stderr=subprocess.STDOUT, cwd=user)
    end = time.monotonic() + timeout
    lines = []
    while time.monotonic() < end and p.poll() is None:
        lines = open(log, errors="replace").read().splitlines() if os.path.exists(log) else []
        if any(l.startswith("setup: game files ") and not l.startswith("setup: game files into ") for l in lines):
            break
        time.sleep(0.2)
    if p.poll() is None:
        p.kill()
    p.wait()
    printed.close()
    return open(log, errors="replace").read().splitlines() if os.path.exists(log) else lines


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", required=True)
    ap.add_argument("--work", required=True)
    a = ap.parse_args()
    source = os.environ.get("MW1O_GAME")
    if not source or not os.path.isdir(source) or not os.path.exists(a.port):
        print("skipped: set MW1O_GAME and build the port")
        return SKIP
    work = os.path.abspath(a.work)
    shutil.rmtree(work, ignore_errors=True)
    holder = os.path.join(work, "player")  # the copy's parent: a file written beside it counts too
    game = os.path.join(holder, "MECHWAR")
    shutil.copytree(source, game)
    failures = 0

    def check(ok, what):
        nonlocal failures
        failures += 0 if ok else 1
        print(("ok   " if ok else "FAIL ") + what)

    try:
        before = listing(holder)
        tool = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tools", "trace", "check.py")
        done = subprocess.run([sys.executable, "-I", tool, "--port", a.port, "--game", game, "--work",
                               os.path.join(work, "run"), "--quiet", "--only"] + TRACES, capture_output=True, text=True)
        summary = (done.stdout.strip() or done.stderr.strip()).splitlines()
        check(done.returncode == 0, "the traces on the copy (%s): as the goldens (%s)" %
              (", ".join(TRACES), summary[-1] if summary else "no summary"))
        user = os.path.join(work, "user")
        os.makedirs(user)
        with open(os.path.join(user, "MechWarrior.ini"), "w", newline="\n") as f:
            f.write("game_folder=" + game + "\n")
        lines = start(a.port, user)
        plays = [l[len("setup: game files "):].strip() for l in lines
                 if l.startswith("setup: game files ") and not l.startswith("setup: game files into ")]
        check(bool(plays) and os.path.exists(plays[0]) and os.path.samefile(plays[0], game),
              "a start with the copy as the remembered folder plays from it (%s)" % (plays[0] if plays else "never played"))
        check(os.path.isfile(os.path.join(user, "story", "import.json")),
              "and imported the story from it, into the player's folder")
        added, gone, changed = changes(before, listing(holder))
        check(not added and not gone and not changed,
              "the copy and its folder are byte-identical after: %d added %s, %d gone %s, %d changed %s" %
              (len(added), added[:5], len(gone), gone[:5], len(changed), changed[:5]))
        return 1 if failures else 0
    finally:
        # Not left behind: setup looks for the game near the program, and would find this copy.
        shutil.rmtree(holder, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
