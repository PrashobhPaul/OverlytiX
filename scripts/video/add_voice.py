#!/usr/bin/env python3
"""Put the owner's own voice on an auction-table Short, and fit every scene to his pace.

He reads the script (one line a scene) into one audio clip, pausing about a second between lines. This tool:

  1. cleans the clip (a high-pass for rumble, loudness to -15 LUFS, mono 48 kHz)
  2. finds the lines: the script has N lines, so the N-1 longest silences in the clip are the breaks between them
     (a breath inside a sentence is shorter than the pause he leaves between lines; it warns when that is not clear)
  3. makes each scene as long as its line, with a short lead-in and tail, never shorter than the scene needs to
     build up (table.html speeds a scene's build-up when the scene is short)
  4. renders the Short again with those lengths and lays each line at the start of its scene

    python scripts/video/add_voice.py CSK path/to/voice.m4a          # -> videos/out/auction-plan-csk-2027.voice.mp4
    python scripts/video/add_voice.py CSK voice.m4a --check          # only report the lines it found

Video files never go to GitHub; the result is sent to the owner in the chat. Needs ffmpeg and playwright.
"""
import argparse, array, os, re, subprocess, sys, tempfile, wave

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import make_shorts as M

RATE = 48000
LEAD, TAIL, END_TAIL = 0.25, 0.35, 1.0        # seconds of quiet before a line, after it, and after the last line
PAD_IN, PAD_OUT = 0.06, 0.12                  # kept around each line so its first and last sounds are not clipped
FLOOR = {"hook": 2.6, "squad": 3.2, "big": 4.6, "holes": 5.0, "money": 4.4, "wish": 4.8, "talk": 3.4, "ask": 2.6, "outro": 2.8}


def clean(src, wav):
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", src, "-af", "highpass=f=70,loudnorm=I=-15:TP=-1.5:LRA=11",
                    "-ac", "1", "-ar", str(RATE), "-c:a", "pcm_s16le", wav], check=True)


def silences(wav, noise="-34dB", least=0.18):
    """[(start, end)] of every quiet stretch of at least `least` seconds."""
    out = subprocess.run(["ffmpeg", "-hide_banner", "-i", wav, "-af", f"silencedetect=noise={noise}:d={least}", "-f", "null", "-"],
                         capture_output=True, text=True).stderr
    starts = [float(x) for x in re.findall(r"silence_start: (-?[\d.]+)", out)]
    ends = [float(x) for x in re.findall(r"silence_end: (-?[\d.]+)", out)]
    return list(zip(starts, ends + [None] * (len(starts) - len(ends))))


def find_lines(wav, n):
    """The n spoken lines as [(start, end)], split at the n-1 longest silences inside the speech.
    The quiet level is tried from strict to loose, so a noisy room still splits and a quiet one is not chopped mid-word."""
    with wave.open(wav) as w:
        total = w.getnframes() / w.getframerate()
    for noise in ("-40dB", "-35dB", "-30dB", "-26dB", "-22dB"):
        quiet = [(max(0.0, a), total if b is None else b) for a, b in silences(wav, noise)]
        first = quiet[0][1] if quiet and quiet[0][0] <= 0.05 else 0.0                 # leading silence
        last = quiet[-1][0] if quiet and quiet[-1][1] >= total - 0.05 else total      # trailing silence
        inner = sorted((q for q in quiet if q[0] > first and q[1] < last), key=lambda q: q[0] - q[1])   # longest first
        if len(inner) >= n - 1 and (n == 1 or inner[n - 2][1] - inner[n - 2][0] >= 0.3):
            break
    else:
        raise SystemExit(f"Could not find {n} spoken lines (found {len(inner) + 1} parts): leave a clearer pause between lines, or record again.")
    cuts, rest = sorted(inner[:n - 1]), inner[n - 1:]
    shortest_cut = min((b - a for a, b in cuts), default=0)
    longest_rest = max((b - a for a, b in rest), default=0)
    warn = None
    if longest_rest and shortest_cut < 1.3 * longest_rest:
        warn = (f"The shortest pause taken as a line break ({shortest_cut:.2f}s) is close to a pause inside a line ({longest_rest:.2f}s): "
                "check the lines below against the script.")
    edges = [first] + [x for a, b in cuts for x in (a, b)] + [last]
    return [(edges[i], edges[i + 1]) for i in range(0, len(edges), 2)], warn, total


def build(code, audio, check=False):
    spec = M.spec_table(code.upper())
    yt = spec.pop("yt")
    keys, script = list(spec["timing"]), [line for _, line in spec["voiceover"]]
    tmp = tempfile.mkdtemp(prefix="voice-")
    wav = os.path.join(tmp, "clean.wav")
    clean(audio, wav)
    lines, warn, total = find_lines(wav, len(keys))
    print(f"{spec['slug']}: {len(lines)} lines found in {total:.1f}s of audio")
    timing, starts, t = {}, [], 0.0
    for i, (k, (a, b)) in enumerate(zip(keys, lines)):
        said = (b - a) + PAD_IN + PAD_OUT
        need = LEAD + said + (END_TAIL if i == len(keys) - 1 else TAIL)
        timing[k] = round(max(need, FLOOR[k.rstrip("0123456789")]) * M.FPS) / M.FPS      # whole frames
        starts.append(t + LEAD)
        wps = len(script[i].split()) / max(0.1, b - a)
        odd = "" if 1.5 <= wps <= 4.8 else "   <-- check: an odd pace for this line, the split may be wrong"
        print(f"  {k:6s} {b - a:5.2f}s said  -> scene {timing[k]:5.2f}s  ({wps:.1f} words/s)  {script[i]}{odd}")
        t += timing[k]
    print(f"  total {t:.1f}s (the silent cut was {sum(spec['timing'].values()):.1f}s)")
    if warn:
        print("  WARNING: " + warn)
    if check:
        return None
    # the voice track: each line laid at the start of its scene, with short fades so cuts do not click
    with wave.open(wav) as w:
        pcm = array.array("h"); pcm.frombytes(w.readframes(w.getnframes()))
    track = array.array("h", bytes(2 * int(round(t * RATE))))
    fade = int(0.012 * RATE)
    for (a, b), at in zip(lines, starts):
        i0, i1 = max(0, int((a - PAD_IN) * RATE)), min(len(pcm), int((b + PAD_OUT) * RATE))
        clip = pcm[i0:i1]
        for j in range(min(fade, len(clip))):
            clip[j] = int(clip[j] * j / fade); clip[-1 - j] = int(clip[-1 - j] * j / fade)
        o = int(at * RATE)
        track[o:o + len(clip)] = clip[:max(0, len(track) - o)]
    voice = os.path.join(tmp, "voice.wav")
    with wave.open(voice, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(RATE); w.writeframes(track.tobytes())
    # the picture, with each scene as long as its line
    spec["timing"] = timing
    spec["voiceover"] = [(round(s, 2), line) for s, line in zip(starts, script)]
    os.makedirs(M.OUT, exist_ok=True)
    silent = os.path.join(tmp, spec["slug"] + ".mp4")
    out = os.path.join(M.OUT, spec["slug"] + ".voice.mp4")
    srv = M.serve(); base = f"http://127.0.0.1:{srv.server_address[1]}"
    with M.sync_playwright() as p:
        b = p.chromium.launch(executable_path=M.CHROME, args=["--no-sandbox"]) if M.CHROME else p.chromium.launch()
        ctx = b.new_context(viewport={"width": 1080, "height": 1920}, device_scale_factor=1)
        duration, png = M.render(ctx.new_page(), base, spec, silent)
        b.close()
    srv.shutdown()
    part = out[:-4] + ".part.mp4"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", silent, "-i", voice, "-map", "0:v", "-map", "1:a", "-c:v", "copy",
                    "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", part], check=True)
    os.replace(part, out)
    poster = os.path.join(M.POSTERS, spec["slug"] + ".webp")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", png, "-vf", "scale=540:960", "-quality", "82", poster], check=True)
    os.remove(png)
    print(f"  -> {out} ({duration:.1f}s, {os.path.getsize(out) / 1e6:.1f} MB)")
    return out, yt, spec


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("code"); ap.add_argument("audio"); ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    build(a.code, a.audio, a.check)
