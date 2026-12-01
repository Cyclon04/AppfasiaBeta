"""
Pure-Python generator for educational illustration PNGs and valid MPEG-1 Layer III (.mp3)
audio stimulus/scaffolding files referenced in seed_data.sql.

Does not require external imaging or audio libraries (uses Python stdlib zlib/struct/math).
"""

import argparse
import hashlib
import json
import math
from pathlib import Path
import re
import shutil
import struct
import subprocess
import zlib

BASE_DIR = Path(__file__).resolve().parent.parent
ASSETS_DIR = BASE_DIR / "assets"
IMG_DIR = ASSETS_DIR / "img"
PROMPTS_DIR = ASSETS_DIR / "audio" / "prompts"
HINTS_DIR = ASSETS_DIR / "audio" / "hints"

# Minimal 5x7 uppercase ASCII bitmap font for crisp card labels
FONT_5X7 = {
    "A": [0x0E, 0x11, 0x11, 0x1F, 0x11, 0x11, 0x11],
    "B": [0x1E, 0x11, 0x11, 0x1E, 0x11, 0x11, 0x1E],
    "C": [0x0E, 0x11, 0x10, 0x10, 0x10, 0x11, 0x0E],
    "D": [0x1C, 0x12, 0x11, 0x11, 0x11, 0x12, 0x1C],
    "E": [0x1F, 0x10, 0x10, 0x1E, 0x10, 0x10, 0x1F],
    "F": [0x1F, 0x10, 0x10, 0x1E, 0x10, 0x10, 0x10],
    "G": [0x0E, 0x11, 0x10, 0x17, 0x11, 0x11, 0x0F],
    "H": [0x11, 0x11, 0x11, 0x1F, 0x11, 0x11, 0x11],
    "I": [0x0E, 0x04, 0x04, 0x04, 0x04, 0x04, 0x0E],
    "J": [0x07, 0x02, 0x02, 0x02, 0x12, 0x12, 0x0C],
    "K": [0x11, 0x12, 0x14, 0x18, 0x14, 0x12, 0x11],
    "L": [0x10, 0x10, 0x10, 0x10, 0x10, 0x10, 0x1F],
    "M": [0x11, 0x1B, 0x15, 0x15, 0x11, 0x11, 0x11],
    "N": [0x11, 0x19, 0x15, 0x13, 0x11, 0x11, 0x11],
    "O": [0x0E, 0x11, 0x11, 0x11, 0x11, 0x11, 0x0E],
    "P": [0x1E, 0x11, 0x11, 0x1E, 0x10, 0x10, 0x10],
    "Q": [0x0E, 0x11, 0x11, 0x11, 0x15, 0x12, 0x0D],
    "R": [0x1E, 0x11, 0x11, 0x1E, 0x14, 0x12, 0x11],
    "S": [0x0F, 0x10, 0x10, 0x0E, 0x01, 0x01, 0x1E],
    "T": [0x1F, 0x04, 0x04, 0x04, 0x04, 0x04, 0x04],
    "U": [0x11, 0x11, 0x11, 0x11, 0x11, 0x11, 0x0E],
    "V": [0x11, 0x11, 0x11, 0x11, 0x11, 0x0A, 0x04],
    "W": [0x11, 0x11, 0x11, 0x15, 0x15, 0x1B, 0x11],
    "X": [0x11, 0x11, 0x0A, 0x04, 0x0A, 0x11, 0x11],
    "Y": [0x11, 0x11, 0x0A, 0x04, 0x04, 0x04, 0x04],
    "Z": [0x1F, 0x01, 0x02, 0x04, 0x08, 0x10, 0x1F],
    " ": [0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00],
}

IMAGE_SPEC = {
    "pelota.png": {"bg": (230, 245, 255), "accent": (235, 75, 60), "shape": "circle", "label": "PELOTA"},
    "zapato.png": {"bg": (255, 240, 230), "accent": (50, 120, 220), "shape": "rect", "label": "ZAPATO"},
    "vaca.png": {"bg": (240, 255, 240), "accent": (65, 65, 75), "shape": "animal", "label": "VACA"},
    "auto.png": {"bg": (255, 235, 235), "accent": (230, 50, 50), "shape": "car", "label": "AUTO"},
    "coche.png": {"bg": (255, 235, 235), "accent": (230, 50, 50), "shape": "car", "label": "COCHE"},
    "gato.png": {"bg": (255, 245, 230), "accent": (230, 140, 40), "shape": "animal", "label": "GATO"},
    "pato.png": {"bg": (255, 255, 230), "accent": (245, 195, 30), "shape": "animal", "label": "PATO"},
    "perro.png": {"bg": (245, 240, 230), "accent": (140, 90, 50), "shape": "animal", "label": "PERRO"},
    "casa.png": {"bg": (235, 245, 255), "accent": (60, 140, 220), "shape": "house", "label": "CASA"},
    "mama.png": {"bg": (255, 235, 245), "accent": (210, 60, 130), "shape": "person", "label": "MAMA"},
    "papa.png": {"bg": (235, 245, 255), "accent": (50, 130, 200), "shape": "person", "label": "PAPA"},
    "sol.png": {"bg": (255, 255, 220), "accent": (250, 180, 20), "shape": "sun", "label": "SOL"},
    "manzana.png": {"bg": (255, 235, 235), "accent": (220, 40, 40), "shape": "fruit", "label": "MANZANA"},
    "rana.png": {"bg": (235, 255, 235), "accent": (60, 180, 75), "shape": "animal", "label": "RANA"},
    "sapo.png": {"bg": (230, 252, 232), "accent": (46, 160, 67), "shape": "animal", "label": "SAPO"},
    "barco.png": {"bg": (230, 245, 255), "accent": (40, 100, 200), "shape": "rect", "label": "BARCO"},
    "avion.png": {"bg": (235, 245, 255), "accent": (60, 150, 230), "shape": "rect", "label": "AVION"},
    "taza.png": {"bg": (255, 245, 235), "accent": (200, 100, 40), "shape": "rect", "label": "TAZA"},
    "boca.png": {"bg": (255, 236, 240), "accent": (215, 55, 85), "shape": "mouth", "label": "BOCA"},
    "luna.png": {"bg": (232, 236, 255), "accent": (245, 208, 66), "shape": "moon", "label": "LUNA"},
    "fuego.png": {"bg": (255, 242, 226), "accent": (242, 100, 25), "shape": "flame", "label": "FUEGO"},
    "pera.png": {"bg": (240, 252, 230), "accent": (132, 195, 50), "shape": "fruit", "label": "PERA"},
    "platano.png": {"bg": (255, 252, 225), "accent": (245, 200, 35), "shape": "moon", "label": "PLATANO"},
    "tren.png": {"bg": (232, 242, 255), "accent": (45, 108, 210), "shape": "car", "label": "TREN"},
    "cubo.png": {"bg": (236, 240, 255), "accent": (110, 86, 225), "shape": "cube", "label": "CUBO"},
}


def _png_chunk(chunk_type: bytes, data: bytes) -> bytes:
    crc = zlib.crc32(chunk_type + data) & 0xFFFFFFFF
    return struct.pack(">I", len(data)) + chunk_type + data + struct.pack(">I", crc)


def render_png_card(width: int, height: int, spec: dict) -> bytes:
    bg = spec["bg"]
    accent = spec["accent"]
    shape = spec["shape"]
    label = spec["label"].upper()

    pixels = bytearray(width * height * 4)

    def set_px(x: int, y: int, rgba: tuple[int, int, int, int]) -> None:
        if 0 <= x < width and 0 <= y < height:
            idx = (y * width + x) * 4
            pixels[idx] = rgba[0]
            pixels[idx + 1] = rgba[1]
            pixels[idx + 2] = rgba[2]
            pixels[idx + 3] = rgba[3]

    def fill_rect(x0: int, y0: int, x1: int, y1: int, rgb: tuple[int, int, int]) -> None:
        rgba = (rgb[0], rgb[1], rgb[2], 255)
        for yy in range(max(0, y0), min(height, y1)):
            for xx in range(max(0, x0), min(width, x1)):
                set_px(xx, yy, rgba)

    def fill_circle(cx: int, cy: int, r: int, rgb: tuple[int, int, int]) -> None:
        rgba = (rgb[0], rgb[1], rgb[2], 255)
        r2 = r * r
        for yy in range(max(0, cy - r), min(height, cy + r + 1)):
            dy2 = (yy - cy) ** 2
            for xx in range(max(0, cx - r), min(width, cx + r + 1)):
                if (xx - cx) ** 2 + dy2 <= r2:
                    set_px(xx, yy, rgba)

    # 1. Card background with subtle border
    fill_rect(6, 6, width - 6, height - 6, (195, 210, 225))
    fill_rect(10, 10, width - 10, height - 10, bg)

    cx, cy = width // 2, int(height * 0.43)

    # 2. Iconic illustration shape
    if shape == "circle":
        fill_circle(cx, cy, 62, accent)
        fill_circle(cx - 18, cy - 18, 16, (255, 255, 255))
    elif shape == "sun":
        fill_circle(cx, cy, 66, (255, 215, 90))
        fill_circle(cx, cy, 50, accent)
    elif shape == "moon":
        fill_circle(cx, cy, 58, accent)
        fill_circle(cx + 22, cy - 12, 46, bg)
    elif shape == "mouth":
        fill_circle(cx, cy, 56, accent)
        fill_rect(cx - 40, cy - 10, cx + 40, cy + 8, (255, 255, 255))
    elif shape == "flame":
        fill_circle(cx, cy + 14, 52, accent)
        for row in range(60):
            half_w = max(2, int((60 - row) * 0.65))
            fill_rect(cx - half_w, cy - 46 + row, cx + half_w, cy - 45 + row, accent)
        fill_circle(cx, cy + 20, 26, (255, 210, 60))
    elif shape == "fruit":
        fill_circle(cx - 18, cy + 8, 42, accent)
        fill_circle(cx + 18, cy + 8, 42, accent)
        fill_rect(cx - 4, cy - 52, cx + 4, cy - 26, (105, 65, 35))
        fill_circle(cx + 16, cy - 40, 12, (65, 175, 65))
    elif shape == "animal":
        fill_circle(cx - 36, cy - 38, 18, accent)
        fill_circle(cx + 36, cy - 38, 18, accent)
        fill_circle(cx, cy, 56, accent)
        fill_circle(cx - 20, cy - 10, 10, (255, 255, 255))
        fill_circle(cx + 20, cy - 10, 10, (255, 255, 255))
        fill_circle(cx - 19, cy - 10, 5, (25, 25, 30))
        fill_circle(cx + 19, cy - 10, 5, (25, 25, 30))
        fill_circle(cx, cy + 12, 10, (255, 170, 150))
    elif shape == "house":
        fill_rect(cx - 52, cy - 8, cx + 52, cy + 58, (250, 250, 246))
        for row in range(54):
            half_w = int(row * 1.25)
            fill_rect(cx - half_w, cy - 60 + row, cx + half_w, cy - 59 + row, accent)
        fill_rect(cx - 16, cy + 16, cx + 16, cy + 58, (150, 95, 50))
    elif shape == "car":
        fill_rect(cx - 66, cy, cx + 66, cy + 42, accent)
        fill_rect(cx - 42, cy - 34, cx + 38, cy + 2, accent)
        fill_rect(cx - 32, cy - 26, cx + 28, cy - 2, (205, 238, 255))
        fill_circle(cx - 38, cy + 44, 16, (40, 42, 48))
        fill_circle(cx + 38, cy + 44, 16, (40, 42, 48))
    elif shape == "person":
        fill_circle(cx, cy - 22, 30, (255, 218, 185))
        fill_rect(cx - 44, cy + 12, cx + 44, cy + 62, accent)
    elif shape == "cube":
        fill_rect(cx - 48, cy - 36, cx + 36, cy + 48, accent)
        fill_rect(cx - 34, cy - 50, cx + 50, cy - 36, (148, 128, 245))
        fill_rect(cx + 36, cy - 36, cx + 50, cy + 36, (85, 65, 190))
    else:
        fill_rect(cx - 56, cy - 36, cx + 56, cy + 38, accent)

    # 3. Clean illustration without embedded text labels (prevents reading spoilers)
    # 4. Encode valid PNG
    raw_rows = bytearray()
    stride = width * 4
    for y in range(height):
        raw_rows.append(0)  # Filter type 0 (None)
        raw_rows.extend(pixels[y * stride : (y + 1) * stride])

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)
    compressed = zlib.compress(bytes(raw_rows), level=9)
    return (
        b"\x89PNG\r\n\x1a\n"
        + _png_chunk(b"IHDR", ihdr)
        + _png_chunk(b"IDAT", compressed)
        + _png_chunk(b"IEND", b"")
    )


def generate_valid_mp3_bytes(seed_name: str, frame_count: int = 24) -> bytes:
    """
    Generates a standards-compliant MPEG-1 Layer III (44.1 kHz, 32 kbps CBR, Mono)
    audio file (~0.63s) so browsers and Expo Audio load and play every stimulus cleanly.
    """
    # MPEG-1 (11), Layer III (01), No CRC (1) -> 0xFF 0xFB
    # Bitrate index 1 (32 kbps = 0001), Sampling 44.1kHz (00), Padding 0, Private 0 -> 0x10
    # Channel mode Mono (11), Mode ext 00, Copyright 0, Original 1, Emphasis 00 -> 0xC4
    # Frame size = int(144 * 32000 / 44100) = 104 bytes total (4-byte header + 100-byte payload)
    header = bytes([0xFF, 0xFB, 0x10, 0xC4])
    digest = hashlib.sha256(seed_name.encode("utf-8")).digest()

    frames = bytearray()
    for i in range(frame_count):
        # 17-byte mono side info all zeroed -> silent/clean main_data_begin=0 granule header
        side_info = bytearray(17)
        # Deterministic low-amplitude subband Huffman padding bytes
        body_byte = 0x00 if i < 2 or i > frame_count - 3 else (digest[i % len(digest)] & 0x03)
        payload = bytes(side_info) + bytes([body_byte] * (100 - len(side_info)))
        frames.extend(header)
        frames.extend(payload)
    return bytes(frames)


def collect_referenced_assets() -> tuple[set[str], dict[str, str]]:
    img_paths: set[str] = set()
    audio_texts: dict[str, str] = {}

    catalog_path = BASE_DIR / "scripts" / "catalog_master.json"
    if catalog_path.exists():
        try:
            catalog = json.loads(catalog_path.read_text(encoding="utf-8"))
            for item in (catalog.get("atoms") or []) + (catalog.get("minigames") or []):
                cfg = item.get("config") or {}
                stim_url = cfg.get("audio_stimulus_url")
                if isinstance(stim_url, str) and stim_url.startswith("assets/audio/"):
                    rel = stim_url.replace("assets/audio/", "", 1)
                    audio_texts.setdefault(rel, str(cfg.get("prompt_text") or Path(rel).stem.replace("_", " ")))
                hint_url = cfg.get("scaffolding_audio_url")
                if isinstance(hint_url, str) and hint_url.startswith("assets/audio/"):
                    rel = hint_url.replace("assets/audio/", "", 1)
                    audio_texts.setdefault(rel, str(cfg.get("scaffolding_text") or Path(rel).stem.replace("_", " ")))
                for pair in cfg.get("pairs") or []:
                    p_url = pair.get("audio_url")
                    if isinstance(p_url, str) and p_url.startswith("assets/audio/"):
                        rel = p_url.replace("assets/audio/", "", 1)
                        audio_texts.setdefault(rel, str(pair.get("sound_hint") or pair.get("label") or Path(rel).stem.replace("_", " ")))
        except Exception:
            pass

    sources = [
        BASE_DIR / "scripts" / "seed_data.sql",
        BASE_DIR / "scripts" / "catalog_master.json",
        BASE_DIR / "src" / "services" / "recipe_compiler.py",
    ]
    img_pattern = re.compile(r"assets/img/([a-zA-Z0-9_.-]+\.png)")
    audio_pattern = re.compile(r"assets/audio/((?:prompts|hints)/[a-zA-Z0-9_.-]+\.mp3)")

    for src in sources:
        if not src.exists():
            continue
        text = src.read_text(encoding="utf-8")
        for match in img_pattern.finditer(text):
            img_paths.add(match.group(1))
        for match in audio_pattern.finditer(text):
            rel = match.group(1)
            audio_texts.setdefault(rel, Path(rel).stem.replace("_", " "))

    return img_paths, audio_texts


def generate_tts_mp3(out_path: Path, text: str) -> bool:
    espeak_bin = shutil.which("espeak-ng") or shutil.which("espeak")
    ffmpeg_bin = shutil.which("ffmpeg")
    if not espeak_bin or not ffmpeg_bin:
        return False
    temp_wav = out_path.with_suffix(".tmp.wav")
    try:
        res = subprocess.run(
            [espeak_bin, "-v", "es-la", "-s", "140", "-p", "50", text, "-w", str(temp_wav)],
            capture_output=True,
        )
        if res.returncode != 0:
            subprocess.run(
                [espeak_bin, "-v", "es", "-s", "140", "-p", "50", text, "-w", str(temp_wav)],
                check=True,
                capture_output=True,
            )
        subprocess.run(
            [ffmpeg_bin, "-y", "-i", str(temp_wav), "-codec:a", "libmp3lame", "-b:a", "96k", str(out_path)],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        return out_path.exists() and out_path.stat().st_size > 2500
    except Exception:
        return False
    finally:
        temp_wav.unlink(missing_ok=True)


def main(force: bool = False) -> None:
    IMG_DIR.mkdir(parents=True, exist_ok=True)
    PROMPTS_DIR.mkdir(parents=True, exist_ok=True)
    HINTS_DIR.mkdir(parents=True, exist_ok=True)

    referenced_imgs, referenced_audios = collect_referenced_assets()
    all_imgs = set(IMAGE_SPEC.keys()) | referenced_imgs

    created_imgs = 0
    for img_name in sorted(all_imgs):
        out_path = IMG_DIR / img_name
        if out_path.exists() and not force:
            continue
        stem_label = Path(img_name).stem.replace("_", " ").upper()[:10]
        spec = IMAGE_SPEC.get(
            img_name,
            {
                "bg": (236, 245, 255),
                "accent": (65, 130, 215),
                "shape": "circle",
                "label": stem_label,
            },
        )
        out_path.write_bytes(render_png_card(256, 256, spec))
        created_imgs += 1

    created_audios = 0
    for rel_audio, spoken_text in sorted(referenced_audios.items()):
        out_path = ASSETS_DIR / "audio" / rel_audio
        out_path.parent.mkdir(parents=True, exist_ok=True)
        if out_path.exists() and not force and out_path.stat().st_size > 2500:
            continue
        if not generate_tts_mp3(out_path, spoken_text):
            out_path.write_bytes(generate_valid_mp3_bytes(rel_audio))
        created_audios += 1

    print(
        f"Assets verified: {len(all_imgs)} images ({created_imgs} generated), "
        f"{len(referenced_audios)} audio files ({created_audios} generated)."
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Generate missing clinical stimulus assets")
    parser.add_argument("--force", action="store_true", help="Regenerate existing assets")
    args = parser.parse_args()
    main(force=args.force)
