# TrashTalk — waste, sorted.

A waste-disposal assistant for Nijmegen, built for a university pilot. The frontend uses HTML, CSS and plain JavaScript, served by Flask. Rasa supplies the conversational guidance.

## Start and stop the existing setup (TT-01)

### This configured Windows checkout

Run commands from the repository root in PowerShell. Use the existing environment and launchers; do not rerun an installer or `start.bat` for a normal restart. The legacy batch file installs dependencies on each run.

Start the two services:

```powershell
& .\.config\start_service.ps1 rasa
& .\.config\start_service.ps1 flask
```

Open **http://localhost:3000**. Rasa listens on http://localhost:5005. Both processes run in the background. The launchers refuse to start a second server on an occupied port.

Stop them with the local helper, which verifies that each recorded PID still belongs to this project before terminating its process tree:

```powershell
& .\.venv\Scripts\python.exe .config\stop_service.py flask
& .\.venv\Scripts\python.exe .config\stop_service.py rasa
```

To restart, stop first and then run the start commands above. Redacted service logs and PID records are in `.config/flask.log`, `.config/rasa.log` and `.config/*-process.json`. Check http://localhost:3000/api/check_rasa for backend availability.

These helpers are **local, ignored setup artifacts**, already present in this configured checkout, not files supplied by a fresh clone. They preserve the working Windows path handling and load the licence privately from `.env`. Never paste licence values into commands, logs or Git. `.env`, `.venv`, `.config` and `models` stay ignored.

Frontend changes do not require training. If the team's Rasa configuration changes, use the existing environment to train before restarting Rasa:

```powershell
& .\.venv\Scripts\python.exe .config\run_local.py rasa train
```

### Existing GitHub Codespace

Keep the Codespace's existing Python environment and `.env`. In two terminals at the repository root:

```bash
# Terminal 1
source .venv/bin/activate
rasa run --enable-api --cors '*' --interface 0.0.0.0 --port 5005
```

```bash
# Terminal 2
source .venv/bin/activate
python -m flask --app app run --host 0.0.0.0 --port 3000 --no-reload
```

Open the forwarded **port 3000** URL from the Codespaces Ports tab. The browser uses relative `/api/` URLs; Flask talks to Rasa inside the Codespace. There is no need to change frontend URLs. Press **Ctrl+C in each terminal** to stop. If flows have changed, run `rasa train` in the activated environment before starting Rasa.

## Pilot interface

- Four example questions help participants start: milk cartons, pizza boxes, batteries and bulky waste. All answers still come from Rasa; the interface does not add disposal rules.
- Send with the button or Enter. Shift+Enter adds a line; composition input is respected.
- Microphone listening and reading aloud start off. Dictation only fills the field. Review it and press Send yourself. Reading replies disables the microphone until speech stops. Browser support and microphone permission determine voice availability.
- Messages are rendered as text, with line breaks and safe HTTP/HTTPS links. HTML supplied in a message is never executed.
- Only one message can be in flight. Failed requests keep the draft, with no automatic resubmission. Clearing history discards late replies and waits for an outstanding request to finish before accepting another.
- Clear chat removes the existing browser history and frontend context. It does **not** create or reset a backend session. Session identity and isolation remain TT-13 work; the DB schema, storage API and backend sender contract are unchanged.
- Labels, keyboard focus, a skip link, reply announcements, reduced-motion support and responsive layouts support keyboard and screen-reader use, including 200% zoom.

## First-time setup reference

For a new Codespace, retain the project's devcontainer setup. The original dependency commands are below for new environments only; they are not part of starting the already working Windows setup.

```bash
pip install -U pip uv
uv venv
source .venv/bin/activate
uv pip install --extra-index-url https://europe-west3-python.pkg.dev/rasa-releases/rasa-pro-python/simple rasa-pro
uv pip install -r requirements.txt
```

Store your licence in the ignored `.env` file as `RASA_LICENSE=your_licence_value`, then run `rasa train`. Never commit credentials.
