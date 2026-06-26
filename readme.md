"""
censor_video.py — Censura automática de palabras en video
Usa Whisper para transcribir con timestamps y FFmpeg para silenciar.

Requisitos:
pip install openai-whisper
ffmpeg instalado en el sistema

Uso:
python censor_video.py -i video.mp4 -o video_censurado.mp4
python censor_video.py -i video.mp4 -o output.mp4 -w palabras.txt
python censor_video.py -i video.mp4 -o output.mp4 --palabras "droga,pistola,homicidio"
python censor_video.py -i video.mp4 --solo-timestamps (solo muestra, no procesa)
"""

El script transcribe el audio del video usando Whisper, que devuelve cada palabra con su timestamp exacto en segundos. Luego compara cada palabra contra una lista de términos sensibles. Las coincidencias se convierten en rangos de tiempo, con 50ms de margen a cada lado para que el corte suene natural. Esos rangos se pasan a FFmpeg como un filtro de audio que pone volumen a 0 solo en esos momentos, sin recodificar el video. El resultado es un archivo nuevo con las palabras silenciadas quirúrgicamente, dejando todo lo demás intacto.

comando :

python .\censor_video.py -i video.mp4 -o video_censurado.mp4
