# Quick Start

## 1. Install dependencies

```bash
uv sync
```

## 2. Configure

```bash
cp .env.example .env
# edit .env and set GOOGLE_API_KEY
```

## 3. Run

```bash
bash start.sh
```

Open http://localhost:3001, upload documents in the sidebar, click **Process**,
then ask questions in the Chat tab and inspect structure in Analysis.

## 4. Test

```bash
uv run pytest -q
uv run ruff check .
```

## 5. Verify isolation

1. Process a document in your normal browser window.
2. Open an incognito window at http://localhost:3001.
3. It should show an empty document list and its own session ID.
4. Upload a different document there; the first window keeps only its own data.
