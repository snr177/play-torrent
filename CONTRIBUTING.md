# Contributing

Thanks for helping! Bug reports, ideas and pull requests are all welcome.

## Set up

Follow the Quick start for your OS in the [README](README.md#quick-start). To work on the interface, install Node.js 20+ and the frontend packages:

```bash
cd frontend && npm install && cd ..
```

On Windows, use `venv\Scripts\python` wherever these docs say `venv/bin/python`.

## Develop

```bash
venv/bin/python run.py --dev       # API on http://127.0.0.1:8765
cd frontend && npm run dev         # UI with live reload on http://127.0.0.1:5173
```

## Before opening a pull request

```bash
venv/bin/python -m unittest discover -s tests -t .
cd frontend && npm run lint && cd ..
venv/bin/python run.py --build     # if you changed the frontend: commit frontend/dist too
```

The end-to-end tests start a real server and a local libtorrent seeder, so they need no internet connection.

## Guidelines

- Keep the backend free of UI code: `backend/core/` is plain Python plus libtorrent.
- Put anything that differs between macOS, Windows and Linux in `backend/core/osutils.py`.
- Anything that changes state goes through the API with the `X-MTL-Client` header (see `backend/security.py`).
- Add a test for behaviour you change, especially in `core/engine.py`, `core/watch.py` and `core/streaming.py`.
- Don't add features whose purpose is to get around DRM or access controls.
