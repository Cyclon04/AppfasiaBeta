import os
import subprocess
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
PROMPTS_DIR = BASE_DIR / "assets" / "audio" / "prompts"
HINTS_DIR = BASE_DIR / "assets" / "audio" / "hints"

AUDIO_TEXT_MAP = {
    # Prompts
    PROMPTS_DIR / "busca_casa.mp3": "Busca la casa",
    PROMPTS_DIR / "busca_coche.mp3": "Busca el coche",
    PROMPTS_DIR / "busca_gato.mp3": "Busca el gato",
    PROMPTS_DIR / "busca_pelota.mp3": "Busca la pelota",
    PROMPTS_DIR / "busca_perro.mp3": "Busca el perro",
    PROMPTS_DIR / "busca_vaca.mp3": "Busca la vaca",
    PROMPTS_DIR / "clasifica_animales_y_juguetes.mp3": "Clasifica los animales y los juguetes",
    PROMPTS_DIR / "clasifica_comida_y_transporte.mp3": "Clasifica la comida y el transporte",
    PROMPTS_DIR / "juan_lleva_paraguas_por_que.mp3": "Juan lleva paraguas. ¿Por qué?",
    PROMPTS_DIR / "ordena_ayer_fuimos_al_parque.mp3": "Ordena: Ayer fuimos al parque",
    PROMPTS_DIR / "ordena_el_perro_corre.mp3": "Ordena: El perro corre",
    PROMPTS_DIR / "ordena_frase.mp3": "Ordena la frase correctamente",
    PROMPTS_DIR / "ordena_la_nina_come_manzana.mp3": "Ordena: La niña come una manzana",
    PROMPTS_DIR / "ordena_oracion_subordinada.mp3": "Ordena la oración",
    PROMPTS_DIR / "que_significa_estar_en_las_nubes.mp3": "¿Qué significa estar en las nubes?",
    PROMPTS_DIR / "repite_palabra.mp3": "Repite la palabra",

    # Hints / Scaffolding
    HINTS_DIR / "brilla_de_noche.mp3": "Brilla en el cielo de noche",
    HINTS_DIR / "dice_cuac.mp3": "Hace ¡cuac cuac!",
    HINTS_DIR / "donde_vivimos.mp3": "Es el lugar donde vivimos",
    HINTS_DIR / "empieza_con_ma.mp3": "Empieza con ma",
    HINTS_DIR / "empieza_con_pa.mp3": "Empieza con pa",
    HINTS_DIR / "empieza_con_sa.mp3": "Empieza con sa",
    HINTS_DIR / "es_una_fruta.mp3": "Es una fruta dulce",
    HINTS_DIR / "fruta_amarilla.mp3": "Es una fruta de color amarillo",
    HINTS_DIR / "fruta_verde_dulce.mp3": "Es una fruta verde y jugosa",
    HINTS_DIR / "hace_guau.mp3": "Hace ¡guau guau!",
    HINTS_DIR / "hace_miau.mp3": "Hace ¡miau miau!",
    HINTS_DIR / "hace_muuu.mp3": "Hace ¡muuu!",
    HINTS_DIR / "para_comer.mp3": "Sirve para comer",
    HINTS_DIR / "para_tomar_leche.mp3": "Sirve para tomar leche caliente",
    HINTS_DIR / "quema_y_calienta.mp3": "Quema y da mucho calor",
    HINTS_DIR / "rebota_alto.mp3": "Rebota muy alto",
    HINTS_DIR / "rebota_pelota.mp3": "Es redonda y rebota",
    HINTS_DIR / "va_por_las_vias.mp3": "Va por las vías del tren",
    HINTS_DIR / "vibra_la_lengua.mp3": "Haz vibrar la lengua: rrr",
}

def generate_audios():
    PROMPTS_DIR.mkdir(parents=True, exist_ok=True)
    HINTS_DIR.mkdir(parents=True, exist_ok=True)

    for target_path, text in AUDIO_TEXT_MAP.items():
        temp_wav = target_path.with_suffix(".temp.wav")
        # Run espeak-ng in Spanish with natural pitch and speed
        cmd_espeak = [
            "espeak-ng",
            "-v", "es-la",
            "-s", "140",
            "-p", "50",
            text,
            "-w", str(temp_wav)
        ]
        res = subprocess.run(cmd_espeak, capture_output=True)
        if res.returncode != 0:
            # Fallback to general spanish if es-la not available
            cmd_espeak[2] = "es"
            subprocess.run(cmd_espeak, check=True)

        # Convert to high-quality MP3 with ffmpeg
        cmd_ffmpeg = [
            "ffmpeg",
            "-y",
            "-i", str(temp_wav),
            "-codec:a", "libmp3lame",
            "-b:a", "128k",
            str(target_path)
        ]
        subprocess.run(cmd_ffmpeg, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)
        temp_wav.unlink(missing_ok=True)
        print(f"Generated {target_path.name}: '{text}'")

    # Also generate busca_vaca.wav if needed
    vaca_wav = PROMPTS_DIR / "busca_vaca.wav"
    cmd_vaca_wav = [
        "espeak-ng",
        "-v", "es-la",
        "-s", "140",
        "-p", "50",
        "Busca la vaca",
        "-w", str(vaca_wav)
    ]
    subprocess.run(cmd_vaca_wav, capture_output=True)
    print("All audio files successfully generated!")

if __name__ == "__main__":
    generate_audios()
