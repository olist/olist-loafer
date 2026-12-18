---
name: release
description: Release a new version of olist-loafer. Prepares the changelog in a pull request and, after it is merged, tags the release and publishes it on GitHub, which publishes the package on PyPI.
disable-model-invocation: true
---

# Release olist-loafer

A release has two stages: preparing the changelog in a pull request, and,
after the user merges it, tagging and publishing. Never merge the pull request
yourself. Publishing a release uploads the package to PyPI, which cannot be
undone: ask the user for confirmation before step 3.

Conventions:

- Versions follow Semantic Versioning, with PEP 440 pre-releases such as
  `7.1.0b1`. Tags and release names are the bare version, without a `v`
  prefix, such as `7.1.0`.
- The package version comes from the tag, through hatch-vcs. There is no
  version to bump in the code.
- `.github/workflows/release.yml` builds the package and publishes it on PyPI
  when a GitHub release is published. Pushing a tag or editing a release does
  not trigger it.

## 1. Prepare the changelog

1. Start from an up-to-date, clean `main`: `git fetch origin`, check that
   `git status` is clean, and that the latest run of the `tests` workflow on
   `main` passed (`gh run list --branch main --workflow tests.yml --limit 1`).
2. Read the `[Unreleased]` section of `CHANGELOG.md`. Stop if it is empty.
3. Propose the version, and wait for the user to confirm it: major for
   breaking changes, minor for additions and deprecations, patch for fixes
   only. Entries marked **Breaking** and entries under `Removed` count as
   breaking changes. Ask whether it is a pre-release.
4. Create the branch `chore/release-<version>` from `origin/main`.
5. In `CHANGELOG.md`:
   - Add `## [<version>] - <today, YYYY-MM-DD>` right below `## [Unreleased]`,
     so the existing entries move to the new version and `[Unreleased]` is
     left empty.
   - At the end of the file, change the `[unreleased]` link to
     `compare/<version>...HEAD` and add, below it,
     `[<version>]: https://github.com/olist/olist-loafer/compare/<previous>...<version>`.
6. If `src/loafer/.agents/skills/olist-loafer-upgrade/SKILL.md` exists and has
   an `Unreleased` section, rename it to the version.
7. Commit with `🔧 prepare the changelog for <version>`, push the branch,
   and open a pull request to `main` with the same title, listing the version
   and the main changes.
8. Stop and ask the user to merge the pull request. Continue only after they
   say it is merged.

## 2. Tag the release

1. `git fetch origin`, then confirm the pull request is merged and find the
   release commit: `gh pr view <number> --json state,mergeCommit`. The
   repository merges with squash or rebase, so there is no merge commit:
   `mergeCommit` is the changelog commit as it landed on `main`, with a
   different hash from the one on the release branch. Check that it is on
   `origin/main` (`git merge-base --is-ancestor <release commit> origin/main`)
   and that its subject starts with `🔧 prepare the changelog for <version>`.
2. Wait for the `tests` workflow of the release commit on `main` to pass
   (`gh run list --commit <release commit> --workflow tests.yml`). Stop and
   report if it fails.
3. Create an annotated tag on the release commit, never on the release branch,
   whose commit is not the one on `main`, nor on the tip of `main`, which may
   have moved on: `git tag -m "<version>" <version> <release commit>`. If the
   git configuration signs tags (`tag.gpgSign`), never pass `--no-sign`.
4. Check the version the build gets: `git checkout --detach <version>`, then
   `hatch version` must print exactly `<version>`. Go back to the previous
   branch afterwards.

## 3. Publish

Ask the user to confirm before this step, naming the version and saying that
it publishes the package on PyPI.

1. Push the tag: `git push origin <version>`. Check that
   `git ls-remote --tags origin <version>` (the `^{}` line) points to the
   release commit.
2. Create the release only after the tag is on the remote. Without the tag,
   GitHub creates it on the tip of the default branch. For a final release:

   ```console
   gh release create <version> --verify-tag --title <version> --generate-notes --latest
   ```

   For a pre-release, replace `--latest` with `--prerelease`.
3. Watch the `Build & Release` workflow run triggered by the release
   (`gh run list --workflow release.yml --limit 1`, then `gh run watch`), and
   report its result. When it passes, check that
   `https://pypi.org/pypi/olist-loafer/<version>/json` exists.
4. Update the local `main` to `origin/main` and delete the release branch,
   locally and on the remote if GitHub did not.

## If something goes wrong

- If the tag points to the wrong commit and the release was not published,
  delete the tag on the remote and locally, then go back to step 2.3.
- If the release workflow fails, do not delete or recreate the release:
  report the failure and the run URL to the user. A version uploaded to PyPI
  can never be uploaded again, even after deleting it.
