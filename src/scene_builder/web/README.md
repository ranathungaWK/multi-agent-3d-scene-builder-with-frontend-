# web

The browser app. Start it with `uv run scene-builder-web`.

| File | What it does |
|---|---|
| `server.py` | Starts the local server and defines every address the pages call |
| `run_manager.py` | Starts, stops and resumes runs. Each run is a separate process, exactly like the terminal command |
| `run_reader.py` | Reads the saved progress and results of runs. Never changes them |
| `request_guard.py` | Refuses requests from other websites and adds safety headers |
| `static/` | The pages: `index.html`, `css/`, `js/` (`viewer.js` is the 3D view, `studio.js` takes the gallery pictures, `grain.js` draws the dotted background), `fonts/` and the 3D library in `vendor/` |
