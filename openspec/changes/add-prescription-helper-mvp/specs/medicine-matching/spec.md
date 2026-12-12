## ADDED Requirements

### Requirement: Match brand names to salts
The system SHALL match each medicine name to a brand in the medicine database and return its salt composition and strength, using fuzzy, keyword and vector retrieval combined by rank fusion.

#### Scenario: Misspelled brand
- **WHEN** the prescription says "Dolo 650" written as "Dolo 65O"
- **THEN** the system matches Dolo 650 with salt Paracetamol 650 mg

#### Scenario: Abbreviation
- **WHEN** the prescription says "Pcm 500"
- **THEN** the system offers Paracetamol 500 mg as a candidate for the user to confirm

### Requirement: Show the match next to the printed name
The system SHALL always display the printed name, the matched brand and the salt with strength together, so the user can check them against the medicine strip.

#### Scenario: Displayed match
- **WHEN** a medicine is matched
- **THEN** the result shows "Written: Dolo 65O → Dolo 650 (Paracetamol 650 mg)"
