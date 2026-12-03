Feature: Developer merged pull request statistics

  As a user
  I want to see how many pull requests each developer has had merged in the selected time window
  So that I can understand their recent contribution and review activity

  # Each developer card shows five numbers:
  #   open pull requests, assigned for review, assigned tasks (current state),
  #   authored and merged, commented and merged (inside the time window).
  # The time window is the slider from pr-task-status-dashboard.feature (1 to 30 days,
  # default 30). It replaces the fixed 7 and 30 day figures, so every card shows
  # one pair of merged numbers instead of four.

  Background:
    Given the application is connected to Neo4j

  Scenario: Display merged pull requests authored by a developer
    Given a developer authored pull requests that were merged
    When I open the developer dashboard
    Then the developer should show how many of their authored pull requests were merged inside the time window

  Scenario: Display merged pull requests a developer commented on
    Given a developer wrote comments on pull requests authored by others
    And those pull requests were merged
    When I open the developer dashboard
    Then the developer should show how many such pull requests were merged inside the time window

  Scenario: The cards follow the time window slider
    Given a developer merged a pull request 3 days ago
    And the same developer merged another pull request 20 days ago
    When I set the slider to 7 days
    Then the developer's authored and merged number should be 1
    When I set the slider to 30 days
    Then the developer's authored and merged number should be 2

  Scenario: The card tells which window it uses
    When I open the developer dashboard
    Then the help text of the merged numbers should state the number of days selected on the slider

  Scenario: Workload numbers do not depend on the window
    When I change the slider
    Then the open pull requests, assigned for review and assigned tasks numbers should not change

  Scenario: Count each pull request once
    Given a developer wrote several comments on the same merged pull request
    When I open the developer dashboard
    Then that pull request should be counted once

  Scenario: Own pull requests do not count as commented on
    Given a developer commented on a merged pull request they authored
    When I open the developer dashboard
    Then it should count as authored and merged
    But it should not count as merged and commented on

  Scenario: Only merged pull requests are counted
    Given a developer has open pull requests and pull requests closed without merging
    When I open the developer dashboard
    Then those pull requests should not be included in any merged count

  Scenario: Developers without merged activity
    Given a developer has no merged pull requests
    When I open the developer dashboard
    Then the developer should still be displayed
    And both merged numbers should display as zero

  Scenario: Retrieve statistics from Neo4j
    When I open the developer dashboard
    Then merge statistics should be calculated from the stored pull request data
    And the window should be a rolling period ending now
