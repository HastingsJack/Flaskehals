Feature: No developer re-assignment for finished tasks

  As a project manager
  I want the developer re-assign option hidden once a task's pull requests are finished
  So that work that is already merged or closed is not handed to someone else by mistake

  # Changes task-reassignment.feature and task-reassign-buttons.feature: the
  # "Re-assign developer" button is no longer offered for every assigned task.
  # The task status is the GitHub status shown in the task title (see
  # task-github-status-in-title.feature), so it is derived from the synced pull
  # requests in Neo4j and no call to GitHub is made.
  # With several pull requests the title shows the winning status (Open, then
  # Draft, then Merged, then Closed). So "Merged (2)" or "Closed (2)" means no
  # pull request of the task is still open or a draft.
  # A task without a pull request shows its own status ("Approved") and keeps the button.
  # "Re-assign reviewer" is not changed by this feature.

  Background:
    Given the project manager is authenticated
    And the application is connected to Neo4j
    And the task "Task-1" is assigned to the developer "Hans"
    And the project manager is viewing the task overview

  # Hiding the button

  Scenario: No re-assign button for a merged task
    Given the title of "Task-1" shows the status "Merged"
    When the project manager views the task "Task-1"
    Then no "Re-assign developer" button should be displayed for the task

  Scenario: No re-assign button for a closed task
    Given the title of "Task-1" shows the status "Closed"
    When the project manager views the task "Task-1"
    Then no "Re-assign developer" button should be displayed for the task

  Scenario: No re-assign button when every pull request is finished
    Given the task "Task-1" has one merged and one closed pull request
    And the title of "Task-1" shows the status "Merged" with the pull request count 2
    When the project manager views the task "Task-1"
    Then no "Re-assign developer" button should be displayed for the task

  # Keeping the button

  Scenario Outline: Re-assign button stays for unfinished tasks
    Given the title of "Task-1" shows the status "<status>"
    When the project manager views the task "Task-1"
    Then a "Re-assign developer" button should be displayed for the task

    Examples:
      | status   |
      | Open     |
      | Draft    |
      | Approved |

  Scenario: Re-assign button stays while one pull request is still open
    Given the task "Task-1" has one merged pull request and one open pull request
    When the project manager views the task "Task-1"
    Then the title of "Task-1" should show the status "Open"
    And a "Re-assign developer" button should be displayed for the task

  # What stays visible

  Scenario: The assignment is still shown for a finished task
    Given the title of "Task-1" shows the status "Merged"
    When the project manager views the task "Task-1"
    Then the assigned developer "Hans" should still be displayed
    And the previous assignments should still be listed

  Scenario: The reviewer button is not affected
    Given the title of "Task-1" shows the status "Merged"
    When the project manager views the task "Task-1"
    Then the "Re-assign reviewer" button should behave as described in task-reviewer-reassignment.feature

  # Status changes

  Scenario: The button disappears after the sync merges the pull request
    Given the title of "Task-1" shows the status "Open"
    And the GitHub sync then marks the pull request as merged
    When the project manager opens the task overview again
    Then no "Re-assign developer" button should be displayed for "Task-1"

  Scenario: A re-assignment that was already open is refused when the task has finished
    Given the project manager has chosen to re-assign "Task-1"
    And the GitHub sync then marks the pull request as merged
    When the project manager confirms the re-assignment
    Then the task should remain assigned to "Hans"
    And the project manager should be told that finished tasks cannot be re-assigned
