Feature: Visual PR review overview on the dashboard

  As a project manager
  I want key numbers, polished charts, reviewer workload bars and a pull request list
  So that I can see the state of code review at a glance

  # Follows the layout of the mockup the user supplied:
  #   statistics cards, a trend chart, a status chart, reviewer workload and a PR list.
  # Everything is calculated from data already synced into Neo4j. No GitHub calls.
  # The time window slider and developer filter from pr-task-status-dashboard.feature
  # apply to the cards, charts and list. Reviewer workload is the current state.
  # This feature replaces the vega-lite task pie chart from task-progress-chart.feature
  # with a plotly chart. The progress rule (Not started, Open PR, Finished) is unchanged.

  Background:
    Given the project manager is authenticated
    And the application is connected to Neo4j
    And Neo4j contains developers, pull requests and tasks

  # Statistics cards

  Scenario: Show statistics cards at the top
    When I open the dashboard
    Then four cards should be displayed in one row above the charts
    And they should show "Open PRs", "Needs review", "Merged" and "Avg. time to merge"

  Scenario: Open PRs card
    Then "Open PRs" should be the number of open, non-draft pull requests

  Scenario: Needs review card
    Given an open pull request has a reviewer but no approval or request for changes
    Then it should be counted in "Needs review"
    And an approved pull request should not be counted

  Scenario: Merged card follows the time window
    When I set the slider to 7 days
    Then "Merged" should be the number of pull requests merged in the last 7 days

  Scenario: Average time to merge
    Given pull requests were merged inside the time window
    Then "Avg. time to merge" should be the average time from creation to merge, in hours
    And it should display "-" when nothing was merged inside the window

  # Charts

  Scenario: Show the pull request trend chart
    When I open the dashboard
    Then a line chart should show opened and merged pull requests per day
    And it should cover exactly the selected time window
    And days without activity should be displayed as zero

  Scenario: Show the pull request status chart
    When I open the dashboard
    Then a donut chart should show pull requests per status Draft, Open, Merged and Closed
    And each slice should use the status colour used on the task overview
    And a legend should name every slice with its number

  Scenario: Show the task progress chart
    When I open the dashboard
    Then a donut chart should show tasks per progress Not started, Open PR and Finished
    And the progress rule should be the one defined in task-progress-chart.feature

  Scenario: Charts without data
    Given no item is inside the time window
    Then a message should state that there is no data instead of an empty chart

  Scenario: Charts are readable and labelled
    Then each chart should have a title
    And colours should follow the application colour scheme
    And meaning should not rely on colour alone

  # Reviewer workload

  Scenario: Show the workload per reviewer
    Given reviewers have open pull requests assigned for review
    When I open the dashboard
    Then each reviewer should be shown with their name and number assigned
    And a progress bar should show the number relative to the busiest reviewer

  Scenario: Reviewers without assignments
    Given a developer has no pull requests assigned for review
    Then the developer should be shown with zero assigned and an empty bar

  # Pull request list

  Scenario: Show a pull request list
    When I open the dashboard
    Then a table should list pull requests with number, title, status, author and reviewer
    And the most recently updated pull requests should be listed first
    And only pull requests inside the time window should be listed

  Scenario: The review status is shown for open pull requests
    Given an open pull request has an approval
    Then its status should read "Approved"
    And an open pull request without a review outcome should read "Needs review"

  # Existing content

  Scenario: The developer cards stay below
    When I open the dashboard
    Then the developer cards from developer-dashboard.feature should be displayed below the charts and list

  Scenario: Handle a Neo4j failure
    Given Neo4j is unavailable
    When I open the dashboard
    Then one error message should be displayed instead of the data
    And no credentials or internal error details should be exposed

# Technical constraints:
#
# - Framework: Streamlit. Use plotly (st.plotly_chart) for the charts. This is the
#   only new dependency: add plotly to pyproject.toml and uv.lock.
# - Cards: st.columns + st.metric. Reviewer bars: st.progress. List: st.dataframe.
# - Calculations live in plain Python (status_overview.py or a new module), not in
#   Streamlit code, and are unit-tested. Figure building is kept in one small module.
# - Custom CSS stays limited to the single gradient rule from ui-color-scheme.
# - Do not change what is stored in Neo4j.
# - No automated UI tests. Test the calculations and queries only.
