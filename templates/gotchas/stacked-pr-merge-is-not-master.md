# GitHub "Merged" is not "on the default branch"

**Symptom.** A stacked follow-up PR shows **MERGED**. The default branch does not
contain the commits, and a later session finds the feature missing.

Measured on OpenChem Studio: two follow-up PRs were merged into feature branches
whose parent PRs had already been squash-merged.
`git merge-base --is-ancestor <merge-commit> origin/master` was false for both.

**Cause.** A pull request merges the head **into its base**. Stacking
(`gh pr create --base some-feature-branch`) is right only while that parent is
still the branch being integrated.

**Why it hides.** The MERGED badge, the merge commit and `gh pr view --json state`
all read as success, and CI can be green against the parent branch.

**Fix.** Before merging, check `gh pr view N --json baseRefName`. If the parent has
landed, `gh pr edit N --base <default>` and then merge. Call it shipped only when
`git merge-base --is-ancestor <sha> origin/<default>` is true.

## When you add to this file

The bar: >15 minutes, it failed *silently* or misleadingly, and it is not specific
to one repository.
