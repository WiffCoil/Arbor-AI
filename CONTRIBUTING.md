# Contributing

Spedicus AI is an experimental, open-source learning project. Contributions that
improve correctness, data-license tracking, model evaluation, usability, and
reproducibility are welcome.

## Local checks

```bash
python -m pip install -r requirements.txt
python -m unittest discover -s tests -v
```

Use the pull-request workflow on GitHub to propose focused changes. Avoid
committing proprietary training data, personal chat logs, API keys, or model
checkpoints trained on data you do not have rights to redistribute.

## Licensing

Code contributions are submitted under the MIT license included in LICENSE.
Datasets, weights, and third-party dependencies each keep their own licenses.
