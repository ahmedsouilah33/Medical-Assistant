# API FastAPI — logique des notebooks Medical Assistant & Text Reader

Ce dépôt expose sous forme d’API REST la logique des notebooks **MedicalAssistant_Groq2** et **TextReader_fixed** (sans Colab : pas de `files.upload`, montage Drive, ni `IPython.display`).

## Prérequis

- Python 3.11+
- **Tesseract OCR** installé sur la machine, avec les packs de langue **fra**, **eng**, **ara** (pour les routes OCR ordonnances / analyses).
- Si la commande `tesseract` n’est pas reconnue dans le terminal après installation : ajoutez dans **`.env`** une ligne **`TESSERACT_CMD`** avec le chemin complet vers `tesseract.exe` (ex. `C:\Program Files\Tesseract-OCR\tesseract.exe`), puis redémarrez `uvicorn`.
- **FFmpeg** recommandé si vous uploadez des audios non-WAV pour la transcription (conversion via `pydub`).
- Les routes qui **fusionnent** plusieurs MP3 (`speak-segments`, lecture d’email avec en-têtes, analyses vocales) utilisent **FFmpeg via le paquet `imageio-ffmpeg`** (binaire inclus dans le venv) : **aucune installation système de FFmpeg n’est obligatoire** pour celles-ci.
- Fichier **`.env`** à la racine (voir `.env.example`) avec au minimum `GROQ_API_KEY`.

## Installation

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
```

Éditez `.env` et renseignez `GROQ_API_KEY` (clé depuis [console Groq](https://console.groq.com)).

## Lancer le serveur

```bash
uvicorn main:app --reload --host 0.0.0.0 --port 8000
```

Documentation interactive : [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs)

## CORS

Toutes les origines sont autorisées (`allow_origins=["*"]`).

## Format audio

Les réponses qui incluent de l’audio renvoient un champ **`audio_mp3_base64`** : fichier **MP3 encodé en Base64** (décoder côté client pour obtenir le binaire `.mp3`).

Pour **entendre la voix sans décoder le Base64**, utilise les routes **`* /audio`** (réponse HTTP directe en `audio/mpeg`) : par exemple **`POST /api/medical/assistant/ask/audio`** avec le même JSON que `/assistant/ask`. Dans Swagger (`/docs`), après **Execute**, utilise le bouton de **téléchargement** du fichier ou ouvre le fichier `.mp3` avec ton lecteur.

---

## Router « Medical Assistant » (`/api/medical`)

| Méthode | Chemin | Description |
|--------|--------|-------------|
| `GET` | `/api/medical/medications/default-schedule` | Planning de médicaments par défaut (données fictives du notebook). |
| `POST` | `/api/medical/tts/speak` | JSON `{ "text", "lang"?, "slow"? }` → synthèse vocale d’un texte. |
| `POST` | `/api/medical/tts/speak/audio` | Même corps → **réponse directe en fichier MP3** (lecture / téléchargement). |
| `POST` | `/api/medical/tts/speak-segments` | JSON `{ "segments": [{"text","lang"},...], "pause_ms"? }` → fusion de plusieurs segments en un seul MP3. |
| `POST` | `/api/medical/tts/speak-segments/audio` | Même corps → **MP3 brut**. |
| `POST` | `/api/medical/prescription/read` | **multipart** : fichier image → OCR + langue détectée + `audio_mp3_base64` (lecture de l’ordonnance). |
| `POST` | `/api/medical/prescription/generate-image` | JSON `{ "content", "lang"? }` → image PNG factice en `image_png_base64`. |
| `POST` | `/api/medical/medications/announce-all` | JSON `{ "schedule"? }` (liste optionnelle de médicaments) → audio de tous les rappels. |
| `POST` | `/api/medical/medications/check-due` | JSON `{ "schedule"? }` → médicaments dus dans ±15 min + `audio_mp3_base64` ou `null` si rien à dire. |
| `POST` | `/api/medical/assistant/ask` | JSON `{ "question", "force_lang"?, "slow"? }` → réponse Groq + `audio_mp3_base64`. |
| `POST` | `/api/medical/assistant/ask/audio` | Même corps → **MP3 de la voix** (réponse binaire `audio/mpeg`, idéal pour **entendre** la réponse dans `/docs` ou enregistrer un fichier). |
| `POST` | `/api/medical/assistant/transcribe` | **multipart** : fichier audio → texte (Google Speech API via `speech_recognition`). |
| `POST` | `/api/medical/analysis/generate-image` | JSON résultats d’analyses (`patient`, `date`, `lang`, `values`) → `image_png_base64`. |
| `POST` | `/api/medical/analysis/read` | Même modèle JSON → détail par mesure + `audio_mp3_base64` (lecture commentée). |
| `POST` | `/api/medical/analysis/read-image` | **multipart** : image → OCR + `audio_mp3_base64` du texte extrait. |

### Exemple `POST /api/medical/assistant/ask`

```json
{
  "question": "Quels sont les symptômes courants d'une déshydratation légère ?",
  "force_lang": "fr",
  "slow": false
}
```

---

## Router « Text Reader » (`/api/text-reader`)

| Méthode | Chemin | Description |
|--------|--------|-------------|
| `POST` | `/api/text-reader/email/clean` | JSON `{ "raw_message" }` (email brut type Enron) → dictionnaire `from`, `to`, `subject`, `date`, `body`. |
| `POST` | `/api/text-reader/email/read-aloud` | JSON `{ "email": {...}, "force_lang"?, "read_headers"?, "slow"?, "header_lang"? }` → aperçu + `audio_mp3_base64` (en-têtes en `header_lang`, corps détecté ou forcé). |
| `POST` | `/api/text-reader/email/read-aloud/audio` | Même corps → **MP3 brut**. |
| `POST` | `/api/text-reader/text/read-aloud` | JSON `{ "text", "slow"? }` → langue détectée + `audio_mp3_base64`. |
| `POST` | `/api/text-reader/text/read-aloud/audio` | Même corps → **MP3 brut**. |
| `POST` | `/api/text-reader/dataset/clean-sample` | JSON `{ "raw_messages": [...], "limit"? }` → nettoyage des N premiers messages (sans fichier CSV : vous passez les chaînes). |
| `POST` | `/api/text-reader/dataset/stats` | JSON `{ "raw_messages": [...], "limit"? }` → statistiques sur les premiers emails nettoyés (langue, mots, durée estimée). |

---

## Santé

| Méthode | Chemin | Description |
|--------|--------|-------------|
| `GET` | `/health` | `{"status": "ok"}` |

---

## Structure du code

- `main.py` — application FastAPI, CORS, montage des routers.
- `routers/medical.py` — endpoints Medical Assistant.
- `routers/text_reader.py` — endpoints Text Reader.
- `services/` — logique métier (TTS, OCR, Groq, médicaments, analyses, emails).

Les notebooks d’origine restent dans le dossier ; ils ne sont pas exécutés par l’API.
