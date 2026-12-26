# Checkpoint 2026-12-26 — pre-harness-improvement batch

Reversible safety checkpoint taken BEFORE implementation lanes touch code.
All pending work in the listed sub-repos was committed as-is
(`checkpoint 2026-12-26 pre-harness-improvement batch`, author
`ai-stack agent <agent@localhost>`). No server was started or stopped;
profile A remains OFF, VRAM free is intentional.

## Checkpoint HEADs

| Repo | HEAD | Tree at commit |
|---|---|---|
| `apps/freefall` | `5b21decbaae8c7263447988c2f8f7c7e963a27cf` | clean after commit (2 deleted LibreOffice lock files committed as-is) |
| `engines/bench` | `ca74c833442c67c79d3e22ccecc634171c86f2f1` | clean after commit |
| `config` | `28aa6746f1c072dcbf22b5fa917a0039a2ff15b6` | clean after commit (note: untracked `speech.env` was committed as-is per instructions — remove before any push) |
| `voice` | `dac9596f8d959045cb6f8a56c9697c44053239c4` | clean after commit |
| `speech` | `111c4c068f61ff77cf396b9c9d8933e49dc3d51b` | clean after commit |
| `evals/osworld` | `07597ccd9d7bb4ef287def666ca8fa7b85a426c1` | clean after commit |
| `engines/gsalt` | not a git repo — skipped as a sub-repo | files captured in root commit (README/scripts + `basalt-v0.10.0-linux-x64.tar.gz`); extracted `basalt-*/` dist dir excluded by root `.gitignore` |
| root `~/projects/ai-stack` | `5b79f17b4434328db3327434858776c59ee75fde` | clean immediately after commit (1257 files, ~237 MB objects — well under the 2 GB stop threshold) |

Root repo was newly `git init`-ed for this checkpoint (`.git` was absent).
Root `.gitignore` excludes: `**/.venv/`, `**/venvs/`, `engines/toolchains/`,
`**/build*/`, `**/target/`, `**/__pycache__/`, `logs/`, `datasets/`,
`evals/results/`, `evals/speech/data/`, `evals/osworld/docker_vm_data/`,
`engines/gsalt/basalt-*/`, `*.gguf`, `_archive-2026-12-23/`, `toolchains/`.
Nested repos are recorded in the root commit as gitlinks only (mode 160000);
their contents live in their own checkpoint commits above.

Other repos found inside the root tree and captured as gitlinks only (not
checkpoint-committed by this lane): `evals/osworld-v2`
(`d1f4b375a118065825e157b940282bcde0af6cd5`, was clean), `engines/src/*`
(TabbyAPI, basalt, exllamav3, ignis, llama.cpp), `src/bench-research/*`.

## Tree-clean status

- All six checkpointed sub-repos: clean (`git status --porcelain` empty)
  immediately after their checkpoint commit.
- Root: clean immediately after `5b79f17`.
- Left uncommitted after this checkpoint (by design — this doc cannot
  contain its own commit hash): this file
  (`apps/freefall/docs/report-inputs/checkpoint-done.md`) and the short
  `SETUP_LOG.md` entry appended for this checkpoint.
- A concurrent `apps/freefall-w2/` directory appeared in the root tree
  after the root commit (04:34, another lane's work) — untouched here
  and not part of the checkpoint.

## How to roll back

Per sub-repo — undo everything done after the checkpoint, keeping history
(safe, creates a new revert commit):

```sh
git -C ~/projects/ai-stack/apps/freefall revert 5b21decbaae8c7263447988c2f8f7c7e963a27cf
git -C ~/projects/ai-stack/engines/bench  revert ca74c833442c67c79d3e22ccecc634171c86f2f1
git -C ~/projects/ai-stack/config         revert 28aa6746f1c072dcbf22b5fa917a0039a2ff15b6
git -C ~/projects/ai-stack/voice          revert dac9596f8d959045cb6f8a56c9697c44053239c4
git -C ~/projects/ai-stack/speech         revert 111c4c068f61ff77cf396b9c9d8933e49dc3d51b
git -C ~/projects/ai-stack/evals/osworld  revert 07597ccd9d7bb4ef287def666ca8fa7b85a426c1
```

Per sub-repo — hard return to the exact checkpoint state (DESTRUCTIVE:
discards later commits and uncommitted work in that repo):

```sh
git -C ~/projects/ai-stack/apps/freefall reset --hard 5b21decbaae8c7263447988c2f8f7c7e963a27cf
# ...same pattern with each repo's HEAD from the table above
```

Root — revert/hard-reset root docs/config/evals and gitlink pointers:

```sh
git -C ~/projects/ai-stack revert 5b79f17b4434328db3327434858776c59ee75fde
git -C ~/projects/ai-stack reset --hard 5b79f17b4434328db3327434858776c59ee75fde  # destructive
```

Caveat: a root reset alone does NOT roll back sub-repo contents — it only
moves gitlink pointers. Reset/revert each sub-repo individually (above)
to actually restore code, then `git -C ~/projects/ai-stack status` should
stop reporting modified gitlinks. Single-path restore also works, e.g.
`git -C ~/projects/ai-stack/apps/freefall checkout 5b21dec -- <path>`.
