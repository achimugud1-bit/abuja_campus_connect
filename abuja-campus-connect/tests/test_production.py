import os
from pathlib import Path
import subprocess
import sys


def test_production_bootstrap_disables_local_demo_credentials(tmp_path):
    root = Path(__file__).resolve().parents[1]
    env = dict(os.environ, DATA_DIR=str(tmp_path), DB_PATH=str(tmp_path / "campus.db"))
    env.pop("ADMIN_PASSWORD", None)
    env.pop("ADMIN_EMAILS", None)
    for key in ("RENDER", "FLASK_ENV", "RAILWAY_ENVIRONMENT"):
        env.pop(key, None)
    subprocess.run([sys.executable, "-c", "import app"], cwd=root, env=env, check=True)
    env["FLASK_ENV"] = "production"
    subprocess.run([sys.executable, "-c", """
from app import get_db
from werkzeug.security import check_password_hash
with get_db() as conn:
    rows = conn.execute("SELECT password_hash FROM users WHERE email IN (?, ?)",
                        ("team@abujacampusconnect.ng", "admin@abujacampusconnect.ng")).fetchall()
    assert len(rows) == 2
    assert all(not check_password_hash(row[0], password)
               for row in rows for password in ("admin1234", "demo1234"))
"""], cwd=root, env=env, check=True)
