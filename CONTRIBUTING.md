# Contributing

Spedicus AI is an experimental, open-source learning project. Contributions that
improve correctness, data-license tracking, model evaluation, usability, and
reproducibility are welcome.

## Local checks

```bash
python -m pip install -r requirements.txt
python -m unittest discover -s tests -v
```

## Working together

Several people and their AI helpers work on this at the same time, so:

1. Start from the newest version: `git fetch origin`, then `git switch -c your-name/what-it-is origin/main`.
2. Work only on your own branches. Never push to `main` directly, and never force-push a branch of somebody else.
3. Look at the open pull requests first. If somebody is changing the same files, tell them before you begin.
4. Keep a pull request to one thing. Give it a title that everybody understands: Spedicus shows these titles to people who update.
5. Before you merge, bring in the newest `main` with `git merge origin/main` and wait until the checks are green. If two changes
   touch the same lines, keep what both of them do. Ask if that is not possible.
6. Do not rename or remove a tool, a setting or a saved file that others use without saying so in the pull request. The files that Spedicus keeps on a PC
   have to work after an update.

Use the pull-request workflow on GitHub to propose focused changes. Avoid
committing proprietary training data, personal chat logs, API keys, or model
checkpoints trained on data you do not have rights to redistribute.

## Licensing

Code contributions are submitted under the MIT license included in LICENSE.
Datasets, weights, and third-party dependencies each keep their own licenses.
