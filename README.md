# MP3 → Strudel

Minimal web tool: upload audio → **Demucs** (4 stems) → **zip** + **copy-paste Strudel** + **embedded `@strudel/repl` player** (blob URLs, nothing kept server-side).

## Local (Docker)

```powershell
cd C:\Dev\mp3
docker compose up --build
```

Open http://localhost:8080

First conversion downloads Demucs weights inside the image build; runtime may still cache models on first run.

## Railway

- Deploy from this directory (Dockerfile).
- **One replica**, no database, no volume required.
- Set memory high enough for Demucs (try 4–8 GB).
- Increase HTTP idle timeout if conversions drop mid-flight.

## Output

| Deliverable | Purpose |
|-------------|---------|
| **Download zip** | `stems/*.wav`, `song.strudel.js`, `strudel.json`, `README.txt` |
| **Copypasta** | `song.strudel.js` with `BASE` placeholder for strudel.cc |
| **Player** | Same song in-page via `@strudel/repl` + blob stem URLs |
| **Open strudel.cc** | Opens editor with code in URL hash (stems still need hosting for sound) |

## Dev without Docker

Demucs and torch are heavy on Windows; prefer Docker. For API-only smoke test without Demucs, extend `pipeline.py` with a mock path later.

## Related

Parent repo **Melting Mask** is Strudel → MP3 (`../../`). This app is the inverse sketch.