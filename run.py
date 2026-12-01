import os
from app import create_app

app = create_app()

if __name__ == "__main__":
    # Local development only. Production runs Gunicorn through start.sh.
    # The debugger stays off unless you ask for it with FLASK_DEBUG=1.
    port = int(os.environ.get("PORT", 5000))
    app.run(host="127.0.0.1", port=port, debug=os.environ.get("FLASK_DEBUG") == "1")