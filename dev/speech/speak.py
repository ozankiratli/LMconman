#!/usr/bin/env python3
"""Speak Find out's audio clip from its text, find_out.SPEECH.

    .venv/bin/python dev/speech/speak.py lib/lmcm/find_out.wav

The clip is never edited by hand: when SPEECH changes, this is run again.

espeak-ng speaks the text in its en-us voice at 150 words a minute, and ffmpeg
makes it a WAV of 16 kHz mono 16-bit samples, the form Whisper takes. Both are
the machine's own programs; LMconman installs neither, and they are needed only
here. ffmpeg's own tags are left out, and the text is written into the file as
its comment, the ICMT of a LIST INFO chunk, so that a test can tell the clip was
spoken from SPEECH as it is now. The probe that settled the speed and the form,
on Z's servers, used a WAV made the same way.
"""

import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT / "lib"))

from lmcm.find_out import SPEECH  # noqa: E402


def main() -> None:
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    clip = Path(sys.argv[1])
    for tool in ("espeak-ng", "ffmpeg"):
        if not shutil.which(tool):
            sys.exit(f"{tool} is not installed")
    with tempfile.TemporaryDirectory() as folder:
        raw = Path(folder) / "raw.wav"
        subprocess.run(["espeak-ng", "-v", "en-us", "-s", "150", "-w", str(raw), SPEECH], check=True)
        subprocess.run(["ffmpeg", "-nostdin", "-loglevel", "error", "-y", "-i", str(raw),
                        "-ac", "1", "-ar", "16000", "-sample_fmt", "s16",
                        "-fflags", "+bitexact", "-map_metadata", "-1", "-metadata", f"comment={SPEECH}",
                        str(clip)], check=True)
    print(f"wrote {clip}, {clip.stat().st_size} bytes")


if __name__ == "__main__":
    main()
