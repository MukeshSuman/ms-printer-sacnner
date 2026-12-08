"""Forgot the password? Run:  python -m app.reset_password  - the setup screen appears again."""
from .db.database import conn

with conn() as c:
    c.execute("DELETE FROM settings WHERE key='password'")
    c.execute("DELETE FROM sessions")
print("Password cleared. Open the web page to set a new one.")
