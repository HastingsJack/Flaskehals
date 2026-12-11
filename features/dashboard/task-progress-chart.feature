Feature: Task progress pie chart

  As a project manager
  I want a pie chart showing which tasks are not started, in progress or finished
  So that I can see how far the team is with its tasks

  # Replaces the scenario "Show the task status chart" in pr-task-status-dashboard.feature.
  # The status stored on a task ("approved") only says the specification was approved,
  # so it cannot show progress. Progress is derived from the task's synced pull requests:
  #   Not started: the task has no pull request
  #   Open PR:     the task has at least one open or draft pull request
  #   Finished:    the task only has merged or closed pull requests
  # The 14-day time window and the developer filter apply as for the other charts.
  # Figures come from Neo4j, so the dashboard does not call GitHub.

  Background:
    Given the project manager is authenticated
    And the application is connected to Neo4j
    And Neo4j contains tasks and pull requests

  Scenario: Show the task progress as a pie chart
    When I open the developer dashboard
    Then a pie chart should show the number of tasks per progress inside the time window
    And the slices should be "Not started", "Open PR" and "Finished"
    And the chart should have a title that includes the total number of tasks

  Scenario: A task without a pull request is not started
    Given a task has no pull request
    When I open the developer dashboard
    Then the task should be counted in the "Not started" slice

  Scenario: A task with an open pull request is in progress
    Given a task has an open pull request
    When I open the developer dashboard
    Then the task should be counted in the "Open PR" slice

  Scenario: A draft pull request counts as open
    Given a task only has a draft pull request
    When I open the developer dashboard
    Then the task should be counted in the "Open PR" slice

  Scenario: A task with only merged or closed pull requests is finished
    Given all pull requests of a task are merged or closed
    When I open the developer dashboard
    Then the task should be counted in the "Finished" slice

  Scenario: An open pull request wins over finished ones
    Given a task has one merged pull request and one open pull request
    When I open the developer dashboard
    Then the task should be counted once, in the "Open PR" slice

  Scenario: The slices add up to all tasks
    When I open the developer dashboard
    Then the numbers in the slices should add up to the number of tasks inside the time window

  Scenario: The chart follows the time window and developer filter
    When I open the developer dashboard or select a developer
    Then the pie chart should only count tasks inside the window
    And with a developer selected it should only count tasks assigned to that developer

  Scenario: Meaning does not rely on colour alone
    When I open the developer dashboard
    Then each slice should be identified by a legend with its name and number of tasks

  Scenario: No tasks inside the window
    Given no task is inside the time window
    When I open the developer dashboard
    Then a message should state that there are no tasks in the last 14 days
    And no empty pie chart should be displayed

# Technical constraints:
#
# - Framework: Streamlit. Use st.vega_lite_chart for the pie (arc mark), because
#   Streamlit has no native pie chart. Do not add new dependencies.
# - Slice colours follow the status colours already used: grey, green, purple.
# - The progress rule is plain Python in status_overview.py, reusing the existing
#   pull request status classification. Streamlit code only draws the chart.
# - Do not change what is stored in Neo4j or the task status "approved".
# - No automated UI tests. Test the progress rule and the query only.
