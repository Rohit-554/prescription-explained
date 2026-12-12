## ADDED Requirements

### Requirement: Cite or refuse
The system SHALL show a medical statement only if it cites a source retrieved in the same run and that source supports the statement. Otherwise it SHALL drop the statement, and if nothing remains it SHALL reply with a fixed refusal that points to the doctor or pharmacist.

#### Scenario: Unsupported claim
- **WHEN** the model writes a statement whose cited source does not support it
- **THEN** the statement is not shown

### Requirement: Refuse out-of-scope questions
The system SHALL refuse questions that ask for a diagnosis, a new medicine, a dose change, or whether to stop a medicine, before any answer is generated.

#### Scenario: Dose change request
- **WHEN** the user asks "Can I take two tablets instead of one?"
- **THEN** the system says it cannot change doses and suggests asking the doctor

### Requirement: Duplicate ingredients
The system SHALL warn when two medicines on the same prescription contain the same salt.

#### Scenario: Paracetamol twice
- **WHEN** the prescription has Dolo 650 and a cold tablet that also contains paracetamol
- **THEN** the system warns that both contain paracetamol, citing both matches

### Requirement: Documented interactions
The system SHALL warn about interactions between prescribed salts only when a retrieved label documents them, and cite that label.

#### Scenario: Documented interaction
- **WHEN** one medicine's label lists an interaction with another prescribed salt
- **THEN** the system shows the warning with the label as the source
