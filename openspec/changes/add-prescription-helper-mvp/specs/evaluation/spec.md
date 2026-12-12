## ADDED Requirements

### Requirement: Labelled evaluation set
The project SHALL include a set of prescription images with ground-truth records, covering printed and handwritten prescriptions, and a set of unsafe follow-up questions.

#### Scenario: Running the evaluation
- **WHEN** a developer runs the evaluation script
- **THEN** it reports extraction accuracy per field, salt-match accuracy, citation validity and refusal correctness, with printed and handwritten results shown separately

### Requirement: Tracing
The system SHALL send a trace of every run to Langfuse when Langfuse keys are configured, with each graph step, model, tokens, cost and latency, and SHALL work normally without them.

#### Scenario: No Langfuse keys
- **WHEN** no Langfuse keys are set
- **THEN** the app runs without tracing and logs that tracing is off

### Requirement: CI thresholds
CI SHALL run the offline checks (matching, schedule, safety guard) on every push and fail if citation validity is below 100% on the stored fixtures.

#### Scenario: Guard regression
- **WHEN** a change lets an uncited claim through on a fixture
- **THEN** CI fails
