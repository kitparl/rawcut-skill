"""Runs inside vendor/envs/voice. Reads {"model", "voices", "jobs"} as JSON on stdin, writes 24 kHz mono WAVs."""
import json
import re
import sys
import wave

import numpy as np
from kokoro_onnx import Kokoro

LANG_TAG = re.compile(r"\([a-z]{2,3}(?:-[a-z]+)*\)")   # espeak marks language switches. They must not be spoken


def main():
    spec = json.load(sys.stdin)
    engine = Kokoro(spec["model"], spec["voices"])
    done = []
    for job in spec["jobs"]:
        phonemes = LANG_TAG.sub("", engine.tokenizer.phonemize(job["text"], job["lang"])).strip()
        if not phonemes:
            raise SystemExit("nothing to pronounce in: " + job["text"][:80])
        audio, rate = engine.create(phonemes, voice=job["voice"], speed=job["speed"], lang=job["lang"], is_phonemes=True)
        pcm = (np.clip(audio, -1, 1) * 32767).astype("<i2")
        with wave.open(job["out"], "wb") as f:
            f.setnchannels(1)
            f.setsampwidth(2)
            f.setframerate(rate)
            f.writeframes(pcm.tobytes())
        done.append({"seconds": len(pcm) / rate, "phonemes": phonemes})
    print("RESULT " + json.dumps(done, ensure_ascii=False))


main()
