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

The developer and reviewer come from the `dev:<name>` and `reviewer:<name>`
labels. Comments without a prefix are stored as ordinary comments.
