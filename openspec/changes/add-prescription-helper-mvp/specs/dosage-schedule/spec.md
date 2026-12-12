## ADDED Requirements

### Requirement: Build a daily schedule from the prescription
The system SHALL compute a day-by-day schedule from each medicine's dose, timing and duration, without using the LLM to choose times.

#### Scenario: Two medicines
- **WHEN** the prescription has a 1-0-1 medicine for 5 days and a 0-0-1 medicine for 3 days
- **THEN** the schedule lists morning and night doses for days 1 to 5, and a night dose of the second medicine for days 1 to 3

### Requirement: Calendar export
The system SHALL export the schedule as an iCalendar file with one reminder per dose time.

#### Scenario: Import into a phone calendar
- **WHEN** the user downloads the calendar file
- **THEN** it imports into Google Calendar with reminders at the configured morning, afternoon and night times
