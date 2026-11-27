Feature: Pull request and task status charts on the dashboard

  As a project manager
  I want charts showing the status of pull requests and tasks
  So that I can see how work is progressing and what each developer is doing

  # The charts and filters are shown at the top of the existing developer dashboard,
  # above the developer rows described in developer-dashboard.feature.
  # All figures are calculated from the data already synced into Neo4j, so the
  # dashboard does not call GitHub.
  # PR statuses follow task-github-status-in-title.feature: Draft, Open, Merged, Closed.
  # Task statuses are the statuses stored on the task in Neo4j.
  # An item is inside the time window when it was created or updated within it.

  Background:
    Given the project manager is authenticated
    And the application is connected to Neo4j
    And Neo4j contains developers, pull requests and tasks

  # Placement

  Scenario: The charts are shown at the top of the developer dashboard
    When I open the developer dashboard
    Then the time window slider, the developer filter and the charts should be displayed above the developer rows
    And the developer rows should still be displayed below them

  # Time window slider

  Scenario: The slider defaults to the full 30 days
    When I open the developer dashboard
    Then a time window slider should be displayed
    And it should be set to 30 days

  Scenario: The slider range is 1 to 30 days
    When I open the developer dashboard
    Then the slider should not allow fewer than 1 day
    And the slider should not allow more than 30 days
    And the selected number of days should be displayed next to the slider

  Scenario: Narrow the time window
    Given a pull request was updated 3 days ago
    And another pull request was updated 20 days ago
    When I set the slider to 7 days
    Then the pull request chart should include the first pull request
    And it should not include the second pull request
    And the totals should be updated to match

  Scenario: The window applies to all charts
    When I change the slider
    Then the pull request chart, the task chart, the review chart and the activity chart should all use the new window
    And the window should be a rolling period ending now

  # Status charts

  Scenario: Show the pull request status chart
    When I open the developer dashboard
    Then a chart should show the number of pull requests per status inside the time window
    And the statuses Draft, Open, Merged and Closed should each have their own bar
    And each bar should use the same colour as the status badge on the task overview

  Scenario: Show the task status chart
    When I open the developer dashboard
    Then a chart should show the number of tasks per status inside the time window
    And each status stored on a task in Neo4j should have its own bar

  Scenario: Statuses without any items are shown as zero
    Given no pull request is closed without merging inside the time window
    When I open the developer dashboard
    Then the Closed bar should still be displayed with the value zero

  Scenario: Show summary totals
    When I open the developer dashboard
    Then the total number of pull requests should be displayed
    And the total number of tasks should be displayed
    And the totals should equal the sum of the bars in the charts

  # Developer filter

  Scenario: All developers are included by default
    When I open the developer dashboard
    Then the developer filter should show "All developers"
    And the charts should include the work of every developer

  Scenario: Select a developer to filter the charts
    Given I am on the developer dashboard
    When I select the developer "Hans"
    Then the pull request chart should only count pull requests authored by "Hans"
    And the task chart should only count tasks assigned to "Hans"
    And the totals should be updated to match

  Scenario: Show the selected developer's review activity
    Given I am on the developer dashboard
    When I select the developer "Hans"
    Then a chart should show the pull requests assigned to "Hans" for review per status
    And pull requests authored by "Hans" should not be counted as review assignments

  Scenario: Show a developer's activity over time
    Given the developer "Hans" has merged pull requests
    When I select the developer "Hans"
    Then a chart should show the number of pull requests merged by "Hans" per day
    And the chart should cover the selected time window
    And days without merged pull requests should be displayed as zero

  Scenario: The activity chart follows the slider
    Given I have selected the developer "Hans"
    When I set the slider to 14 days
    Then the activity chart should show exactly 14 days

  Scenario: Switch between developers
    Given I have selected the developer "Hans"
    When I select the developer "Karen"
    Then the charts should be updated to show only the work of "Karen"
    And nothing from "Hans" should remain in the charts

  Scenario: Clear the developer filter
    Given I have selected the developer "Hans"
    When I select "All developers"
    Then the charts should include the work of every developer again

  Scenario: Developer without any activity in the window
    Given a developer has no pull requests, review assignments or tasks inside the time window
    When I select that developer
    Then all charts should display zero values
    And a message should state that the developer has no activity in the selected period

  # Data and robustness

  Scenario: The data comes from Neo4j
    When I open the developer dashboard
    Then the developers offered in the filter should be retrieved from Neo4j
    And the chart figures should be calculated from the stored pull request and task data
    And the dashboard should not use hardcoded data

  Scenario: The charts have clear labels
    When I open the developer dashboard
    Then each chart should have a title and labelled axes
    And the chart colours should follow the application colour scheme

  Scenario: Handle a Neo4j failure
    Given Neo4j is unavailable
    When I open the developer dashboard
    Then an error message should be displayed instead of the charts
    And no credentials or internal error details should be exposed
