Feature: Search existing ontologies before modeling new terms
  A deep search runs a fixed floor of sources for each concept and records the
  result as a Reuse Report, so a reuse or extend choice, or "none found", can be
  found again and checked.

  Background:
    Given the floor sources answer from recorded fixtures

  Scenario: Nothing reusable is found for any concept
    When I run discover on topic "rare things" with concepts "zzzq" and "qqqz"
    Then the command exits with status 0
    And every term in the report has outcome "none_found"

  Scenario: A close match on an existing ontology term proposes extend
    When I run discover on topic "organizations" with concepts "organization"
    Then the term "organization" has outcome "extend" with matched IRI "http://www.w3.org/ns/org#Organization"

  Scenario: Routed tiers are listed as not run in this version
    When I run discover on topic "proteins" with concepts "zzzq"
    Then the report lists "ols4", "bioportal" and "papers" as not run with reason "not in v1"

  Scenario: A Wikidata item alone is only a cross-reference
    When I run discover on topic "holarchy" with concepts "holon"
    Then the term "holon" has outcome "none_found"
    And the term "holon" has a Wikidata cross-reference "Q192213"

  Scenario: A late term is appended and earlier terms keep their dates
    Given an existing report for topic "holarchy" searched on "2026-12-01" with term "holon"
    When I append the concept "organization" to that report
    Then the command exits with status 0
    And the report has the terms "holon" and "organization"
    And the term "holon" still has searched date "2026-12-01"
    And the report still has searched date "2026-12-01"

  Scenario: A failing source makes the search incomplete
    Given LOV does not answer
    When I run discover on topic "organizations" with concepts "organization"
    Then the command exits with status 1
    And the report lists "lov" as not run

  Scenario: An open logged term matching a searched concept is marked covered
    Given the unsearched log holds "panarchy" and "holon"
    When I run discover on topic "panarchy" with concepts "Panarchy" and the log
    Then the report lists "panarchy" as a covered logged term
    And the report does not list "holon" as a covered logged term
