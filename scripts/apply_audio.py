#!/usr/bin/env python3
"""Re-time an episode's captions to its synthesized TTS track and store the audio info.

  python3 scripts/apply_audio.py --week 2026-12-27 --voice ko-kr-podcaster-9
  python3 scripts/apply_audio.py --week 2026-12-27 --duration 55.87 --voice ko-kr-podcaster-9

The episode script is laid out for the nominal 60 s. A real TTS rendering ends
wherever the voice ends (the 2026-12-27 track is 55.87 s), so this script reads
the measured length (ffprobe, or --duration), rescales every line's
start/end/start_label/end_label proportionally to its spoken characters, and
saves the result back to data/flips.db together with the audio metadata
(path, measured duration, voice, byte size).

The track itself lives in data/audio/{week}.mp3 and is git-ignored; the web
server streams it at /audio/{week}.mp3 with HTTP Range support (206).
"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from common import db as dbm  # noqa: E402
from collector.episode import retime_episode  # noqa: E402


def probe_duration(path: Path) -> float | None:
    ffprobe = shutil.which("ffprobe")
    if not ffprobe:
        return None
    try:
        out = subprocess.run([ffprobe, "-v", "error", "-show_entries", "format=duration",
                              "-of", "default=nw=1:nk=1", str(path)],
                             capture_output=True, text=True, check=True, timeout=30).stdout
        return round(float(out.strip()), 2)
    except (OSError, subprocess.SubprocessError, ValueError):
        return None


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--week", required=True, help="measurement week, e.g. 2026-12-27")
    ap.add_argument("--duration", type=float, default=None, help="measured seconds (default: ffprobe)")
    ap.add_argument("--voice", default=None, help="TTS voice name, e.g. ko-kr-podcaster-9")
    ap.add_argument("--audio", default=None, help="audio file (default data/audio/{week}.mp3)")
    args = ap.parse_args()

    audio_file = Path(args.audio) if args.audio else ROOT / "data" / "audio" / f"{args.week}.mp3"
    if not audio_file.is_file():
        print(f"[audio] missing {audio_file}", file=sys.stderr)
        return 2
    rel_audio = audio_file.resolve().relative_to(ROOT).as_posix() if audio_file.resolve().is_relative_to(ROOT) else str(audio_file)

    duration = args.duration or probe_duration(audio_file)
    if not duration:
        print("[audio] could not measure duration (pass --duration)", file=sys.stderr)
        return 2

    conn = dbm.connect()
    row = conn.execute("SELECT script_json FROM episodes WHERE week_start = ?", (args.week,)).fetchone()
    if not row:
        print(f"[audio] no episode stored for {args.week} (run poller.py episode first)", file=sys.stderr)
        return 2
    ep = json.loads(row["script_json"])
    audio = {
        "path": rel_audio,
        "duration_sec": round(float(duration), 2),
        "bytes": audio_file.stat().st_size,
        "format": "mp3",
        "serving": "GET /audio/{week}.mp3 — HTTP Range (206 Partial Content)",
    }
    if args.voice:
        audio["voice"] = args.voice
    retime_episode(ep, duration, audio)

    conn.execute(
        "UPDATE episodes SET duration_sec = ?, script_json = ?, audio_path = ? WHERE week_start = ?",
        (ep["duration_sec"], json.dumps(ep, ensure_ascii=False), rel_audio, args.week),
    )
    conn.commit()
    conn.close()

    # keep the TTS input text next to the track (data/audio is git-ignored)
    script_txt = audio_file.with_name(f"script-{args.week}.txt")
    script_txt.write_text("\n".join(l["text"] for l in ep["lines"]) + "\n", encoding="utf-8")

    print(f"[audio] {args.week}: {ep['duration_sec']}s · {ep['char_count']} chars · "
          f"{ep['chars_per_sec']} chars/s · voice={audio.get('voice', '—')} · {audio['bytes']} bytes")
    for l in ep["lines"]:
        print(f"  {l['start']:6.2f}–{l['end']:6.2f}  [{l['start_label']}–{l['end_label']}]  {l['kind']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
