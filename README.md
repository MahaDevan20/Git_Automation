# Git Helper

Git Helper is a local web app that makes common Git and GitHub tasks easy.
It runs on your computer only. It uses the Git and GitHub CLI (`gh`) tools that are already installed.

## What it can do

- **Put a project on GitHub**: pick a local folder and upload it as a new GitHub repository.
  You can add a `.gitignore` file and a `README.md` first.
- **Save my changes**: stage, commit, push, and pull your work.
- **Hide files**: build or update a `.gitignore` file.
  It finds common project types and never adds the same rule twice.
- **Try ideas safely**: create, switch, merge, delete, and abort branches.
- **Clone repo**: download a GitHub repository to this computer.
- **My repos**: list your GitHub repositories. Make them private or public, or delete them.
- **Setup check**: check that Git and `gh` are installed, and set your Git name and email.

Git Helper checks files before a commit or upload.
It warns you about secret files, secret text (like API keys), and large files.
It never overwrites an existing folder, remote, repository, or commit history.

## Requirements

- Python 3.10 or newer
- Git
- GitHub CLI (`gh`), signed in with `gh auth login`

## Install

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

On Windows, use `.venv\Scripts\activate` to activate the environment.

## Run

```bash
python app.py
```

Open `http://127.0.0.1:5050` in your browser.

To use a different port, set `GIT_HELPER_PORT` before you start the app.
For example:

```bash
GIT_HELPER_PORT=8000 python app.py
```

You can also set `GIT_HELPER_SECRET_KEY` to keep the same browser session key between restarts.
If you do not set it, the app makes a new key at each start.

## Safety

- The app listens on `127.0.0.1` only. Other computers cannot reach it.
- It accepts only local `Host` headers.
- Every change request needs a CSRF token from the page.
- Git commands run as argument lists, never through a shell.
- Folder paths and file paths are checked before use. Paths cannot leave the chosen folder.

## Tests

```bash
python -m pytest -q
```

## Project layout

```
app.py                  Flask routes and app setup
config.py               Settings and secret-scan patterns
core/                   Core logic (Git, GitHub, safety scan, .gitignore, security)
templates/index.html    Page shell
static/                 CSS and JavaScript for the page
templates_data/         Built-in .gitignore templates
tests/                  Automated tests
```
