"""Writes a script, speaks it, and renders out/reel.mp4 with captions."""
import asyncio, base64, io, json, os, random, subprocess, sys, time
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
        '"visuals": [one per line: a short picture description of what the robot mascot is doing, '
        'with concrete objects, no text, no real people or brands], "caption": str, '
        '"hashtags": [5 strings starting with #]}. Avoid exaggerated or disputed claims.'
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


W, H, FPS = 1080, 1920, 30


def ffmpeg(*args):
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", *args], check=True)


def gradient():
    top, bottom = random.choice([((35, 40, 120), (140, 40, 150)), ((0, 100, 110), (20, 25, 70)),
                                 ((160, 50, 60), (50, 20, 90))])
    column = Image.new("RGB", (1, H))
    for y in range(H):
        column.putpixel((0, y), tuple(int(a + (b - a) * y / H) for a, b in zip(top, bottom)))
    return column.resize((W, H))


def picture(visual, seed):
    """An AI picture cropped to 9:16. A gradient is used if it cannot be made."""
    def job():
        url = (f"https://api.cloudflare.com/client/v4/accounts/{os.environ['CF_ACCOUNT_ID']}"
               f"/ai/run/{config.IMAGE_MODEL}")
        r = requests.post(url, headers={"Authorization": f"Bearer {os.environ['CF_API_TOKEN']}"},
                          json={"prompt": f"{config.CHARACTER}, {visual}, {config.STYLE}",
                                "steps": 4, "seed": seed}, timeout=120)
        r.raise_for_status()
        data = base64.b64decode(r.json()["result"]["image"])
        return Image.open(io.BytesIO(data)).convert("RGB")
    try:
        img = with_retries(job)
    except Exception as e:
        print(f"::warning::Picture failed, using a plain background: {e}")
        return gradient()
    scale = max(W / img.width, H / img.height)
    img = img.resize((round(img.width * scale), round(img.height * scale)), Image.LANCZOS)
    left, top = (img.width - W) // 2, (img.height - H) // 2
    return img.crop((left, top, left + W, top + H))


def duration(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                          "-of", "csv=p=0", str(path)], check=True, capture_output=True, text=True)
    return float(out.stdout)


def caption_layer(words):
    """A few big words; the longest one is highlighted."""
    layer = Image.new("RGBA", (W, 520), (0, 0, 0, 0))
    draw = ImageDraw.Draw(layer)
    size = 104
    font = ImageFont.truetype(config.FONT, size)
    while size > 40 and max(draw.textlength(w, font=font) for w in words) > W - 140:
        size -= 6
        font = ImageFont.truetype(config.FONT, size)
    rows = [[]]
    for w in words:
        if rows[-1] and draw.textlength(" ".join(rows[-1] + [w]), font=font) > W - 140:
            rows.append([])
        rows[-1].append(w)
    key = max(words, key=len)
    y = 260 - (len(rows) - 1) * size * 0.65
    for row in rows:
        x = (W - draw.textlength(" ".join(row), font=font)) / 2
        for w in row:
            draw.text((x, y), w, font=font, anchor="lm", stroke_width=8, stroke_fill="black",
                      fill="#ffd23f" if w == key else "white")
            x += draw.textlength(w + " ", font=font)
        y += size * 1.3
    return layer


def scene(img, line, audio, out, index, total):
    """Slow zoom and pan, captions that pop in with the voice, and a progress bar."""
    seconds = duration(audio) + 0.15
    frames = int(seconds * FPS)
    words = line.split()
    chunks = [words[i:i + 3] for i in range(0, len(words), 3)]
    layers = [caption_layer(c) for c in chunks]
    letters = [len(" ".join(c)) for c in chunks]
    ends = [sum(letters[:i + 1]) / sum(letters) for i in range(len(chunks))]
    handle = ImageFont.truetype(config.FONT, 38)
    proc = subprocess.Popen(
        ["ffmpeg", "-loglevel", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24",
         "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-i", str(audio), "-af", "apad",
         "-c:v", "libx264", "-preset", "veryfast", "-pix_fmt", "yuv420p", "-c:a", "aac",
         "-b:a", "128k", "-ar", "44100", "-ac", "2", "-shortest", str(out)], stdin=subprocess.PIPE)
    start_time = 0.0
    current = -1
    for f in range(frames):
        t = f / max(frames - 1, 1)
        zoom = 1.04 + 0.14 * (t if index % 2 == 0 else 1 - t)
        cw, ch = W / zoom, H / zoom
        x = (W - cw) * (t if index % 3 == 0 else 0.5)
        y = (H - ch) * (1 - t if index % 3 == 1 else 0.5)
        canvas = img.resize((W, H), Image.BILINEAR, box=(x, y, x + cw, y + ch))
        i = next((k for k, e in enumerate(ends) if t <= e), len(chunks) - 1)
        if i != current:
            current, start_time = i, f / FPS
        pop = min(1.0, 0.75 + (f / FPS - start_time) * 2.5)
        layer = layers[i].resize((int(W * pop), int(520 * pop)), Image.BILINEAR)
        canvas.paste(layer, ((W - layer.width) // 2, 1300 - layer.height // 2), layer)
        draw = ImageDraw.Draw(canvas)
        draw.text((W / 2, 1640), config.HANDLE, font=handle, fill="white", anchor="mm",
                  stroke_width=3, stroke_fill="black")
        draw.rectangle((0, 0, W * (index + t) / total, 14), fill="#ffd23f")
        if f < 4 and index:  # quick flash between scenes
            canvas = Image.blend(canvas, Image.new("RGB", (W, H), "white"), 0.6 - f * 0.15)
        proc.stdin.write(canvas.tobytes())
    proc.stdin.close()
    if proc.wait():
        raise RuntimeError("ffmpeg failed")


def render(lines, visuals=None):
    OUT.mkdir(exist_ok=True)
    visuals = visuals if isinstance(visuals, list) else []
    seed = random.randint(1, 100000)
    parts = []
    for i, (line, audio) in enumerate(zip(lines, voice_over(lines))):
        visual = str(visuals[i]) if i < len(visuals) else line
        mp4 = OUT / f"{i}.mp4"
        scene(picture(visual, seed), line, audio, mp4, i, len(lines))
        parts.append(f"file '{mp4.name}'")
    (OUT / "list.txt").write_text("\n".join(parts))
    ffmpeg("-f", "concat", "-safe", "0", "-i", str(OUT / "list.txt"),
           "-c", "copy", "-movflags", "+faststart", str(OUT / "reel.mp4"))


if __name__ == "__main__":
    script = write_script()
    render(script["lines"], script.get("visuals"))
    (OUT / "script.json").write_text(json.dumps(script, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(script, ensure_ascii=False, indent=2))
