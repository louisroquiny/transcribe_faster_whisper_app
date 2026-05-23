# Transcribe Faster Whisper App

Interface locale pour transcrire des videos/audio avec faster-whisper.

Fonctions :

- glisser-deposer une video ou un audio ;
- progression par chunks ;
- temps ecoule et temps restant estime ;
- telechargement en texte brut, texte avec timestamps, SRT, VTT et JSON ;
- parametres simples : modele, chunks, device, compute type.

## Installation Windows

```powershell
git clone https://github.com/louisroquiny/transcribe_faster_whisper_app.git
cd transcribe_faster_whisper_app
py -m venv .venv
.\.venv\Scripts\activate
pip install -r requirements.txt
```

Installe aussi `ffmpeg` et verifie qu'il est disponible :

```powershell
ffmpeg -version
ffprobe -version
```

## Lancement

```powershell
uvicorn app.main:app --reload
```

Puis ouvre :

```text
http://127.0.0.1:8000
```

## Conseils de configuration

CPU :

```text
model = turbo
chunk_minutes = 15
device = cpu
compute_type = int8
```

GPU NVIDIA :

```text
model = large-v3
chunk_minutes = 15
device = cuda
compute_type = float16
```

## Structure

```text
app/
  main.py              API FastAPI
  transcriber.py       logique faster-whisper, chunks, exports
  static/
    app.js             upload, polling, telechargements
    styles.css         interface
  templates/
    index.html         page principale
outputs/               resultats generes, ignore par git
uploads/               fichiers uploades, ignore par git
```
