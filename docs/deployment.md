# Deployment

This page covers the web app on Streamlit Community Cloud, releases, and the
documentation site. The procedure is the one used for the `metscore` app.

## Branches

- `main`: development. Every commit passes the checks (tests, ruff, strict
  documentation build), but it is not what users see.
- `production`: what Streamlit Community Cloud runs. It moves only at a
  release, by fast-forward to the release tag, so the deployed app is always a
  released version.

## Releasing a version

Versions follow `MAJOR.MINOR.PATCH`. The version is set once, in
`pyproject.toml`. The package reads it at run time (`lipocharts.__version__`),
and the report footer and the app footer show it.

1. Update `version` in `pyproject.toml`. Add the version's section to
   `CHANGELOG.md` (move the *Unreleased* entries under it, with the date). In
   `CITATION.cff`, set `version` and `date-released`.
2. Run the checks:

    ```bash
    uv run pytest
    uv run ruff check
    uv run ruff format --check
    uv run mkdocs build --strict
    ```

3. Commit, tag and push `main` with its tag:

    ```bash
    git commit -am "Release 1.0.0"
    git tag -a v1.0.0 -m "LipoCharts 1.0.0"
    git push --follow-tags
    ```

4. Move `production` to the tag and push it:

    ```bash
    git switch production
    git merge --ff-only v1.0.0
    git push origin production
    git switch main
    ```

    The first time, create the branch from the tag instead:
    `git branch production v1.0.0 && git push -u origin production`.

5. Update the app (see below).

## Streamlit Community Cloud

### App settings (set once, when the app is created)

| Setting | Value |
|---|---|
| Repository | `omilletlab/lipocharts` |
| Branch | `production` |
| Main file path | `src/lipocharts/app/streamlit_app.py` |
| Python version (*Advanced settings*) | 3.12, the version in `.python-version` |

The Python version can only be chosen when the app is deployed. To change it,
delete the app and deploy it again.

### Files Community Cloud reads

- `src/lipocharts/app/requirements.txt`, next to the entry point. Community
  Cloud reads the dependency file next to the entry point first. A file at
  the repository root would lose to `uv.lock`. It installs the package
  itself with its app extra (`.[app]`) and pins `metscore` from GitHub,
  because pip ignores `[tool.uv.sources]`. Keep that tag equal to the one in
  `pyproject.toml` (a test checks it).
- `.streamlit/config.toml` at the repository root. It is the only Streamlit
  configuration Community Cloud reads. A test keeps it in sync with
  `src/lipocharts/app/settings.py`, which the local launcher uses.

### After each release: reboot and check the version

`requirements.txt` does not change between releases (`.[app]`), so Community
Cloud may keep the environment it has already built. After pushing
`production`:

1. Open the app's *Manage app* panel and choose **Reboot app**.
2. In the logs, check that the new version is installed (a line such as
   `Successfully installed ... lipocharts-1.0.0 ...`).
3. Open the app and check the footer: `LipoCharts 1.0.0 · reference model
   general_population_20_90_20250717 · ...`.

If the footer still shows the old version, reboot again. If it still does,
delete the app and deploy it again with the settings above.

### How the package is installed

The package uses the `src/` layout, so the app can import `lipocharts` only if
it is installed. `src/lipocharts/app/requirements.txt` does that with the line
`.[app]`: Community Cloud runs from the repository root (Streamlit documentation,
"File organization"), so `.` is the
repository. No `requirements.txt` at the root is needed, and one would not be
used: the file next to the entry point is read first (Streamlit documentation,
"App dependencies").

### Visibility

The app is public, at <https://lipocharts.streamlit.app/>. The privacy behaviour of the app (no files or results kept)
is described in [Graphical interface](gui.md#privacy).

## Documentation site

The documentation is built with MkDocs (`mkdocs.yml`). The workflow
`.github/workflows/docs-pages.yml` publishes it to GitHub Pages at
<https://omilletlab.github.io/lipocharts/> on every push to `main`. It needs
*Settings* → *Pages* → *Source*: **GitHub Actions**.

To preview the site locally:

```bash
uv run mkdocs serve        # http://127.0.0.1:8000, reloads on changes
```

## Continuous integration

`.github/workflows/ci.yml` runs on every push and pull request. It runs the
tests on Python 3.11 to 3.14, ruff (lint and format check) and the strict
documentation build.
