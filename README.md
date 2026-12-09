# Abuja Campus Connect

A Flask and SQLite application for finding campus events, joining study groups and sharing academic notes. Students can also message one another, browse internships and manage event tickets.

![Campus Connect home page with entry points for students](docs/screenshot.webp)

## Run locally

```sh
cd abuja-campus-connect
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-dev.txt
DATA_DIR="$(mktemp -d)" PAYSTACK_SECRET_KEY= AI_API_KEY= python -m flask --app app run --port 5001
```

Open http://127.0.0.1:5001. The command above uses disposable storage and simulated checkout. Run `python -m pytest` for the application suite. See the [application README](abuja-campus-connect/README.md) for configuration, deployment and backup restoration. Before hosting, verify persistent storage and change demo credentials. Live payment processing requires separate verification.
