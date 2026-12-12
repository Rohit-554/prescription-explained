## ADDED Requirements

### Requirement: Match brand names to salts
The system SHALL match each medicine name to a brand in the medicine database and return its salt composition and strength, using fuzzy brand matching, trigram name search and salt-name search, scored on name, strength, form and differing suffixes.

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

### Requirement: Ask when the match is uncertain
The system SHALL NOT accept a match automatically when a close rival has different ingredients or strength, or when the best score is low; it SHALL ask the user to choose from the candidates or type the salt from the strip.

#### Scenario: Form not written
- **WHEN** the prescription says "Combiflam" without "Tab" or "Syp", and the tablet and suspension differ in strength
- **THEN** the system asks which one it is

#### Scenario: Brand not in the database
- **WHEN** the brand is not in the dataset
- **THEN** the match confidence is below the threshold, and the user can type the salt and strength printed on the strip
