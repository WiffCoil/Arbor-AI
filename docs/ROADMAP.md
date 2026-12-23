# Task board

## Done
- Local agent that works on your files, with no credits
- Faster replies
- Internet search, a library it can study into, and learning from your corrections
- Saved chats with folders and search
- Short videos from a topic or script, with voiceover, music, sounds, captions, animation and a fact check
- Posting finished videos to YouTube
- In charge of other bots: they ask for a yes or no, and it learns from your corrections
- Safety protocol 10: it turns itself off when data or memory is leaking
- Reading pictures, photos of text and PDFs, scanned ones too
- Settings with color themes, private chats, and full deletion of chats
- Easy setup: it installs what it needs, so friends can download their own copy
- Voice: talk to it and hear it answer
- Guest access on your own network, with suggestions you approve

## Next
1. **Posting to TikTok and Instagram**, and on a schedule. See the plan below
2. **Image generation**, also for the videos: which model fits depends on the graphics card
3. **Training the model itself**: see [LEARNING.md](LEARNING.md) for what is still needed

## Ideas worth trying
- **Making pictures larger and sharper**, by opening them in [Upscayl](https://github.com/upscayl/upscayl)
- **Testing Spedicus for weak spots** with [garak](https://github.com/NVIDIA/garak), which works with Ollama

## Paused
- **Guest access from the internet**: for now, friends download their own copy instead

## Plan for posting to TikTok and Instagram

Checked in December 2026. Both need your own account and a free developer app, and change their rules often.

- **TikTok:** an app that TikTok has not reviewed can only post privately. The other way is to send the
  video to your TikTok inbox, where you finish and post it yourself in the app.
- **Instagram:** needs a professional account and a Meta developer app. Reels go through Meta's upload
  service. Whether your own account works without Meta's review still has to be tried.
- **Schedule:** let Spedicus make and post on fixed days, after you have approved the first few.

## Plan for image generation

- **Program:** [stable-diffusion.cpp](https://github.com/leejet/stable-diffusion.cpp). It is free, runs
  on Windows and offline, and needs no account. Ollama's own image feature was for Mac only when
  checked in December 2026.
- **Model:** Z-Image-Turbo. There is a [guide for 4 GB cards](https://github.com/leejet/stable-diffusion.cpp/wiki/How-to-Use-Z%E2%80%90Image-on-a-GPU-with-Only-4GB-VRAM),
  using smaller, lower-quality versions of the model.
- **How it would work:** a `make_image` tool that frees the chat model's memory, makes the picture,
  shows it in the chat and loads the chat model again.
- **Needed first:** the graphics card's memory size, several GB of free disk space, and a test on
  that PC. Nothing is built yet.

## Housekeeping
- Protect the `main` branch on GitHub
- Name a version as a save point
- Rename the GitHub repository to Spedicus
