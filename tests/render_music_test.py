"""The original soundtrack's render (tools/trace/render_music.py): every song a
16-bit stereo 44.1 kHz WAV, not silent, and as long as the song is. A song's
length is read from the player's own .MUS file: the time of its last note,
counted as an SMF player counts it (96 ticks a quarter, its tempo events). The
render runs on past it by the instruments' release and the fade, and the
sequencer's tempo is a whole number of beats a minute, so the file must be from
2% short of the last note to 2% and five seconds past it. Needs the player's
files (MW1O_GAME); skipped (77) without them. Nothing is kept: the run and the
files are under --work."""
import argparse, array, math, os, shutil, struct, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
TOOL = os.path.join(os.path.dirname(HERE), "tools", "trace", "render_music.py")
SONGS = ("MECH", "MECHBAR", "LAUNCH", "DEATH", "VICTORY")
RATE = 44100


def vlq(b, i):
    q = 0
    while True:
        c = b[i]
        i += 1
        q = (q << 7) | (c & 0x7F)
        if not c & 0x80:
            return q, i


def last_note(path):
    """Seconds to the track's last channel message (a one-track SMF, as the game's are)."""
    with open(path, "rb") as f:
        b = f.read()
    if b[:4] != b"MThd":
        raise ValueError("not an SMF")
    division = struct.unpack(">H", b[12:14])[0]
    i = 8 + struct.unpack(">I", b[4:8])[0] + 8
    tempo, secs, last, running = 500000, 0.0, 0.0, 0
    while i < len(b):
        delta, i = vlq(b, i)
        secs += delta * tempo / division / 1e6
        status = b[i]
        if status < 0x80:
            status = running
        else:
            i += 1
        if status == 0xFF:
            kind = b[i]
            n, i = vlq(b, i + 1)
            if kind == 0x2F:
                break
            if kind == 0x51:
                tempo = (b[i] << 16) | (b[i + 1] << 8) | b[i + 2]
            i += n
        elif status in (0xF0, 0xF7):
            n, i = vlq(b, i)
            i += n
        elif status >= 0xF8 or status == 0xF6:
            pass  # real-time and tune request: the status byte alone
        elif status >= 0xF1:
            i += 2 if status == 0xF2 else 1
        else:
            running = status
            i += 1 if (status & 0xF0) in (0xC0, 0xD0) else 2
            last = secs
    return last


def wav(path):
    """(channels, rate, bits, seconds, rms) of a PCM WAV as render_music.py writes it."""
    with open(path, "rb") as f:
        d = f.read()
    if d[:4] != b"RIFF" or d[8:16] != b"WAVEfmt " or d[36:40] != b"data":
        raise ValueError("not a plain PCM WAV")
    fmt, channels, rate, _, _, bits = struct.unpack("<HHIIHH", d[20:36])
    if fmt != 1 or bits != 16:
        raise ValueError(f"format {fmt}, {bits} bits")
    a = array.array("h")
    a.frombytes(d[44:44 + struct.unpack("<I", d[40:44])[0]])
    if sys.byteorder != "little":
        a.byteswap()
    step = a[::101]
    rms = math.sqrt(sum(v * v for v in step) / max(1, len(step))) / 32768
    return channels, rate, bits, len(a) / channels / rate, rms


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", required=True)
    ap.add_argument("--work", required=True)
    a = ap.parse_args()
    game = os.environ.get("MW1O_GAME", "")
    if not game or not all(os.path.isfile(os.path.join(game, s + ".MUS")) for s in SONGS):
        print("skipped: MW1O_GAME (the player's game folder) isn't set or lacks the .MUS files")
        return 77
    work = os.path.abspath(a.work)
    shutil.rmtree(work, ignore_errors=True)
    out = os.path.join(work, "out")
    run = subprocess.run([sys.executable, "-I", TOOL, "--port", a.port, "--game", game, "--work",
                          os.path.join(work, "run"), "--out", out], capture_output=True, text=True, timeout=1500)
    failures = 0

    def check(ok, what):
        nonlocal failures
        print(("ok   " if ok else "FAIL ") + what, flush=True)
        failures += not ok

    check(run.returncode == 0, "render_music.py ran" + ("" if run.returncode == 0 else ": " + (run.stdout + run.stderr)[-400:]))
    if run.returncode != 0:
        return 1
    listed = {}
    with open(os.path.join(out, "songs.tsv"), encoding="utf-8") as f:
        for line in f.read().splitlines()[1:]:
            name, game_file, _, seconds = line.split("\t")
            listed[name] = (game_file, float(seconds))
    for song in SONGS:
        name = song.lower() + ".wav"
        channels, rate, bits, seconds, rms = wav(os.path.join(out, name))
        expect = last_note(os.path.join(game, song + ".MUS"))
        check(channels == 2 and rate == RATE and bits == 16, f"{name}: {channels} channels, {rate} Hz, {bits} bits")
        check(rms > 0.01, f"{name}: not silent (rms {rms:.3f})")
        check(expect * 0.98 <= seconds <= expect * 1.02 + 5,
              f"{name}: {seconds:.1f} s, its last note at {expect:.1f} s")
        check(listed.get(name) == (song + ".MUS", round(seconds, 1)), f"{name}: in songs.tsv as {listed.get(name)}")
    check(len(listed) == len(SONGS), f"songs.tsv lists {len(listed)} songs")
    shutil.rmtree(work, ignore_errors=True)  # the run's dump and frames: hundreds of MB
    print(f"{len(SONGS)} songs, {failures} failures")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
