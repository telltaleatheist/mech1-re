#!/usr/bin/env python3
"""The original soundtrack: every song as the rebuild plays it by default, one
WAV file each, for listening outside the game (the project site's soundtrack
page). Nothing is played aloud and nothing of the game is kept here: the run is
headless with SDL's dummy audio driver, it reads the player's own game folder as
the game does, and the files go wherever --out says (never the repository).

    render_music.py --port BUILD/mechwarrior --game DIR --work DIR --out DIR
                    [--rate 44100] [--fade-ms 500]

The same driver and bank the game plays by default (music=soundfont:
src/Audio/Music and data/music's soundfont and instrument table), fed by the
game's own sequencer: listening/songs.keys asks the game's routines for each
song in turn (record.py --feed-calls), as listening.py does. The PCM dump comes
at --rate, converted by SDL's resampler as the program writes it
(MECHWARRIOR_AUDIO_PCM_RATE). Each song runs from its start to its own end: the
game starts a song once (a screen's entry) and the sequencer stops at the
track's end, so none loops. A song's end is its last sound above -60 dBFS,
then --fade-ms more, faded out; one that hasn't gone quiet two seconds before
its window ends is an error, not a cut.

Out, in --out: <song>.wav (16-bit stereo at --rate), named by the game's file
in lower case (mech.wav for MECH.MUS), and songs.tsv: file, the game's file,
where the game plays it, seconds.
"""
import argparse, array, json, os, struct, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
SONGS_SCRIPT = os.path.join(HERE, "listening", "songs.keys")
TABLE = os.path.join(ROOT, "data", "music", "instruments.json")
PIT_HZ = 1193182
QUIET = 1e-3          # -60 dBFS
QUIET_AFTER = 2.0     # seconds of quiet a song must end with inside its window
# The soundtrack's order, each song's file and where the game plays it.
SONGS = (
    ("MECH", "MECH.MUS", "the title"),
    ("MECHBAR", "MECHBAR.MUS", "the bar"),
    ("LAUNCH", "LAUNCH.MUS", "a won contract's debrief"),
    ("DEATH", "DEATH.MUS", "the death"),
    ("VICTORY", "VICTORY.MUS", "the ending"),
)


def run(port, game, work, rate):
    """One run of songs.keys with music=soundfont: its PCM (stereo floats at `rate`) and song marks (PIT cycle, head)."""
    os.makedirs(work, exist_ok=True)
    ini = os.path.join(work, "sound.ini")
    with open(ini, "w") as f:
        f.write("combat_tick_ms=60\ncombat_speed=1\nmusic=soundfont\n")
    pcm = os.path.join(work, "sound.pcm")
    # The feed's song: tokens need the event log on (they are its test aids).
    env = dict(os.environ, MECHWARRIOR_TIMING_CONFIG=ini, MECHWARRIOR_EVENT_LOG=os.path.join(work, "events.log"),
               MECHWARRIOR_AUDIO_PCM=pcm, MECHWARRIOR_AUDIO_PCM_RATE=str(rate), MECHWARRIOR_DEBUG_VIRTUAL_CLOCK="1",
               SDL_AUDIO_DRIVER="dummy")
    rec = subprocess.run([sys.executable, os.path.join(HERE, "record.py"), "--exe", port, "--game", game,
                          "--script", SONGS_SCRIPT, "--out", os.path.join(work, "trace.jsonl"),
                          "--frames", os.path.join(work, "frames"), "--work", os.path.join(work, "run"),
                          "--timeout", "900", "--feed-calls"], env=env, capture_output=True, text=True)
    if rec.returncode:
        sys.exit(f"render_music: record.py failed\n{rec.stdout[-2000:]}{rec.stderr[-2000:]}")
    with open(pcm + ".songs", encoding="utf-8") as f:
        marks = [(int(c), h) for c, h in (line.split() for line in f if line.strip())]
    samples = array.array("f")  # little-endian floats, as every host here writes them
    with open(pcm, "rb") as f:
        data = f.read()
    samples.frombytes(data[:len(data) // 8 * 8])
    return samples, marks


def song(samples, marks, head, rate, fade):
    """The feed's own start of a song (its last start in the run) to its own end, the last `fade` frames faded."""
    starts = [i for i, (_, h) in enumerate(marks) if h == head]
    if not starts:
        return None, "no start in the run"
    i = starts[-1]
    first = marks[i][0] * rate // PIT_HZ
    frames = len(samples) // 2
    last = min(marks[i + 1][0] * rate // PIT_HZ if i + 1 < len(marks) else frames, frames)
    end = last
    while end > first and abs(samples[2 * end - 1]) < QUIET and abs(samples[2 * end - 2]) < QUIET:
        end -= 1
    if end == first:
        return None, "silent"
    if last - end < QUIET_AFTER * rate:
        return None, f"still sounding {(last - end) / rate:.1f} s before its window ends"
    end = min(last, end + fade)
    piece = samples[2 * first:2 * end]
    n = min(fade, end - first)
    for k in range(n):  # a linear fade over the last `fade` frames
        g = (n - 1 - k) / n
        piece[2 * (end - first - n + k)] *= g
        piece[2 * (end - first - n + k) + 1] *= g
    return piece, ""


def write_wav(path, piece, rate):
    """16-bit stereo PCM WAV."""
    out = array.array("h", (int(max(-1.0, min(1.0, v)) * 32767) for v in piece))
    if sys.byteorder != "little":
        out.byteswap()
    data = out.tobytes()
    with open(path, "wb") as f:
        f.write(b"RIFF" + struct.pack("<I", 36 + len(data)) + b"WAVEfmt " +
                struct.pack("<IHHIIHH", 16, 1, 2, rate, rate * 4, 4, 16) + b"data" + struct.pack("<I", len(data)) + data)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--port", required=True, help="the build's program (with data/music beside it)")
    ap.add_argument("--game", required=True, help="the player's MW1 game folder (only read)")
    ap.add_argument("--work", required=True, help="the run's saves and dump (outside the repository)")
    ap.add_argument("--out", required=True, help="the WAV files and songs.tsv (outside the repository)")
    ap.add_argument("--rate", type=int, default=44100, help="the files' sample rate (default 44100)")
    ap.add_argument("--fade-ms", type=int, default=500, help="the fade after a song's last sound (default 500)")
    a = ap.parse_args()
    with open(TABLE, encoding="utf-8") as f:
        heads = {s["name"]: s["head"] for s in json.load(f)["songs"]}
    port, game, work, out = (os.path.abspath(p) for p in (a.port, a.game, a.work, a.out))
    os.makedirs(out, exist_ok=True)
    samples, marks = run(port, game, work, a.rate)
    rows, wrong = [], []
    for name, file, where in SONGS:
        piece, why = song(samples, marks, heads[name], a.rate, a.fade_ms * a.rate // 1000)
        if piece is None:
            wrong.append(f"{name}: {why}")
            continue
        wav = name.lower() + ".wav"
        write_wav(os.path.join(out, wav), piece, a.rate)
        seconds = len(piece) / 2 / a.rate
        rows.append((wav, file, where, f"{seconds:.1f}"))
        print(f"{wav}: {file}, {where}, {seconds:.1f} s")
    if wrong:
        sys.exit("render_music: " + "; ".join(wrong))
    with open(os.path.join(out, "songs.tsv"), "w", encoding="utf-8") as f:
        f.write("file\tgame file\twhere it plays\tseconds\n")
        f.writelines("\t".join(r) + "\n" for r in rows)
    print(f"{len(rows)} songs and songs.tsv in {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
