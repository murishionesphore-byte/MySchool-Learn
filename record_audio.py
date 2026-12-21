"""Record natural-sounding narration for every lesson with Piper (offline AI voice).

Usage:  python record_audio.py            record lessons that have no audio yet
        python record_audio.py --all      re-record every lesson
        python record_audio.py --only 9   record one lesson by id

Needs: pip install piper-tts, ffmpeg on PATH, and a voice in voices/.
"""
import io
import os
import sqlite3
import subprocess
import sys
import wave

try:
    from piper_tts import PiperVoice, SynthesisConfig
except ImportError:
    from piper import PiperVoice, SynthesisConfig

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)
from app import AUDIO, DB, audio_name  # noqa: E402

VOICE = os.path.join(BASE, "voices", "en_US-lessac-medium.onnx")


def speed(grade):
    # length_scale > 1 is slower: slow and clear for young readers
    return 1.3 if grade <= 2 else 1.18 if grade <= 4 else 1.08 if grade <= 7 else 1.0


def record(voice, grade, title, passage, out_mp3):
    cfg = SynthesisConfig(length_scale=speed(grade), noise_scale=0.6, noise_w_scale=0.8)
    parts = [title] + [p.strip() for p in passage.split("\n\n") if p.strip()]
    buf = io.BytesIO()
    with wave.open(buf, "wb") as out:
        first = True
        for i, part in enumerate(parts):
            for chunk in voice.synthesize(part.replace("\n", " "), syn_config=cfg):
                if first:
                    out.setnchannels(chunk.sample_channels)
                    out.setsampwidth(chunk.sample_width)
                    out.setframerate(chunk.sample_rate)
                    rate, width = chunk.sample_rate, chunk.sample_width
                    first = False
                out.writeframes(chunk.audio_int16_bytes)
            pause = 1.0 if i == 0 else 0.7          # pause after the title and between paragraphs
            out.writeframes(b"\x00" * int(rate * pause) * width)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "wav", "-i", "pipe:0",
                    "-ac", "1", "-b:a", "48k", out_mp3], input=buf.getvalue(), check=True)


def main():
    os.makedirs(AUDIO, exist_ok=True)
    voice = PiperVoice.load(VOICE)
    db = sqlite3.connect(DB)
    rows = db.execute("SELECT id, grade, title, passage FROM lessons ORDER BY grade, num").fetchall()
    if "--only" in sys.argv:
        rows = [r for r in rows if r[0] == int(sys.argv[sys.argv.index("--only") + 1])]
    done = 0
    for lid, grade, title, passage in rows:
        out = os.path.join(AUDIO, audio_name(grade, title))
        if os.path.exists(out) and "--all" not in sys.argv and "--only" not in sys.argv:
            continue
        record(voice, grade, title, passage, out)
        done += 1
        print(f"Grade {grade}: {title}")
    print(f"Recorded {done} lesson(s).")


if __name__ == "__main__":
    main()
