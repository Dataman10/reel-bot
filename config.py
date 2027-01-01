# Change these to make the channel yours.
NICHE = "surprising but well established facts about technology and AI"
VOICE = "en-IN-PrabhatNeural"   # Hindi: "hi-IN-MadhurNeural" (also set LANGUAGE and a Hindi FONT)
LANGUAGE = "English"
HANDLE = "@hiteshdataman"
MODEL = "openai/gpt-oss-120b"
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"

# Free backups, used only when Groq or Edge TTS fails. Both run on the GitHub runner.
OLLAMA_IMAGE = "ollama/ollama:0.40.20"
OLLAMA_MODEL = "qwen2.5:3b"
PIPER_VOICE = "en_US-lessac-medium"   # English voice

# Pictures: free Cloudflare Workers AI. The same mascot appears in every scene.
IMAGE_MODEL = "@cf/black-forest-labs/flux-1-schnell"
CHARACTER = ("a cute small white robot mascot with big round blue eyes and an orange scarf")
STYLE = "3D animated movie style, cinematic lighting, vibrant colors, subject centered, no text"

# Trending news (Tavily). Only these sites are used.
USE_NEWS = True
NEWS_QUERY = "latest artificial intelligence and technology announcements"
NEWS_SITES = ["reuters.com", "apnews.com", "bbc.com", "theverge.com", "techcrunch.com",
              "arstechnica.com", "wired.com", "technologyreview.com"]
