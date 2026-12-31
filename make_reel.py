"""Writes a script, speaks it, and renders out/reel.mp4 with captions."""
import asyncio, json, os, random, subprocess, sys, textwrap, time
from pathlib import Path
import requests
from PIL import Image, ImageDraw, ImageFont
import config

OUT = Path("out")
HISTORY = Path("history.txt")


FORCE_BACKUP = os.environ.get("FORCE_BACKUP") == "true"


def with_retries(job, attempts=3):
    """Try a few times, waiting 1s then 2s, before giving up."""
    for i in range(attempts):
        try:
            return job()
        except Exception as e:
            if i == attempts - 1:
                raise
            print(f"Attempt {i + 1} failed: {e}")
            time.sleep(2 ** i)


def check(text):
    data = json.loads(text)
    lines = data.get("lines")
    if not data.get("topic") or not isinstance(lines, list) or len(lines) < 3 \
            or not all(isinstance(x, str) and x.strip() for x in lines):
        raise ValueError(f"Bad script: {data}")
    data["lines"] = lines[:8]
    tags = data.get("hashtags")
    data["hashtags"] = [str(t) for t in tags][:5] if isinstance(tags, list) else []
    data["caption"] = str(data.get("caption", ""))
    data["topic"] = str(data["topic"])
    return data


def make_prompt():
    past = HISTORY.read_text(encoding="utf-8").splitlines()[-60:] if HISTORY.exists() else []
    return (
        f"Write a 30 second Instagram Reel in {config.LANGUAGE} about {config.NICHE}. "
        f"Do not repeat these topics: {past}. Only state facts you are confident are true. "
        'Return JSON: {"topic": str, "lines": [6 to 8 short spoken sentences, the first is a hook], '
        '"caption": str, "hashtags": [5 strings starting with #]}'
    )


def groq_script(prompt):
    r = requests.post(
        "https://api.groq.com/openai/v1/chat/completions",
        headers={"Authorization": f"Bearer {os.environ['GROQ_API_KEY']}"},
        json={"model": config.MODEL, "messages": [{"role": "user", "content": prompt}],
              "response_format": {"type": "json_object"}},
        timeout=90,
    )
    r.raise_for_status()
    return check(r.json()["choices"][0]["message"]["content"])


def start_ollama():
    """Started only when needed, so normal runs stay fast."""
    subprocess.run(["docker", "run", "-d", "--name", "ollama", "-p", "127.0.0.1:11434:11434",
                    config.OLLAMA_IMAGE], check=True)
    with_retries(lambda: requests.get("http://127.0.0.1:11434", timeout=5).raise_for_status(), 6)
    subprocess.run(["docker", "exec", "ollama", "ollama", "pull", config.OLLAMA_MODEL], check=True)


def ollama_script(prompt):
    r = requests.post(
        "http://127.0.0.1:11434/api/chat",
        json={"model": config.OLLAMA_MODEL, "messages": [{"role": "user", "content": prompt}],
              "format": "json", "stream": False},
        timeout=600,
    )
    r.raise_for_status()
    return check(r.json()["message"]["content"])


def write_script():
    prompt = make_prompt()
    if not FORCE_BACKUP:
        try:
            return with_retries(lambda: groq_script(prompt))
        except Exception as e:
            print(f"::warning::Groq failed, using Ollama backup: {e}")
    start_ollama()
    return with_retries(lambda: ollama_script(prompt))


async def speak(text, path):
    import edge_tts
    await edge_tts.Communicate(text, config.VOICE, rate="+5%").save(str(path))


def piper_speak(text, path):
    subprocess.run([sys.executable, "-m", "piper", "-m", config.PIPER_VOICE,
                    "--data-dir", str(OUT), "-f", str(path), "--", text], check=True)


def voice_over(lines):
    """One voice for the whole Reel: if Edge fails on any line, Piper redoes all of them."""
    if not FORCE_BACKUP:
        try:
            paths = [OUT / f"{i}.mp3" for i in range(len(lines))]
            for line, path in zip(lines, paths):
                with_retries(lambda: asyncio.run(speak(line, path)))
            return paths
        except Exception as e:
            print(f"::warning::Edge TTS failed, using Piper backup: {e}")
    subprocess.run([sys.executable, "-m", "piper.download_voices", config.PIPER_VOICE,
                    "--download-dir", str(OUT)], check=True)
    paths = [OUT / f"{i}.wav" for i in range(len(lines))]
    for line, path in zip(lines, paths):
        piper_speak(line, path)
    return paths


def frame(text, colors, path):
    w, h = 1080, 1920
    top, bottom = colors
    column = Image.new("RGB", (1, h))
    for y in range(h):
        column.putpixel((0, y), tuple(int(a + (b - a) * y / h) for a, b in zip(top, bottom)))
    img = column.resize((w, h))
    draw = ImageDraw.Draw(img)
    font = ImageFont.truetype(config.FONT, 76)
    wrapped = "\n".join(textwrap.wrap(text, 20))
    draw.multiline_text((w / 2, h / 2), wrapped, font=font, fill="white", anchor="mm",
                        align="center", spacing=24, stroke_width=3, stroke_fill="black")
    draw.text((w / 2, 1560), config.HANDLE, font=ImageFont.truetype(config.FONT, 40),
              fill="white", anchor="mm")
    img.save(path)


def ffmpeg(*args):
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", *args], check=True)


def render(lines):
    OUT.mkdir(exist_ok=True)
    colors = random.choice([((20, 30, 80), (90, 30, 120)), ((5, 60, 70), (10, 20, 45)),
                            ((90, 25, 35), (30, 10, 50))])
    parts = []
    for i, (line, audio) in enumerate(zip(lines, voice_over(lines))):
        png, mp4 = OUT / f"{i}.png", OUT / f"{i}.mp4"
        frame(line, colors, png)
        ffmpeg("-loop", "1", "-framerate", "30", "-i", str(png), "-i", str(audio),
               "-c:v", "libx264", "-preset", "veryfast", "-pix_fmt", "yuv420p",
               "-c:a", "aac", "-b:a", "128k", "-ar", "44100", "-ac", "2", "-shortest", str(mp4))
        parts.append(f"file '{mp4.name}'")
    (OUT / "list.txt").write_text("\n".join(parts))
    ffmpeg("-f", "concat", "-safe", "0", "-i", str(OUT / "list.txt"),
           "-c", "copy", "-movflags", "+faststart", str(OUT / "reel.mp4"))


if __name__ == "__main__":
    script = write_script()
    render(script["lines"])
    (OUT / "script.json").write_text(json.dumps(script, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(script, ensure_ascii=False, indent=2))
