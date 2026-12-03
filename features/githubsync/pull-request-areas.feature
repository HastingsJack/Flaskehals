Feature: Classify pull requests into areas

  As a project manager
  I want each pull request classified into areas such as Frontend or DevOps
  So that reviewers can be matched to the type of work, not only to words in a title

  # The areas are: Frontend, Backend, Database, DevOps, Tests, Docs and Other.
  # Classification is deterministic: a fixed, ordered list of rules maps each changed
  # file path to one area. The first matching rule wins, so more specific rules
  # (Tests, DevOps, Docs) come before general ones (Backend). A file that matches no
  # rule is Other.
  # A pull request gets every area that covers at least 30% of its changed files.
  # No language model is involved, so the same files always give the same areas.
  # The application polls GitHub (flaskehals-sync). It does not receive webhooks,
  # so a pull request is classified the next time the sync runs.

  Background:
    Given the application is configured with GitHub and Neo4j settings

  # Classifying files

  Scenario Outline: Classify a file by its path
    Given a changed file with the path "<path>"
    When the file is classified
    Then its area should be "<area>"

    Examples:
      | path                       | area     |
      | src/components/Button.tsx  | Frontend |
      | static/site.css            | Frontend |
      | src/service/orders.py      | Backend  |
      | db/migrations/001.sql      | Database |
      | queries/load.cypher        | Database |
      | .github/workflows/ci.yml   | DevOps   |
      | Dockerfile                 | DevOps   |
      | infra/main.tf              | DevOps   |
      | tests/test_orders.py       | Tests    |
      | README.md                  | Docs     |
      | assets/logo.bin            | Other    |

  Scenario: The more specific rule wins
    Given a changed file "tests/test_orders.py"
    Then its area should be "Tests"
    And not "Backend", although it ends in ".py"

  Scenario: Matching ignores upper and lower case
    Given a changed file "SRC/APP.TSX"
    Then its area should be "Frontend"

  # Classifying a pull request

  Scenario: A pull request gets the areas that cover enough of its files
    Given a pull request changed 8 Python files and 2 CSS files
    When the pull request is classified
    Then its area should be "Backend"
    And "Frontend" should not be included, because it covers 20% of the files

  Scenario: A pull request can have several areas
    Given a pull request changed 5 CSS files and 5 Python files
    When the pull request is classified
    Then its areas should be "Frontend" and "Backend"

  Scenario: A pull request without changed files is Other
    Given a pull request has no changed files
    When the pull request is classified
    Then its area should be "Other"

  Scenario: Classification is deterministic
    When the same files are classified twice
    Then the areas should be identical

  # Sync and storage

  Scenario: The sync retrieves the changed files
    When the application synchronises with GitHub
    Then the changed file paths of each pull request should be retrieved

  Scenario: Store the areas in Neo4j
    When the application synchronises with GitHub
    Then each pull request should be linked to its areas
    And an area should exist only once

  Scenario: Re-syncing does not duplicate areas
    Given a pull request was already classified
    When the application synchronises again
    Then the pull request should still be linked once to each of its areas

  Scenario: Areas follow the files when a pull request changes
    Given a classified pull request gets new commits that change other files
    When the application synchronises again
    Then its areas should match the current files

  Scenario: Handle a failure retrieving files
    Given GitHub returns an error or a rate limit while retrieving the files of a pull request
    When the application synchronises
    Then the pull request should be stored without areas
    And the error should be reported without exposing the token

  # Mock data

  Scenario: Seeded pull requests have areas
    When I run the mock data seed
    Then every seeded pull request should be linked to one or more areas
    And the seeded areas should be spread over all the areas except Other
    And developers should have authored and reviewed pull requests in different areas

# Technical constraints:
#
# - Python, GitHub REST API (read-only), Neo4j. No new dependencies.
# - The rules and the 30% threshold are named constants in one module (pr_areas.py),
#   with no I/O, so they are unit-tested.
# - Model: (:PullRequest)-[:TOUCHES]->(:Area {name}). Merge Area on its name.
# - The sync reads the files of each pull request with the existing GitHub client and its
#   error and rate-limit handling. Stay read-only.
# - Do not call a language model to classify.
# - Seeded data keeps the "seeded" marker so it can be removed, as in mock-data-seeding.feature.
# - No automated UI tests. Test the rules, the threshold and the stored structure.
