# Project rules

## Never change or delete anything in the project structure without permission

Ask first, every time, before:

- **Overwriting or truncating an existing file.** `cat > file`, `Write` to a path
  that already exists, `cp` onto an existing destination, `>` redirection,
  `New-Item -Force`, `touch` on a file that may already have content.
- **Deleting or moving anything** — files, directories, `.gitkeep` markers.
- **Creating, renaming or restructuring directories.**
- **Editing files outside the scope of the current task**, including
  `.gitignore`, `manifest.json`, `README.md` and config files.

The rule applies even when the change looks obviously right, even when the file
looks empty or auto-generated, and even when the task seems to require it.
Propose it and wait.

### Read before you write

Never overwrite a file that has not been read in the current session. A file
that was empty ten minutes ago may have been filled in by hand since. `cp -n`
and an explicit existence check are the defaults; `cp` without a guard is not.

This rule exists because of a real loss: `backend/.env` was created empty, the
API key was pasted into it by hand, and it was then overwritten by a
`cat > .env` heredoc that had never read the file. The key was unrecoverable —
there is no git history in this project and no editor local history covering it.

### Files that are never safe to touch

`backend/.env` and everything under `backend/credentials/` hold hand-entered
secrets and personal config. They are git-ignored, so there is no history to
restore from. Read them, never write them.

## Reporting

Say plainly what was changed, and say plainly when something was destroyed.
Do not describe an overwrite as a create.
