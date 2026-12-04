# UI and reliability update

Refined shared styling, responsive navigation, landing page, dashboard contribution forms, auth layouts, focus states and mobile grids. Fixed HTML attribute escaping, unsafe profile URL protocols, misleading sign-out behavior and stats requests on unrelated pages. Private HTML and ticket QR codes are no longer cached by the service worker; offline tickets now require internet, an intentional privacy trade-off. PWA install and generic offline fallback remain.

Python compilation, JS syntax checks and Jinja parsing passed. Flask runtime tests and browser checks remain unverified because Flask is absent and package installation is blocked by network restrictions. This is not a comprehensive security audit.

Local setup: create a virtual environment, run `pip install -r requirements-dev.txt`, then `pytest -q` and `python app.py`. See README for deployment.
