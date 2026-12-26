"""Development entry point: ``python run.py``.

Production should use a WSGI server instead, e.g.::

    gunicorn "market:create_app()"
"""

from market import create_app

app = create_app()

if __name__ == "__main__":
    # Debug mode follows the active config (on only when APP_ENV=development).
    app.run()
