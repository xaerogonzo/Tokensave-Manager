<!-- readme: git-tab -->
### Releasing a project whose workflow builds the files

If the project's `release.yml` drafts a release from a `v<version>` tag, **📦 Release…** takes two clicks:

1. Pick the version and press **Prepare**. The Manager bumps the version and changelog in a temporary checkout of GitHub's default branch, so your own folder and branch are not touched.
2. Edit the summary and press **Make release**. It opens the pull request, waits for checks, merges, pushes the tag, waits for the build and checks the draft.
3. Try the installer, then press **Publish** on GitHub.

**Make release** is your permission to merge and tag that one release; the Manager never publishes or force-pushes. If a step fails it says why, and **Continue** resumes from there, also after closing the window.
