# Daily Reel bot
Groq writes a script, Edge TTS speaks it, FFmpeg renders it, Instagram publishes it.

## Setup
1. Switch your Instagram account to Creator or Business (free).
2. At developers.facebook.com create an app and add Instagram, "API setup with Instagram login".
   Add your account (as an Instagram tester if asked), allow instagram_business_content_publish,
   then generate a token. Note the token and your Instagram user ID.
3. Get a free API key at console.groq.com.
4. Create a PUBLIC GitHub repo and upload these files, including the .github folder.
5. Settings > Pages > Source: GitHub Actions.
6. Settings > Secrets and variables > Actions, add: GROQ_API_KEY, IG_USER_ID, IG_ACCESS_TOKEN,
   and GH_PAT (fine-grained token for this repo only, with Secrets: read and write).
7. Edit config.py (your handle and niche).

## Test first
Actions > Daily Reel > Run workflow with "Publish" unticked. Download the "reel" artifact and watch it.
Run again with it ticked to post. After that it runs daily by itself.

To pause: Actions > Daily Reel > "..." > Disable workflow.

Never put keys or tokens in the code. Check facts now and then: the AI can be wrong.

## Free backup
If Groq fails 3 times, Ollama writes the script. If Edge TTS fails, Piper does the voice.
Both run on GitHub's machine, not your computer. Test them: Run workflow with
"Test the free backup" ticked and "Publish" unticked. A yellow warning on a run means a backup was used.
