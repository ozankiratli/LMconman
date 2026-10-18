#!/usr/bin/env python3
"""Smoke test for HailoRT 5.4.0 on the Hailo-10H.

    systemctl stop hailo-gw
    cd /tmp && runuser -u hailo -- /opt/hailort5.4.0_venv/bin/python \
        /opt/hailo-gw/smoke_test_54.py /tmp/speech.wav 2>&1 | tee /tmp/smoke54.log
    systemctl start hailo-gw     # only if the old setup should come back; it still points at 5.1.1 files

Sections (each test uses a fresh VDevice unless stated):
  A  API surface: version + signatures, to catch changes since 5.1.1
  B  every model alone: load time, a probe, speed
  C  what can share one VDevice: LLM+VLM both orders, plus Whisper
  D  the 5.1.1 release bug: VLM loaded, released, then LLM on the same VDevice
  E  Whisper-Small vs Whisper-Base with quiet-point chunking
Expect ~10-15 minutes. Missing HEF files are skipped, not failed.
"""
import inspect
import os
import subprocess
import sys
import time
import traceback

import numpy as np
from PIL import Image, ImageDraw, ImageOps
import hailo_platform
from hailo_platform.genai import LLM, VLM, Speech2Text, Speech2TextTask, VDevice

D = "/opt/hailo-models-5.4.0"
HEF = {
    "Qwen3-VL":  ("vlm", "Qwen3-VL-2B-Instruct.hef"),
    "Qwen2-VL":  ("vlm", "Qwen2-VL-2B-Instruct.hef"),
    "Qwen3":     ("llm", "Qwen3-1.7B-Instruct.hef"),
    "DeepSeek":  ("llm", "DeepSeek-R1-Distill-Qwen-1.5B.hef"),
    "Llama3.2":  ("llm", "Llama3.2-1B-Instruct.hef"),
    "Coder":     ("llm", "Qwen2.5-Coder-1.5B-Instruct.hef"),
    "W-Small":   ("stt", "Whisper-Small.hef"),
    "W-Base":    ("stt", "Whisper-Base.hef"),
}
SR = 16_000
results = []


# ------------------------------------------------------------------ helpers
def path(name):
    """The HEF in D's folder of its kind (vlm/, llm/ or stt/), as the gateway serves
    them, or else at the top of D, where Whisper-Base sits beside the served models."""
    kind, hef = HEF[name]
    served = os.path.join(D, kind, hef)
    return served if os.path.exists(served) else os.path.join(D, hef)


def have(*names):
    missing = [n for n in names if not os.path.exists(path(n))]
    if missing:
        print(f"  SKIP: missing {', '.join(HEF[n][1] for n in missing)}")
    return not missing


def load_audio(p):
    raw = subprocess.run(["ffmpeg", "-nostdin", "-loglevel", "error", "-i", p, "-vn",
                          "-f", "f32le", "-ac", "1", "-ar", "16000", "pipe:1"],
                         capture_output=True, check=True).stdout
    a = np.frombuffer(raw, dtype="<f4")
    return np.clip(a, -1.0, np.nextafter(np.float32(1), np.float32(0))).astype(np.float32)


def val(x):
    return x() if callable(x) else x


def load(vd, name):
    kind = HEF[name][0]
    cls = {"vlm": VLM, "llm": LLM, "stt": Speech2Text}[kind]
    t = time.monotonic()
    m = cls(vd, path(name))
    print(f"  load {name}: {time.monotonic() - t:.1f}s", flush=True)
    return m


def gen(m, prompt, max_tokens, frames=None):
    m.clear_context()
    t = time.monotonic()
    kw = {"prompt": prompt, "temperature": 0.2, "max_generated_tokens": max_tokens}
    out = m.generate_all(frames=frames, **kw) if frames is not None else m.generate_all(**kw)
    dt = time.monotonic() - t
    n = len(m.tokenize(out)) if out else 0
    m.clear_context()
    return out, n, dt


def red_circle(m):
    shape = tuple(int(d) for d in val(m.input_frame_shape))
    dtype = np.dtype(val(m.input_frame_format_type))
    order = getattr(m, "input_frame_format_order", None)
    print(f"  frame: shape={shape} dtype={dtype} order={val(order) if order else '(not available)'}")
    h, w = shape[-3], shape[-2]
    img = Image.new("RGB", (640, 480), "white")
    ImageDraw.Draw(img).ellipse((220, 140, 420, 340), fill="red")
    img = ImageOps.pad(img, (w, h), color=(0, 0, 0))
    return np.array(img, dtype=dtype).reshape(shape)


def probe(name, m, audio):
    kind = HEF[name][0]
    if kind == "vlm":
        out, n, dt = gen(m, [{"role": "user", "content": [
            {"type": "image"}, {"type": "text", "text": "What shape and colour is in this image? A few words."}]}],
            32, [red_circle(m)])
        print(f"  {name} image ({dt:.1f}s): {out!r}")
        out, n, dt = gen(m, [{"role": "user", "content": [{"type": "text", "text":
            "In one sentence: what is a Raspberry Pi?"}]}], 64, [])
        print(f"  {name} text-only: {n} tok in {dt:.1f}s ({n / max(dt, 1e-3):.1f} tok/s): {out!r}")
    elif kind == "llm":
        out, n, dt = gen(m, [{"role": "user", "content":
            "A train leaves at 14:20 and the trip takes 95 minutes. When does it arrive? Answer briefly."}], 512)
        think = "</think>" in out
        print(f"  {name}: {n} tok in {dt:.1f}s ({n / max(dt, 1e-3):.1f} tok/s), thinking block: {think}")
        print(f"  answer: {out.split('</think>')[-1].strip()[:300]!r}")
    else:
        t = time.monotonic()
        txt = m.generate_all_text(audio_data=np.ascontiguousarray(audio[: 8 * SR]),
                                  task=Speech2TextTask.TRANSCRIBE, language="en")
        print(f"  {name} first 8 s ({time.monotonic() - t:.1f}s): {txt.strip()!r}")


def test(label, fn):
    print(f"\n=================== {label} ===================", flush=True)
    t = time.monotonic()
    try:
        r = fn()
        results.append((label, "SKIPPED" if r == "skip" else f"OK ({time.monotonic() - t:.0f}s)"))
    except Exception as exc:
        traceback.print_exc()
        results.append((label, f"FAILED: {type(exc).__name__}: {exc}"))


def on_one_vdevice(steps, audio):
    """steps: ('load', name) | ('release', name) | ('probe', name)"""
    def go():
        names = sorted({n for _a, n in steps})
        if not have(*names):
            return "skip"
        with VDevice() as vd:
            live = {}
            try:
                for action, name in steps:
                    if action == "load":
                        live[name] = load(vd, name)
                    elif action == "release":
                        live.pop(name).release()
                        print(f"  released {name}")
                    else:
                        probe(name, live[name], audio)
            finally:
                for m in reversed(list(live.values())):
                    m.release()
    return go


def quiet_cuts(audio, max_s=10.0, min_s=6.0):
    max_n, min_n, f = int(max_s * SR), int(min_s * SR), SR // 10
    chunks, start = [], 0
    while len(audio) - start > max_n:
        region = audio[start + min_n:start + max_n]
        frames = region[: len(region) // f * f].reshape(-1, f)
        cut = start + min_n + int(np.argmin(np.sqrt((frames ** 2).mean(axis=1)))) * f + f // 2
        chunks.append(audio[start:cut])
        start = cut
    chunks.append(audio[start:])
    return chunks


# ------------------------------------------------------------------ sections
def api_surface():
    print(f"  hailo_platform {getattr(hailo_platform, '__version__', '?')} from {hailo_platform.__file__}")
    for cls, meths in ((LLM, ["__init__", "generate_all", "generate"]),
                       (VLM, ["__init__", "generate_all", "input_frame_shape"]),
                       (Speech2Text, ["__init__", "generate_all_text", "generate_all_segments"])):
        for m in meths:
            f = getattr(cls, m, None)
            try:
                sig = str(inspect.signature(f))
            except (TypeError, ValueError):
                sig = "(signature unavailable)"
            print(f"  {cls.__name__}.{m}{sig}")
    print("  Speech2TextTask:", [t.name for t in Speech2TextTask])


def whisper_compare(audio):
    def go():
        if len(audio) <= 8 * SR:
            print("  (short or no audio given: comparison is not meaningful)")
        for name in ("W-Base", "W-Small"):
            if not have(name):
                continue
            with VDevice() as vd:
                m = load(vd, name)
                try:
                    kw = {"task": Speech2TextTask.TRANSCRIBE, "language": "en"}
                    t = time.monotonic()
                    parts = [m.generate_all_text(audio_data=np.ascontiguousarray(c), **kw).strip()
                             for c in quiet_cuts(audio) if len(c) >= SR // 4]
                    print(f"  {name} quiet-cut ({time.monotonic() - t:.1f}s):\n    {' '.join(parts)!r}")
                    t = time.monotonic()
                    whole = m.generate_all_text(audio_data=audio, **kw).strip()
                    print(f"  {name} whole clip ({time.monotonic() - t:.1f}s):\n    {whole!r}")
                finally:
                    m.release()
    return go


def main():
    audio = load_audio(sys.argv[1]) if len(sys.argv) > 1 else np.zeros(8 * SR, dtype=np.float32)
    print(f"audio: {len(audio) / SR:.1f}s   models dir: {D}")

    test("A  API surface", api_surface)

    for name in HEF:
        test(f"B  {name} alone", on_one_vdevice([("load", name), ("probe", name)], audio))

    test("C1 Qwen3 LLM then Qwen3-VL",
         on_one_vdevice([("load", "Qwen3"), ("load", "Qwen3-VL"), ("probe", "Qwen3"), ("probe", "Qwen3-VL")], audio))
    test("C2 Qwen3-VL then Qwen3 LLM",
         on_one_vdevice([("load", "Qwen3-VL"), ("load", "Qwen3"), ("probe", "Qwen3-VL"), ("probe", "Qwen3")], audio))
    test("C3 Qwen3-VL + Whisper-Small",
         on_one_vdevice([("load", "Qwen3-VL"), ("load", "W-Small"), ("probe", "Qwen3-VL"), ("probe", "W-Small")], audio))
    if results[-3][1].startswith("OK") or results[-2][1].startswith("OK"):
        test("C4 Qwen3 LLM + Qwen3-VL + Whisper-Small",
             on_one_vdevice([("load", "Qwen3"), ("load", "Qwen3-VL"), ("load", "W-Small"),
                             ("probe", "Qwen3"), ("probe", "Qwen3-VL"), ("probe", "W-Small")], audio))

    test("D  VLM, release, then LLM (5.1.1 bug)",
         on_one_vdevice([("load", "Qwen3-VL"), ("release", "Qwen3-VL"), ("load", "Qwen3"), ("probe", "Qwen3")], audio))

    test("E  Whisper-Small vs Whisper-Base", whisper_compare(audio))

    print("\n=================== SUMMARY ===================")
    for label, status in results:
        print(f"{label:42s} {status}")


if __name__ == "__main__":
    main()
