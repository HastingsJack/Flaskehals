Feature: Reviewer suggestions for stuck pull requests

  As a project manager
  I want a suggested new reviewer for each stuck pull request, with an explanation
  So that I can remove review bottlenecks faster

  # Builds on review-bottlenecks.feature. A pull request is stuck when it has waited
  # longer than the stuck limit.
  # The suggestion is deterministic: it uses the existing developer scoring
  # (workload, relevance, experience level) from developer_scoring.py.
  # The language model is only used to write an explanation of the suggestion from the
  # retrieved facts. It never chooses the reviewer.
  # Relevance is scored on the pull request title only. A pull request has no task
  # specification, and its dev:, reviewer: and priority: labels are assignments, not topics.
  # Nothing is changed in Neo4j or on GitHub: the suggestion is shown only.

  Background:
    Given the project manager is authenticated
    And the application is connected to Neo4j
    And a pull request is stuck

  # Suggested reviewer column

  Scenario: Show a suggestion in the waiting table
    When I open the dashboard
    Then the waiting table should have a "Suggested reviewer" column
    And the stuck pull request should show the name of the suggested reviewer

  Scenario: Pull requests that are not stuck have no suggestion
    Given a pull request is waiting but not stuck
    When I open the dashboard
    Then its "Suggested reviewer" cell should be empty

  Scenario: Never suggest the current reviewer
    Given the stuck pull request has the reviewer "Peter"
    When the suggestion is calculated
    Then "Peter" should not be suggested

  Scenario: Never suggest the author
    Given the stuck pull request was authored by "Hans"
    When the suggestion is calculated
    Then "Hans" should not be suggested

  Scenario: The suggestion uses the current workload
    Given "Karen" has fewer open and waiting pull requests than the other developers
    When the suggestion is calculated
    Then "Karen" should rank above the others, all else being equal

  Scenario: The same data gives the same suggestion
    When the suggestion is calculated twice for the same data
    Then both suggestions should be identical

  Scenario: No suitable developer
    Given no other developer has a score above zero
    When I open the dashboard
    Then the "Suggested reviewer" cell should say "No suggestion"

  # Explanation
  # The explanation is asked for in the reviewer chat (reviewer-chat.feature). The waiting
  # table has no row selection and no explanation button.

  Scenario: Ask the chat why a reviewer is suggested
    When I ask the chat why a reviewer is suggested for a stuck pull request
    Then the answer should state the waiting time, the queue of the current reviewer and the score of the suggested reviewer

  Scenario: The explanation is written from retrieved data
    When the explanation is requested
    Then the language model should be given the waiting time, the queues and the score breakdown as evidence
    And it should only be asked for prose, so it cannot change which reviewer is suggested

  Scenario: The language model is only called when I ask
    When I open the dashboard
    Then the language model should not be called until I send a chat message

  Scenario: Explain without the language model
    Given the language model is not configured or fails
    When I ask the chat why a reviewer is suggested
    Then the chat should state that the assistant is unavailable

  Scenario: Asking about a pull request that is not stuck
    When I ask the chat for a suggestion for a pull request that is not stuck
    Then the chat should state that there is no suggestion because the pull request is not stuck

  Scenario: Show missing relevance information
    Given the title of the stuck pull request has no terms in common with any developer's history
    When the chat explains the suggestion
    Then it should say that relevance could not be scored

  # Data and robustness

  Scenario: The data comes from Neo4j
    When I open the dashboard
    Then developer history, workload and labels should be read from Neo4j
    And the dashboard should not use hardcoded data

  Scenario: Handle a Neo4j failure
    Given Neo4j is unavailable
    When I open the dashboard
    Then one error message should be displayed
    And no credentials or internal error details should be exposed

# Technical constraints:
#
# - Framework: Streamlit. The waiting table is a plain st.dataframe without row selection.
# - Ranking is plain Python and reuses developer_scoring.py. No ranking by the model.
# - The model is only asked for prose and never for a name. The suggested reviewer
#   is always the one from the ranking, so the model cannot change it.
# - The model is called once per chat message, never on a reload.
# - If OPENROUTER settings are missing, fail securely: show the facts only.
# - No automated UI tests. Test the ranking inputs, exclusions, determinism and the
#   prompt contents only.
# - No reassign button in this feature. Re-assigning stays on the Tasks page.
# - Do not change what is stored in Neo4j.
