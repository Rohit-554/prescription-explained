## ADDED Requirements

### Requirement: Explain each medicine from cited sources
The system SHALL explain what each medicine is commonly used for and how to take it as written, in plain language, with every statement citing the label document it came from.

#### Scenario: Explanation with source
- **WHEN** the user views Paracetamol 650 mg
- **THEN** the explanation says it is used for fever and pain, and shows the openFDA label it came from

### Requirement: Hindi or English
The system SHALL give explanations and answers in the language the user selects, Hindi or English, keeping medicine names as printed.

#### Scenario: Hindi selected
- **WHEN** the user selects Hindi
- **THEN** explanations are in simple Hindi, and medicine names appear as on the strip

### Requirement: Answer follow-up questions from the prescription's sources
The system SHALL answer questions about the medicines on this prescription only from the retrieved label data, with citations.

#### Scenario: Supported question
- **WHEN** the user asks "Can I take this with food?" about a medicine whose label covers it
- **THEN** the system answers with the label's guidance and its source
