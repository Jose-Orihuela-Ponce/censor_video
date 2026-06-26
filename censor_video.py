import argparse
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

# ─── Lista de palabras sensibles por defecto ──────────────────────────────────
PALABRAS_DEFAULT = [

    # ── HOMICIDIO Y SICARIATO ─────────────────────────────────────────────────
    "homicidio", "homicidios",
    "asesinato", "asesinatos", "asesinar", "asesinaron", "asesinó",
    "matar", "mato", "mató", "maten", "mata", "mataron", "matará",
    "sicario", "sicarios", "sicariato",
    "ejecución", "ejecuciones", "ejecutado", "ejecutaron",
    "cadáver", "cadaver", "cadáveres", "cadaveres",
    "cuerpo", "cuerpos",           # en noticias: "hallaron el cuerpo"
    "fallecido", "fallecidos", "fallecieron",

    # ── ARMAS DE FUEGO ────────────────────────────────────────────────────────
    "pistola", "pistolas",
    "revólver", "revolver", "revólveres", "revolvers",
    "bala", "balas",
    "disparo", "disparos", "disparar", "dispararon", "disparó",
    "balacera", "balaceras",
    "fusil", "fusiles",
    "escopeta", "escopetas",
    "metralleta", "metralletas",
    "munición", "municion", "municiones",
                     # parte de un arma, jerga policial peruana

    # ── ARMAS BLANCAS ─────────────────────────────────────────────────────────
    "cuchillo", "cuchillos",
    "navaja", "navajas",
    "puñal", "puñales",
    "machete", "machetes",
                    # jerga peruana: arma blanca o arma en general

    # ── EXPLOSIVOS ────────────────────────────────────────────────────────────
    "explosivo", "explosivos",
    "bomba", "bombas",
    "granada", "granadas",
    "dinamita",
    "detonador", "detonadores",

    # ── SECUESTRO Y EXTORSIÓN ─────────────────────────────────────────────────
    "secuestrador", "secuestradores",
    "extorsión", "extorsion", "extorsiones",
    "extorsionar", "extorsionaron", "extorsionado",
    "extorsionista", "extorsionistas",

    # ── NARCOTRÁFICO ─────────────────────────────────────────────────────────
    "narcotráfico", "narcotrafico",
    "narcotraficante", "narcotraficantes",
    "narco", "narcos",
    "cartel", "carteles",
    "droga", "drogas",
    "drogadicto", "drogadictos",
    "cocaína", "cocaina",
    "pasta base", "pastabase",     # muy común en Perú
    "PBC",                         # sigla pasta base de cocaína
    "crack",
    "heroína", "heroina",
    "fentanilo",
    "metanfetamina", "metanfetaminas",
    "anfetamina", "anfetaminas",
    "marihuana", "marijuana",
    "cannabis",

    # ── CORRUPCIÓN Y CRIMEN ORGANIZADO ────────────────────────────────────────
    "mafioso", "mafiosos", "mafia",

    # ── GROSERÍAS (español peruano y latinoamericano) ─────────────────────────
    "puta", "putas", "putazo",
    "mierda",
    "coño",
    "verga",
    "pendejo", "pendejos", "pendeja",
    "cabrón", "cabron", "cabrones",
    "imbécil", "imbecil",
    "idiota", "idiotas",
    "huevón", "huevon", "huevones",   # muy común en Perú
    "concha",                          # insulto fuerte en Perú
    "conchatumadre",
    "cojudo", "cojudos", "cojuda",     # insulto peruano frecuente
    "maricón", "maricon",
    "culiao",                          # insulto andino/peruano
    "reconcha",
    "poto",                            # según contexto puede ser ofensivo
]
# ─────────────────────────────────────────────────────────────────────────────

PORCENTAJE_CENSURA_DEFAULT = 0.7


def verificar_dependencias():
    """Verifica que whisper y ffmpeg estén disponibles."""
    try:
        import whisper  # noqa: F401
    except ImportError:
        print("ERROR: openai-whisper no está instalado.")
        print("       Instálalo con: pip install openai-whisper")
        sys.exit(1)

    result = subprocess.run(
        ["ffmpeg", "-version"], capture_output=True, text=True
    )
    if result.returncode != 0:
        print("ERROR: ffmpeg no está instalado o no está en el PATH.")
        sys.exit(1)


def cargar_palabras(archivo_palabras=None, palabras_extra=None):
    """Carga la lista de palabras a censurar."""
    palabras = set(w.lower() for w in PALABRAS_DEFAULT)

    if archivo_palabras:
        with open(archivo_palabras, "r", encoding="utf-8") as f:
            for linea in f:
                palabra = linea.strip().lower()
                if palabra and not palabra.startswith("#"):
                    palabras.add(palabra)

    if palabras_extra:
        for p in palabras_extra.split(","):
            palabras.add(p.strip().lower())

    return palabras


def extraer_audio(video_path, audio_path):
    """Extrae el audio del video como WAV mono para Whisper."""
    cmd = [
        "ffmpeg", "-y",
        "-i", str(video_path),
        "-ac", "1",          # mono
        "-ar", "16000",      # 16kHz (óptimo para Whisper)
        "-vn",               # sin video
        str(audio_path),
    ]
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        print(f"ERROR extrayendo audio:\n{result.stderr}")
        sys.exit(1)


def transcribir_con_timestamps(audio_path, modelo="small", idioma="es"):
    """
    Transcribe el audio con Whisper y devuelve lista de palabras con timestamps.
    Retorna: lista de dicts {"word": str, "start": float, "end": float}
    """
    import whisper

    print(f"  Cargando modelo Whisper '{modelo}'...")
    model = whisper.load_model(modelo)

    print("  Transcribiendo... (puede tardar dependiendo de la duración)")
    result = model.transcribe(
        str(audio_path),
        word_timestamps=True,
        language=idioma,
        verbose=False,
    )

    palabras = []
    for segment in result.get("segments", []):
        for word_info in segment.get("words", []):
            palabras.append({
                "word": word_info["word"].strip(),
                "start": round(word_info["start"], 3),
                "end": round(word_info["end"], 3),
            })

    return palabras, result.get("text", "")


def limpiar_texto(texto):
    """Normaliza una palabra para compararla sin signos ni mayusculas."""
    import re

    return re.sub(r"[^\w]", "", texto).lower()


def tokenizar_frase(texto):
    """Convierte una palabra o frase sensible en tokens comparables."""
    return [token for token in (limpiar_texto(p) for p in texto.split()) if token]


def calcular_rango_censura(inicio, fin, porcentaje=PORCENTAJE_CENSURA_DEFAULT):
    """Devuelve el tramo central que se silenciara dentro del rango detectado."""
    porcentaje = min(1.0, max(0.0, porcentaje))
    duracion = fin - inicio
    if duracion <= 0:
        return inicio, fin

    duracion_censura = duracion * porcentaje
    margen_audible = (duracion - duracion_censura) / 2
    return inicio + margen_audible, fin - margen_audible


def encontrar_palabras_sensibles(
    palabras_transcritas,
    palabras_censurar,
    porcentaje_censura=PORCENTAJE_CENSURA_DEFAULT,
):
    """
    Compara la transcripción contra la lista de palabras/frases y
    devuelve los rangos de tiempo a silenciar.
    """
    rangos = []
    encontradas = []

    palabras_simples = set()
    frases = []
    for palabra in palabras_censurar:
        tokens = tokenizar_frase(palabra)
        if len(tokens) == 1:
            palabras_simples.add(tokens[0])
        elif len(tokens) > 1:
            frases.append((tokens, palabra))

    frases.sort(key=lambda item: len(item[0]), reverse=True)
    tokens_transcritos = [limpiar_texto(item["word"]) for item in palabras_transcritas]
    indices_en_frase = set()

    for i, token_actual in enumerate(tokens_transcritos):
        if not token_actual:
            continue

        for tokens_frase, frase_original in frases:
            fin = i + len(tokens_frase)
            if tokens_transcritos[i:fin] == tokens_frase:
                inicio_item = palabras_transcritas[i]
                fin_item = palabras_transcritas[fin - 1]
                start, end = calcular_rango_censura(
                    inicio_item["start"],
                    fin_item["end"],
                    porcentaje_censura,
                )
                rangos.append((start, end))
                encontradas.append({
                    "palabra": frase_original,
                    "inicio": inicio_item["start"],
                    "fin": fin_item["end"],
                })
                indices_en_frase.update(range(i, fin))
                break

    for i, item in enumerate(palabras_transcritas):
        if i in indices_en_frase:
            continue

        # Limpiar signos de puntuación para comparar
        texto_limpio = tokens_transcritos[i]

        if texto_limpio in palabras_simples:
            # Añadir 50ms de margen a cada lado para cortar limpio
            start, end = calcular_rango_censura(
                item["start"],
                item["end"],
                porcentaje_censura,
            )
            rangos.append((start, end))
            encontradas.append({
                "palabra": item["word"],
                "inicio": item["start"],
                "fin": item["end"],
            })

    return rangos, encontradas


def fusionar_rangos(rangos, margen=0.1):
    """Fusiona rangos que se solapan o están muy cercanos."""
    if not rangos:
        return []

    rangos = sorted(rangos)
    fusionados = [rangos[0]]

    for start, end in rangos[1:]:
        prev_start, prev_end = fusionados[-1]
        if start <= prev_end + margen:
            fusionados[-1] = (prev_start, max(prev_end, end))
        else:
            fusionados.append((start, end))

    return fusionados


def construir_filtro_ffmpeg(rangos):
    """
    Construye el filtro de audio FFmpeg para silenciar los rangos dados.
    Usa 'volume=enable' para un silenciado limpio sin cortes bruscos.
    """
    if not rangos:
        return None

    partes = []
    for start, end in rangos:
        # volume=0 en el rango exacto, con fade de 10ms para evitar clicks
        partes.append(
            f"volume=enable='between(t,{start},{end})':volume=0"
        )

    return ",".join(partes)


def procesar_video(video_input, video_output, rangos):
    """Aplica el silenciado al video usando FFmpeg."""
    filtro = construir_filtro_ffmpeg(rangos)

    if filtro is None:
        print("  No se encontraron palabras sensibles. Copiando video sin cambios.")
        cmd = ["ffmpeg", "-y", "-i", str(video_input), "-c", "copy", str(video_output)]
    else:
        cmd = [
            "ffmpeg", "-y",
            "-i", str(video_input),
            "-af", filtro,
            "-c:v", "copy",     # video sin recodificar (más rápido)
            "-c:a", "aac",      # recodificar solo el audio
            "-b:a", "192k",
            str(video_output),
        ]

    print("  Procesando video con FFmpeg...")
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        print(f"ERROR en FFmpeg:\n{result.stderr}")
        sys.exit(1)


def guardar_reporte(encontradas, rangos_finales, output_path):
    """Guarda un JSON con el reporte de lo que fue censurado."""
    reporte = {
        "palabras_censuradas": encontradas,
        "rangos_silenciados": [
            {"inicio": s, "fin": e, "duracion_ms": round((e - s) * 1000)}
            for s, e in rangos_finales
        ],
        "total_palabras": len(encontradas),
        "total_rangos": len(rangos_finales),
    }
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(reporte, f, ensure_ascii=False, indent=2)
    return reporte


def main():
    parser = argparse.ArgumentParser(
        description="Censura automática de palabras sensibles en video",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    parser.add_argument("-i", "--input", required=True, help="Video de entrada")
    parser.add_argument("-o", "--output", help="Video de salida (default: input_censurado.mp4)")
    parser.add_argument("-w", "--palabras-archivo", help="Archivo .txt con palabras extra (una por línea)")
    parser.add_argument("--palabras", help="Palabras extra separadas por coma: 'droga,pistola'")
    parser.add_argument(
        "--modelo",
        default="small",
        choices=["tiny", "base", "small", "medium", "large"],
        help="Modelo Whisper (default: small). 'medium' es mas preciso, pero mas lento.",
    )
    parser.add_argument(
        "--solo-timestamps",
        action="store_true",
        help="Solo muestra timestamps, no procesa el video",
    )
    parser.add_argument(
        "--idioma",
        default="es",
        help="Idioma del audio (default: es). Usa 'auto' para autodetectar.",
    )
    parser.add_argument(
        "--reporte",
        action="store_true",
        help="Guarda un archivo JSON con el reporte de censura",
    )

    args = parser.parse_args()

    # ── Validaciones ──────────────────────────────────────────────────────────
    verificar_dependencias()

    video_input = Path(args.input)
    if not video_input.exists():
        print(f"ERROR: No se encuentra el archivo '{video_input}'")
        sys.exit(1)

    if args.output:
        video_output = Path(args.output)
    else:
        stem = video_input.stem
        video_output = video_input.parent / f"{stem}_censurado.mp4"

    # ── Cargar palabras ───────────────────────────────────────────────────────
    palabras = cargar_palabras(args.palabras_archivo, args.palabras)
    print(f"\n{'─'*50}")
    print(f"  Video de entrada : {video_input}")
    print(f"  Video de salida  : {video_output}")
    print(f"  Modelo Whisper   : {args.modelo}")
    print(f"  Palabras en lista: {len(palabras)}")
    print(f"{'─'*50}\n")

    # ── Extraer audio ─────────────────────────────────────────────────────────
    with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp:
        audio_tmp = tmp.name

    try:
        print("[1/4] Extrayendo audio...")
        extraer_audio(video_input, audio_tmp)

        # ── Transcribir ───────────────────────────────────────────────────────
        print("[2/4] Transcribiendo con Whisper...")
        idioma = None if args.idioma == "auto" else args.idioma
        palabras_transcritas, texto_completo = transcribir_con_timestamps(
            audio_tmp, args.modelo, idioma
        )

        print(f"\n  Transcripción completa:\n  {texto_completo[:300]}{'...' if len(texto_completo) > 300 else ''}\n")

        # ── Buscar palabras sensibles ─────────────────────────────────────────
        print("[3/4] Buscando palabras sensibles...")
        rangos, encontradas = encontrar_palabras_sensibles(palabras_transcritas, palabras)
        rangos_finales = fusionar_rangos(rangos)

        if encontradas:
            print(f"\n  ✓ Se encontraron {len(encontradas)} palabra(s) a censurar:\n")
            for item in encontradas:
                print(
                    f"    [{item['inicio']:6.2f}s → {item['fin']:6.2f}s]  '{item['palabra']}'"
                )
            print()
        else:
            print("  ✓ No se encontraron palabras sensibles en la lista.\n")

        if args.solo_timestamps:
            print("  Modo --solo-timestamps: no se procesa el video.")
            return

        # ── Procesar video ────────────────────────────────────────────────────
        print("[4/4] Aplicando censura al video...")
        procesar_video(video_input, video_output, rangos_finales)

        # ── Reporte ───────────────────────────────────────────────────────────
        if args.reporte and encontradas:
            reporte_path = video_output.with_suffix(".reporte.json")
            guardar_reporte(encontradas, rangos_finales, reporte_path)
            print(f"\n  Reporte guardado en: {reporte_path}")

        print(f"\n{'─'*50}")
        print(f"  ✅ Video listo: {video_output}")
        print(f"  Palabras censuradas: {len(encontradas)}")
        print(f"  Segmentos silenciados: {len(rangos_finales)}")
        print(f"{'─'*50}\n")

    finally:
        # Limpiar audio temporal
        if os.path.exists(audio_tmp):
            os.unlink(audio_tmp)


if __name__ == "__main__":
    main()
