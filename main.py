"""Point d’entrée pour lancer Résidence 512 avec `python main.py`."""
import os

from backend import create_app

app = create_app()

if __name__ == "__main__":
    app.run(
        host=os.environ.get("HOST", "127.0.0.1"),
        # Use a fresh port to avoid stale development-server processes.
        port=int(os.environ.get("PORT", "5056")),
        debug=os.environ.get("FLASK_DEBUG") == "1",
    )
