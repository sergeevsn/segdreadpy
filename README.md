# segdreadpy

Pure-Python SEG-D reader core based on parsing logic from [MpSource](https://github.com/) `libSegD`.

The package is intentionally separated from Qt/C++ viewer code:

- input is `bytes`, `memoryview`, or `mmap`;
- parsed metadata is exposed as dataclasses;
- traces are lazy and decode samples to `numpy.ndarray` only on request;
- sample format decoders live in `segdreadpy.decoders`.

This first version focuses on SEG-D headers and demultiplexed traces. Multiplexed SEG-D and SEG-B are detected but not expanded yet.

## Install

```bash
python -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -e .
```

Development dependencies (pytest):

```bash
pip install -e ".[dev]"
```

## Usage

```python
from segdreadpy import SegDFile

with SegDFile.open("record.segd") as segd:
    print(segd.general.format_code, segd.general.sample_interval_ms)
    for trace in segd.iter_traces():
        samples = trace.samples()
        print(trace.channel_set_number, trace.trace_number, samples.shape)
```

## Tests

```bash
pytest -v
```

## Publish to GitHub

1. Create an empty repository on GitHub (for example `segdreadpy`, without README).
2. Replace `YOUR_USER` in `pyproject.toml` (`[project.urls]`) with your GitHub username or organization.
3. From this directory:

```bash
git remote add origin https://github.com/YOUR_USER/segdreadpy.git
git branch -M main
git push -u origin main
```

Or with GitHub CLI:

```bash
gh repo create segdreadpy --public --source=. --remote=origin --push
```

## License

MIT — see [LICENSE](LICENSE).
