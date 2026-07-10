# Video Background Remover API

Python FastAPI service that removes video backgrounds using rembg + OpenCV.

## Local setup

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python main.py
```

API runs at `http://localhost:8000`.

## Output formats

- Transparent WebM (requires FFmpeg)
- Green screen MP4
- Custom color MP4

## Cloud Run

```bash
gcloud run deploy video-bg-remover --source . --region us-central1 --allow-unauthenticated --memory 4Gi --cpu 2 --timeout 3600
```
