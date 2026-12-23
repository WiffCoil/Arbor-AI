# How Spedicus learns

There are three levels. The first two work now. The third is prepared, not built.

## 1. Knowledge: works now

Ask it to study something ("Study how to look after oak trees"). It searches, reads up to
four pages and saves notes with their sources in `Spedicus-Library`. It searches those notes
in later chats. You can add your own files to the folder.

This does not change the model. It is like giving it a book to look things up in, which is
quicker than training, easy to correct, and shows where a fact came from. Notes can still be
wrong, because web pages and small models both make mistakes.

## 2. Corrections: works now

Under each answer are two buttons.

- **Not right** asks what to do differently. Spedicus remembers what you type in every later chat.
- **Good answer** saves the conversation as an example for level 3.

Both are stored in `.spedicus/feedback.jsonl` in your home folder. They stay on your PC, and
can include text from files it read.

## 3. Training the model itself: prepared

Fine-tuning changes the model using your good examples. It can teach a style or a habit. It
is a poor way to teach facts; use the library for those.

What is ready:

- The buttons collect examples as you use it.
- `python scripts/export_training.py` writes them in the `messages` format common training
  tools read. It leaves out conversations that contain an answer you marked as wrong.
- `python scripts/exam.py` measures how good a model is at eight real jobs, so you can tell
  whether training helped or did harm.

What is still needed:

1. **Examples.** Aim for a few hundred. Training on a handful usually makes a model worse.
2. **A graphics card with enough memory.** What fits depends on the card and the model.
3. **A training script**, chosen to suit the card, that also shows the model its list of tools.
4. **A pass on the exam.** Keep the new model only if it scores at least as well as the old
   one, with `--repeat 3`. Always keep the old one.

Spedicus does not train itself unattended. A model that learns from its own unchecked answers
tends to pick up its own mistakes, so your buttons decide what counts as good.
