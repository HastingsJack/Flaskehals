Feature: Developer experience profiles

  As a project manager
  I want every developer to have a role and an experience level
  So that reviewer and task recommendations can take the team's skills into account

  # The team has five developers. Roles and levels are fixed for the mock team:
  #
  #   | Developer | Role            | Experience level |
  #   | Hans      | Full-stack      | senior           |
  #   | Niels     | Full-stack      | senior           |
  #   | Peter     | DevOps          | mid              |
  #   | Karen     | Frontend        | junior           |
  #   | Ole       | Backend         | junior           |
  #
  # The experience level uses the values the scoring already understands
  # (junior, mid, senior; see developer-scoring and area-based-suggestions.feature).
  # The role is new, free text and informational. Neither is derived from GitHub, so both
  # are stored on the Developer node by the mock data seed, and the GitHub sync must not
  # overwrite them.

  Background:
    Given the application is connected to Neo4j
    And the mock data seed has been run

  # Profiles

  Scenario: The team has the intended composition
    When I read the developers from Neo4j
    Then there should be 5 developers
    And exactly 1 developer should have the role "DevOps"
    And exactly 2 developers should have the role "Full-stack" and the level "senior"
    And exactly 1 developer should have the role "Frontend" and the level "junior"
    And exactly 1 developer should have the role "Backend" and the level "junior"

  Scenario: Every developer has a role and a level
    When I read the developers from Neo4j
    Then each developer should have a role
    And each developer should have an experience level of junior, mid or senior

  # Seed data matches the profile

  Scenario Outline: Seeded pull requests fit the developer's role
    When I read the pull requests authored by "<developer>"
    Then most of them should touch the "<area>" area
    And the seeded titles should describe work of that kind

    Examples:
      | developer | area                |
      | Peter     | DevOps              |
      | Karen     | Frontend            |
      | Ole       | Backend             |
      | Hans      | Frontend and Backend |
      | Niels     | Frontend and Backend |

  Scenario: Seniors carry more complex work than juniors
    When I compare the seeded merged pull requests of the seniors and the juniors
    Then the seniors' pull requests should on average change more files and lines
    And the seniors should have authored more merged pull requests than either junior

  Scenario: Juniors are reviewed by seniors
    When I read the review comments on the juniors' merged pull requests
    Then most comments should be written by Hans or Niels
    And the juniors should also have commented on some of the seniors' pull requests

  Scenario: The DevOps developer reviews infrastructure work of others
    When I read who is assigned to review pull requests by other developers that touch "DevOps"
    Then Peter should be the reviewer for all of them

  # Using the profile

  Scenario: The experience level feeds the reviewer ranking
    Given two developers have equal workload and equal relevant experience
    When reviewers are ranked for a pull request
    Then the senior should be ranked above the junior
    And the score explanation should state the experience level of each developer

  Scenario: The role is shown on the developer dashboard
    When I open the developer dashboard
    Then each developer row should display the developer's role and experience level next to their name

  Scenario: The role is given to the LLM as context only
    When the LLM is asked to explain a reviewer or developer recommendation
    Then the prompt should include each developer's role and experience level
    And the ranking should still be decided by the deterministic score

  Scenario: The sync keeps the profile
    Given the developers have a role and an experience level
    When the GitHub sync runs
    Then the role and experience level of every developer should be unchanged

  Scenario: Missing profile data is handled
    Given a developer has no role or no experience level
    When I open the developer dashboard
    Then the developer should still be displayed
    And the missing value should be shown as "not recorded"
    And the reviewer ranking should give that developer no experience points

  Scenario: An invalid experience level is rejected by the seed
    Given the seed contains an experience level other than junior, mid or senior
    When I run the mock data seed
    Then it should stop with a clear error
    And no data should be written

  # Reseeding

  Scenario: Reseeding applies the profiles without duplicates
    Given the mock data seed has already been run without roles and levels
    When I run it again
    Then every developer should have the role and level from the table above
    And no duplicate nodes or relationships should be created
