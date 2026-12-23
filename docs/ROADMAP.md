# Task board

## Done
- Local agent that works on your files, with no credits
- Faster replies
- Internet search, a library it can study into, and learning from your corrections
- Saved chats with folders and search
- Short videos from a topic or script, with voiceover, captions and pictures
- Safety protocol 10: it turns itself off when data or memory is leaking
- Reading pictures, photos of text and PDFs, scanned ones too
- Settings with color themes, private chats, and full deletion of chats
- Easy setup: it installs what it needs, so friends can download their own copy
- Voice: talk to it and hear it answer
- Guest access on your own network, with suggestions you approve

## Next
1. **Posting videos** to TikTok, Instagram and YouTube, through their official ways in
2. **A boss for other bots**: they ask, it answers yes or no, and learns from your corrections
3. **Image generation**, also for the videos: which model fits depends on the graphics card
4. **Training the model itself**: see [LEARNING.md](LEARNING.md) for what is still needed

## Ideas worth trying
- **Making pictures larger and sharper**, by opening them in [Upscayl](https://github.com/upscayl/upscayl)
- **Testing Spedicus for weak spots** with [garak](https://github.com/NVIDIA/garak), which works with Ollama

## Paused
- **Guest access from the internet**: for now, friends download their own copy instead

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
