
---
description: Commit changes, push branch, wait for GitHub merge, then sync main and clean up
agent: build
---

You are managing my Git workflow. Execute the following workflow carefully.

Commit message: $ARGUMENTS

### PHASE 1 — Pre-flight checks

1. Run `git status` and identify the current branch.
2. Make sure the current branch is NOT main or master.
3. Check that the branch has an upstream or identify its remote.
4. Inspect the changes using `git diff` and `git diff --cached`.
5. Check untracked files and look for sensitive files such as .env, credentials, API keys, etc.
6. Never discard or overwrite existing user changes.
7. If there are suspicious files, conflicts, or unexpected conditions, stop and ask me.

### PHASE 2 — Commit and push

1. Stage changes using `git add -A`.
2. Review the staged changes using `git diff --cached`.
3. If no changes exist, stop.
4. Create a commit:
   - Use the supplied commit message if provided.
   - Otherwise, generate a concise conventional commit message based on the changes.
5. Push the current branch:
   `git push -u origin <current-branch>`

6. Verify that the push succeeded.

### PHASE 3 — Wait for GitHub merge

STOP HERE.

Tell me:
- Commit hash and message.
- Branch name.
- Push status.
- That I can now merge the branch into main through GitHub.

Do not merge locally.
Do not switch branches.
Do not delete anything.

Wait for my explicit confirmation that the GitHub merge is complete.

### PHASE 4 — Synchronize and clean up

Only after I confirm the GitHub merge:

1. Verify the current branch and working tree.
2. Switch to main:
   `git switch main`
3. Pull the latest changes:
   `git pull --ff-only origin main`
4. Verify that the previously pushed branch has been merged into main.
5. Delete the local feature branch:
   `git branch -d <original-branch>`
6. Verify the final branch and Git status.

If any command fails, stop immediately and explain the error.
Never use force push, force delete, reset --hard, or automatic conflict resolution.

Finally, give me a concise summary of the completed workflow.
