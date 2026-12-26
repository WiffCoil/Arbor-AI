# How the people and things of the cartoons are made

A step-by-step guide for everybody who works on Spedicus, people and AI helpers. The code for it follows on the branch
`claude/realistic-things`; until then, the files named here are not all there yet.

## The idea

A cartoon has two styles of people:

- **people** (the default): painted once, like in an animated film, then cut into parts that a small program moves.
- **super toon**: drawn by the stage itself. They are also the reference for the painting, and what is shown when a
  computer cannot paint.

Everything is painted on the user's own computer with the picture model of `paint.py` (FLUX.2 klein 4B). Its license
(Apache 2.0) allows using the pictures. Nothing is taken from the internet, and nobody real is copied.

| Part | File |
|---|---|
| Looks of the 25 ready people, and what each word means | `spedicus/agent/stage/people.js` |
| Spedicus's own people, the choice of people for a story, lessons | `spedicus/agent/folk.py` |
| Painting a person | `spedicus/agent/puppets.py` |
| Checking, cutting out, finding the joints | the `puppet` job in `spedicus/agent/picture_worker.py` |
| Moving the painted parts | `spedicus/agent/stage/puppet.js` |
| Finished people: pictures and `puppet.json` | `spedicus/agent/stage/folk/NAME/` |
| Realistic things | `spedicus/agent/realistic.py`, `spedicus/agent/stage/real/` |

## A person, step by step

1. **Write the look down.** Age, build, haircut, clothes, hat, up to two extras and the colors, all chosen from fixed
   lists. That way the same look works for the drawing, the painting and the 3D films.
2. **Draw it.** The stage draws the person with the arms stretched out to the sides, and the head alone. Hair and hat
   are left out of the body picture, so that they do not cover the clothes.
3. **Choose the background.** Plain blue, or plain green if the person wears blue or purple. It is taken away later,
   so its color must not be in the person.
4. **Paint the body.** The drawing goes along as the reference picture, so pose, size and colors stay the same. The
   words name every piece of clothing.
5. **Paint the clothes alone.** The same picture without head and neck, as in photos of clothes in a shop. This gives
   a whole collar that a neck can disappear into.
6. **Paint the head**, calm and with the mouth closed, from the drawn head.
7. **Paint the faces from that head.** Nine more feelings, one with closed eyes and one speaking. The calm head is
   the reference each time, so it stays the same person.
8. **Check every painting by program.** Is the background plain? Does the shape match the reference? Are the arms
   stretched out? Is the head really gone? Has every eye a pupil? What fails is painted again, three times at most.
9. **Look at it.** Programs do not notice that a pirate wears a modern jacket. Somebody who is not told who it should
   be says what they see. If that is wrong, the words get better and it is painted again.
10. **Cut it out.** Take away the background, its light on the edges, shadows and specks. Give the hands the color of
    the face.
11. **Find the joints**: neck, shoulders, elbows, wrists, hips, knees and ankles. They go into `puppet.json`.
12. **Move it.** Arms and legs are strips of the picture that are bent in thin slices, so nothing tears. Faces fade
    into each other. Eyes and mouth are laid on top for blinking and speaking.
13. **Look at it in a film**, in all actions and all feelings, before it counts as finished.

## A thing, step by step

1. Describe it in one sentence: its whole shape, parts and colors.
2. Paint it on plain blue or green, complete, with space around it.
3. Cut it out and check that something sensible is left.
4. Ask somebody who was not told what it is. If they cannot name it, describe it better and paint it again.
5. Keep the picture and the words that worked.

## What Spedicus does by himself

- A story needs a person or thing that he does not have: he makes it with the same steps and keeps it.
- "Make the otter fluffier" or "give mom pink hair": `change_look` makes the new look and keeps it.
- "Make up a dentist for the cartoons": `change_look` makes a new person.
- What he learns while looking at his people is kept in `folk/lessons.json` in his home, and helps with the next one.
- His own people are in `people.json`, the wording for things in `real/notes.json`. In a private chat nothing is kept.
- If any of this fails, the film is made without it.

## Lessons learned the hard way

- What is not named becomes modern everyday clothes.
- Without "a neck and nothing below it", heads come with a whole chest.
- Hats, masks and full beards belong to the head picture, never to the body.
- "Remove the head" fails most with robes, armor and beards. Say exactly what stays.
- Animals sometimes get two heads or tails. Look at every picture.
- Three paintings at once are safe on a card with 24 GB. Five also worked, with 17 GB in use.

## Paint the ready people again

This needs the picture model and a graphics card. It paints only what is missing in the folder for the paintings, so
delete one painting to get just that one again.

```bash
python -m spedicus.agent.puppets OUT_FOLDER FOLDER_FOR_THE_PAINTINGS mom dad
```

Then look at the result in a film, and copy the good ones to `spedicus/agent/stage/folk`.

```bash
python -m unittest tests.test_realistic tests.test_cartoon -v
```

## Working on this together

These files belong together, so please say so before you change them: `folk.py`, `puppets.py`, `realistic.py`, the
`cut` and `puppet` jobs in `picture_worker.py`, and `people.js`, `hair.js`, `face.js`, `body.js` and `puppet.js`. New
words for looks have to be added to `folk.py` and `people.js`; a test compares the two.
