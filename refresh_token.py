"""Extends the 60 day Instagram token and saves it back to GitHub Secrets."""
import os, subprocess
import requests

r = requests.get("https://graph.instagram.com/refresh_access_token", timeout=60,
                 params={"grant_type": "ig_refresh_token", "access_token": os.environ["IG_ACCESS_TOKEN"]})
if not r.ok:
    raise SystemExit(f"Token refresh failed: {r.text}")
subprocess.run(["gh", "secret", "set", "IG_ACCESS_TOKEN"], input=r.json()["access_token"],
               text=True, check=True)
