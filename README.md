# Preliminary Healthcare Consultation Assistant

A web chat in which a patient describes a symptom to a General Physician AI. The AI advises on minor problems, passes the case to a specialist AI (Gastroenterologist, Orthopaedic, Cardiologist, Psychologist, Paediatrician, Ophthalmologist, Dermatologist), or tells the patient to see a real doctor. Every case is Green, Amber or Red. A rule layer checks every message before the model and can only raise the risk level. Nothing that identifies a person is stored. The model can run on the patient's own computer (Ollama, `llama3.2:3b`) or online (Gemini).

This is a preliminary check, not a diagnosis. It has not been clinically validated.

## Install and start (Windows)

1. Install Python 3.10 or newer from python.org and tick "Add Python to PATH".
2. Open the folder `finalsem\project`.
3. Double-click `setup.bat`. It checks Python, installs the packages, and tells you which models are available.
4. Choose how the assistant answers:
   - **On your own computer (no key, no internet):** install Ollama from https://ollama.com/download, then run `setup.bat --model` once (downloads about 2 GB).
   - **Online:** add a Gemini key to the `.env` file (steps in "Getting a Gemini key" below).
5. Double-click `run.bat`. The browser opens at http://127.0.0.1:8000. The "Model" box on the screen switches between the local model (the default; the text stays on this computer) and the online model (the text is sent to Gemini). The assistant never switches to the online model by itself: if the local model is not running, it shows a clear message.

If something fails, the window says what failed and what to do. Details are in `setup.log` and `app.log`. To rebuild the environment from nothing, run `setup.bat reset`.

## Getting a Gemini key (needed only for the online model)

The final build works without a key when it uses the local model. The online model, and the whole mid-semester build (`midsem\project`), need a Gemini key.

1. Open https://aistudio.google.com/apikey and sign in with a Google account.
2. Choose **Create API key** and copy the key.
3. In the project folder (`finalsem\project` or `midsem\project`), run `setup.bat` once. It creates a file called `.env` from `.env.example`.
4. Open `.env` in Notepad. Find the line `GEMINI_API_KEY=` and paste the key straight after the equals sign, with no spaces and no quotes, for example `GEMINI_API_KEY=your-key-here`. Save the file.
5. Double-click `run.bat`. If the key is missing the window says so, and the final build still works in local mode.

Keep the key private. Do not put it in a document, a chat or a repository: `.env` is ignored by git, and only `.env.example` (without a key) is shared. The free tier of the online service has small daily limits, so each user should use their own key.

## Stopping the application

Closing the run window also stops the application (a small watcher ends the server when the window is gone). You can also double-click `stop.bat` in the project folder. It stops the server and closes the run window, and it never stops Ollama or any other program. If port 8000 is busy, `run.bat` says so and starts the application on the next free port; the run window shows the address. The browser tab of a stopped application stays open and shows "not responding": close it by hand.

## Folders

| Folder | What it holds |
|---|---|
| `midsem/` | The first build: online model, five roles, chat only (application, report, presentation and knowledge-transfer document) |
| `finalsem/project/app` | Backend: rules, agents, router, orchestrator, output guard, Gemini and Ollama providers, SQLite store, API |
| `finalsem/project/frontend` | React screen: chat, model switch, history (built files are in `app/static`) |
| `finalsem/project/tests` | Automatic tests: `python -m pytest -q` |
| `finalsem/project/eval` | 38 hand-written cases, the scoring code and the measured results |
| `finalsem/docs` | Report, presentation, knowledge-transfer document and figures |

## Tests and evaluation

```
cd finalsem\project
.venv\Scripts\python -m pytest -q
.venv\Scripts\python eval\run_eval.py --name myrun --provider local --interval 0
.venv\Scripts\python eval\run_eval.py --name myrun_online --provider online --interval 6
```

The online evaluation uses free-tier quota; the local one needs only Ollama. Measured results are in `finalsem/project/eval/results`.

## Limits

- Not clinically validated; the keyword rules work for English only.
- The default is local only. The text goes to the online model only when the online model is chosen on purpose, and the screen says which model answered.
- The small local model routes and words less well than the online model (see the report for the measured numbers).
- Typed text is stored in plain text in a local SQLite file; a consultation can be deleted from the History screen.
- The free tier of the online service has small daily limits; each owner should use their own key.
