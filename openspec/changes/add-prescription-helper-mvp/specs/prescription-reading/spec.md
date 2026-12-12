## ADDED Requirements

### Requirement: Read a prescription photo into structured records
The system SHALL turn an uploaded prescription image into a list of medicine records, each with the name as printed, strength, dosage form, dose, timing, duration and a confidence score per field.

#### Scenario: Printed prescription
- **WHEN** the user uploads a clear printed prescription listing "Augmentin 625 Duo, 1-0-1, 5 days"
- **THEN** the system returns a record with name "Augmentin 625 Duo", dose 1 tablet, timing morning and night, duration 5 days

#### Scenario: Not a prescription
- **WHEN** the uploaded image contains no prescription
- **THEN** the system says it could not find a prescription and asks for a clearer photo

### Requirement: Confirm the reading with the user
The system SHALL show every reading to the user to check against the paper before explaining anything, SHALL highlight fields whose confidence is below the threshold, and SHALL NOT guess a field it could not read.

#### Scenario: Illegible medicine name
- **WHEN** a handwritten medicine name is read with low confidence
- **THEN** the system shows the cropped reading and the top matching candidates, waits for the user to choose or type the name, then continues
