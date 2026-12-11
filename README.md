# Flaskehals

PR Review Assistant: helps a project manager see where pull requests wait for
review and choose reviewers.

## Simulated reviews

The prototype runs with one GitHub account, so reviews are simulated with
comments. A comment counts as a review step when it starts with one of these
prefixes:

| Prefix                | Meaning                                         | Stage afterwards        |
|-----------------------|-------------------------------------------------|-------------------------|
| `[CHANGES_REQUESTED]` | The reviewer asks for changes                    | In rework               |
| `[READY_FOR_REVIEW]`  | The author has done the rework                   | Waiting for re-review   |
| `[APPROVED]`          | The reviewer approves the pull request           | Waiting for merge       |

Example of one review round:

1. The reviewer comments `[CHANGES_REQUESTED] Please add a test for the empty case.`
   The pull request is now *In rework*.
2. The author pushes the fix and comments `[READY_FOR_REVIEW] Added the test.`
   The pull request is now *Waiting for re-review*.
3. The reviewer comments `[APPROVED] Looks good.`
   The pull request is now *Waiting for merge*.

Without step 2 the time until the next review counts as rework, because the
reviewer cannot know the rework is done.

The developer and reviewer come from the `dev:<name>` and `reviewer:<name>`
labels. Comments without a prefix are stored as ordinary comments.
