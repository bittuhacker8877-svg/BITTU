# MidxBanFix — Web Dashboard Edition

This is a new web dashboard based on the visible project context. It is not a web-port of the original compiled Android application.

## Run locally
- Python 3.11+
- `pip install -r requirements.txt`
- Set `ADMIN_PASSWORD` to a strong password.
- Set `FLASK_SECRET` to a long random secret.
- `python app.py`
- Open `http://localhost:5000`

## Deploy on Render
1. Upload this folder to a private GitHub repository.
2. Create a Render Web Service connected to that repository.
3. Build command: `pip install -r requirements.txt`
4. Start command: `gunicorn app:app`
5. Add environment variables `ADMIN_PASSWORD` and `FLASK_SECRET`.
6. Deploy.

## Important limitations
- Original `.so` modules were compiled for Android ARM64 / CPython 3.13 and will not load on standard Linux web hosting.
- Original source code for those compiled modules was not included, so they cannot be reliably recompiled or ported.
- The original `accs.txt` credential-like file and all native `.so` binaries are intentionally excluded from this web package.
- Guild UID form stores a request record and its manual status only. It does not send friend requests, guild join requests, create game accounts, or call Free Fire endpoints.
- Glory and members are manually entered records. No live game-data API is connected.
- For persistent records on a free host, configure persistent storage or an external database; ephemeral instances may lose SQLite data.
- Do not publish API tokens, passwords, or account credentials.


## Fix for Render TemplateNotFound: index.html
Keep `app.py`, `requirements.txt`, `templates/`, and `static/` together in the repository root (or set Render's Root Directory to the folder containing them). The app now uses absolute paths to its `templates` and `static` folders. After uploading all files, confirm that GitHub shows `templates/index.html`.
