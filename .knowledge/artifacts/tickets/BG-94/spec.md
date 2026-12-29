# Spec: Publish the repository with a cleaned history

**File:** `.knowledge/artifacts/tickets/BG-94/spec.md`
**Task ID:** BG-94
**Created:** 2026-12-29
**Status:** Implemented

---

## Overview

- **Summary.** The owner asked to make the repository public, once it was checked to be safe, and to link to it from a post. The check covered every pushed commit, the pull requests and their comments: no secret (gitleaks, and a pattern search for keys, tokens and database passwords, which found only placeholders and planted canaries), no book content (the owner's books never reached GitHub). It found agent tooling that came from a private template, in the tree and in the history, and personal email addresses in the commits' metadata.
- **Decision (the owner's).** Keep the private repository as an archive under a new name, and publish a new repository under the old name, with a history rewritten from the archive's `main`. A published repository cannot lose either finding, because GitHub keeps every pull request's commits.

## Success Criteria

- **S001-UNTRACK**: `main` stops tracking `.claude/commands/`, `.claude/context/`, `.claude/skills/`, `.claude/tools/` and `.agents/`; they stay on the owner's disk, git-ignored, and `make validate-context` and `make format-context` say so and pass where they are absent.
- **S002-OWN-WORDS**: the issue and pull-request templates and the READMEs of `.knowledge/` and `.knowledge/artifacts/` are rewritten in the project's own words; the template's pull-request summary workflow is removed.
- **S003-PUBLIC-DOCS**: `README.md`, `SECURITY.md`, `CONTRIBUTING.md`, `AGENTS.md`, the getting-started pages, the deployment page and the architecture overview say the repository is public; ADR-015 gets a dated note; the CHANGELOG says so.
- **S004-HISTORY**: the public history starts at the workspace's set-up (BG-3 and BG-4, as one first commit) and keeps every later commit of `main`; no commit holds a template file or an earlier version of the rewritten files; every author and committer email is the GitHub no-reply address; the last tree is identical to the archive's `main`.
- **S005-VERIFY**: on a fresh clone of the public repository, gitleaks and the pattern search find no secret, and searches find no template file, no personal email address and no book content.
- **S006-SETTINGS**: the public repository has Actions switched off and private vulnerability reporting on; the local clone's `origin` points to the archive.

## Test Strategy

- `make check` and `make docs` in a fresh worktree of the branch, which has none of the untracked tooling: what a clone of the public repository sees.
- The verification of S004 and S005 on the rewritten history before it is pushed, and again on a fresh clone of the public repository.

## Risks

- **Old commit messages.** They cite the archive's pull requests (`#105`); in the public repository those numbers point nowhere, or later to unrelated pull requests.
- **Old checkouts.** A checkout of an old commit in the owner's clone brings the tooling back as tracked files, and returning to `main` removes them from the disk; the archive's history restores them.
