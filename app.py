# Nisha Homes Backend Pack v14 - standalone entry point
# Sirf port 7899 par chalega. Database project/container ke bahar
# /data volume mein rahegi (dekho nisha_backend.py DATA_DIR).
import os
import secrets

from flask import Flask, redirect

from nisha_backend import DATA_DIR, nisha_backend_bp

app = Flask(__name__)


def _secret_key():
    env_key = os.environ.get("FLASK_SECRET_KEY")
    if env_key:
        return env_key
    # Secret bhi data folder (project ke bahar) mein rakho, taaki
    # git pull / container rebuild par login session na toote.
    os.makedirs(DATA_DIR, exist_ok=True)
    path = os.path.join(DATA_DIR, ".flask_secret_key")
    if os.path.exists(path):
        with open(path) as f:
            return f.read().strip()
    key = secrets.token_hex(32)
    with open(path, "w") as f:
        f.write(key)
    return key


app.secret_key = _secret_key()
app.register_blueprint(nisha_backend_bp)


@app.route("/")
def home():
    return redirect("/backend-admin")


if __name__ == "__main__":
    # Sirf 7899 - koi aur port nahi.
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", "7899")))
