#!/usr/bin/env python3
"""Maakt vaste uitspraakbestanden (mp3) voor elk woord en elke voorbeeldzin.

Gebruik: python3 tools/make_tts.py <stem.onnx> [site-map]

- Stem: Piper, Vlaamse stem nl-rdh-medium (licentie CC0).
- Leest woorden.json, maakt ontbrekende bestanden in tts/ en zet per woord
  ttsW (woord met lidwoord) en ttsS (voorbeeldzin) in woorden.json.
- Bestandsnaam = hash van stem + uitgesproken tekst: een gewijzigde zin krijgt
  vanzelf een nieuw bestand, oude bestanden worden opgeruimd.
- Eigen opnames van collega's (hasAudio) blijven voorrang krijgen in de app.
"""
import hashlib, io, json, re, subprocess, sys, wave
from pathlib import Path

model = Path(sys.argv[1])
site = Path(sys.argv[2] if len(sys.argv) > 2 else ".")
outdir = site / "tts"
outdir.mkdir(exist_ok=True)

# Wat de stem anders leest dan het er staat (afkortingen letter per letter, 112 als cijfers).
REPL = [
    (r"\b112\b", "één één twee"),
    (r"\bCO2\b", "C O twee"),
    (r"\bA2\b", "A twee"),
    (r"(\d+) x (\d+)", r"\1 op \2"),
    (r"(\d+) ml\b", r"\1 milliliter"),
]
def prep(t):
    t = t.strip()
    for a, b in REPL:
        t = re.sub(a, b, t)
    # Afkortingen in hoofdletters (AED, PMD, OCMW, CSB) letter per letter.
    t = re.sub(r"\b([A-Z]{2,5})\b", lambda m: " ".join(m.group(1)), t)
    return t

def spoken(r):
    return ((r.get("article") or "") + " " + r["word"]).strip()

data = json.loads((site / "woorden.json").read_text(encoding="utf-8"))
words = data["words"]
voice = None
tag = model.stem
made = 0
used = set()

def get(text):
    global voice, made
    said = prep(text)
    h = hashlib.sha1((tag + "|" + said).encode()).hexdigest()[:16]
    name = h + ".mp3"
    used.add(name)
    f = outdir / name
    if not f.exists():
        if voice is None:
            from piper import PiperVoice
            voice = PiperVoice.load(str(model))
        buf = io.BytesIO()
        with wave.open(buf, "wb") as w:
            voice.synthesize_wav(said, w)
        subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "wav", "-i", "pipe:0",
                        "-ac", "1", "-b:a", "48k", str(f)], input=buf.getvalue(), check=True)
        made += 1
        if made % 100 == 0:
            print(made, "gemaakt", flush=True)
    return "tts/" + name

import os
# Extra parallelle helpers: TTS_PART=k/n start bij een ander deel van de lijst en schrijft geen woorden.json.
part = os.environ.get("TTS_PART")
order = words
if part:
    k, n = map(int, part.split("/")); s = len(words) * k // n; order = words[s:] + words[:s]
for r in order:
    if not r.get("word"):
        continue
    r["ttsW"] = get(spoken(r))
    # andere woorden met dezelfde betekenis (veld syn): "de cinema (vaak in Vlaanderen), de bioscoopzaal"
    sy = {}
    for x in re.split(r"[,;]", r.get("syn") or ""):
        x = re.sub(r"\s*\([^)]*\)\s*$", "", x).strip()
        if x:
            sy[x] = get(x)
    if sy:
        r["ttsY"] = sy
    else:
        r.pop("ttsY", None)
    if (r.get("sentence") or "").strip():
        r["ttsS"] = get(r["sentence"])
    else:
        r.pop("ttsS", None)

if part:
    sys.exit(0)
gone = 0
for f in outdir.glob("*.mp3"):
    if f.name not in used:
        f.unlink(); gone += 1

(site / "woorden.json").write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
print(f"uitspraak: {len(used)} bestanden, {made} nieuw, {gone} opgeruimd")
