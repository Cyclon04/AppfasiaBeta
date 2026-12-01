#!/usr/bin/env python3
"""
Appfasia CRE - Mock Multimedia Asset Generator
Creates valid audio (MP3/WAV) and image (PNG) assets in mock_data/assets
so that pulse-client (IRE) can preload resources without 404 Not Found errors.
"""
from pathlib import Path
import struct
import zlib

CRE_DIR = Path(__file__).resolve().parent.parent
ASSETS_DIR = CRE_DIR / "assets"


def generate_png(width: int = 200, height: int = 200, color: tuple = (41, 128, 185)) -> bytes:
    """Generates valid PNG binary with specified RGB color."""
    raw = bytearray()
    for y in range(height):
        raw.append(0)  # filter type 0
        for x in range(width):
            raw.extend(color)
    compressed = zlib.compress(bytes(raw))

    def chunk(tag: bytes, data: bytes) -> bytes:
        return (
            struct.pack(">I", len(data))
            + tag
            + data
            + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
        )

    png = b"\x89PNG\r\n\x1a\n"
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    png += chunk(b"IHDR", ihdr)
    png += chunk(b"IDAT", compressed)
    png += chunk(b"IEND", b"")
    return png


def generate_mp3() -> bytes:
    """Generates valid minimal MPEG-1 Audio Layer 3 (MP3) frames."""
    # MPEG 1.0, Layer 3, 128 kbps, 44100 Hz, Padding=0 -> 417 bytes frame size
    frame_header = b"\xff\xfb\x90\x00"
    frame_body = b"\x00" * 413
    single_frame = frame_header + frame_body
    # 5 frames ~ 130 ms of valid MP3 audio
    return single_frame * 10


def generate_wav(duration: float = 1.0, freq: float = 440.0, rate: int = 44100) -> bytes:
    """Generates valid PCM WAV audio binary."""
    import math
    n_samples = int(duration * rate)
    raw = bytearray()
    for i in range(n_samples):
        val = int(32767.0 * 0.4 * math.sin(2.0 * math.pi * freq * i / rate))
        raw.extend(struct.pack("<h", val))

    header = b"RIFF" + struct.pack("<I", 36 + len(raw)) + b"WAVE"
    header += b"fmt " + struct.pack("<IHHIIHH", 16, 1, 1, rate, rate * 2, 2, 16)
    header += b"data" + struct.pack("<I", len(raw))
    return header + raw


def populate_assets():
    print("=" * 60)
    print("Generating Appfasia Base Multimedia Assets...")
    print("=" * 60)

    # 1. Image Assets
    img_dir = ASSETS_DIR / "img"
    img_dir.mkdir(parents=True, exist_ok=True)

    images = {
        "vaca.png": (46, 204, 113),      # Green
        "perro.png": (230, 126, 34),     # Orange
        "gato.png": (241, 196, 15),      # Yellow
        "casa.png": (52, 152, 219),      # Blue
        "pelota.png": (231, 76, 60),     # Red
        "manzana.png": (192, 57, 43),    # Dark Red
        "auto.png": (155, 89, 182),      # Purple
        "sol.png": (243, 156, 18),       # Amber
    }

    for filename, color in images.items():
        target = img_dir / filename
        target.write_bytes(generate_png(color=color))
        print(f"[OK] Image: {target.relative_to(CRE_DIR)}")

    # 2. Audio Prompts
    audio_prompts_dir = ASSETS_DIR / "audio" / "prompts"
    audio_prompts_dir.mkdir(parents=True, exist_ok=True)

    prompts = [
        "busca_vaca.mp3",
        "busca_perro.mp3",
        "busca_gato.mp3",
        "busca_casa.mp3",
        "busca_pelota.mp3",
        "ordena_frase.mp3",
        "repite_palabra.mp3",
        "busca_vaca.wav",
    ]

    for p in prompts:
        target = audio_prompts_dir / p
        if p.endswith(".wav"):
            target.write_bytes(generate_wav())
        else:
            target.write_bytes(generate_mp3())
        print(f"[OK] Prompt Audio: {target.relative_to(CRE_DIR)}")

    # 3. Audio Hints / Scaffolding
    audio_hints_dir = ASSETS_DIR / "audio" / "hints"
    audio_hints_dir.mkdir(parents=True, exist_ok=True)

    hints = [
        "hace_muuu.mp3",
        "hace_guau.mp3",
        "hace_miau.mp3",
        "rebota_alto.mp3",
        "es_una_fruta.mp3",
    ]

    for h in hints:
        target = audio_hints_dir / h
        target.write_bytes(generate_mp3())
        print(f"[OK] Hint Audio: {target.relative_to(CRE_DIR)}")

    print("=" * 60)
    print("All multimedia assets generated successfully in:", ASSETS_DIR)
    print("=" * 60)


if __name__ == "__main__":
    populate_assets()
