"""Publishes the Reel at VIDEO_URL to Instagram, then records the topic."""
import json, os, time
from pathlib import Path
import requests

API = "https://graph.facebook.com/v27.0"


def call(method, path, **params):
    params["access_token"] = os.environ["IG_ACCESS_TOKEN"]
    r = requests.request(method, f"{API}/{path}", params=params, timeout=60)
    if not r.ok:
        # Print Meta's message only; the request URL contains the token.
        raise SystemExit(f"Instagram error {r.status_code}: {r.text}")
    return r.json()


def main():
    script = json.loads(Path("script.json").read_text(encoding="utf-8"))
    user = os.environ["IG_USER_ID"]
    caption = script.get("caption", "") + "\n\n" + " ".join(script.get("hashtags", []))
    box = call("POST", f"{user}/media", media_type="REELS",
               video_url=os.environ["VIDEO_URL"], caption=caption)["id"]
    for _ in range(40):
        status = call("GET", box, fields="status_code,status")
        if status["status_code"] == "FINISHED":
            break
        if status["status_code"] in ("ERROR", "EXPIRED"):
            raise SystemExit(f"Instagram could not process the video: {status}")
        time.sleep(15)
    else:
        raise SystemExit("Timed out waiting for Instagram to process the video")
    # No automatic retry here: a repeat could post the same Reel twice.
    print(call("POST", f"{user}/media_publish", creation_id=box))
    with open("history.txt", "a", encoding="utf-8") as f:
        f.write(script["topic"].replace("\n", " ") + "\n")


if __name__ == "__main__":
    main()
