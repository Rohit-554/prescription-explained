## ADDED Requirements

### Requirement: Show cheaper equivalents
The system SHALL list medicines with the same salt, strength and dosage form at a lower price, with the price per unit and the approximate saving for the prescribed course, and SHALL say when a Jan Aushadhi generic exists.

#### Scenario: Jan Aushadhi option exists
- **WHEN** the Jan Aushadhi list has a product with the same salts and strengths
- **THEN** the system says it is available at Jan Aushadhi Kendras, with its generic name and drug code, and does not show a price for it

#### Scenario: Cheaper brand exists
- **WHEN** another brand with the same salts, strengths and form costs less per unit
- **THEN** the system shows it with its price per unit and the approximate saving for the course

#### Scenario: Combination medicines
- **WHEN** the prescribed medicine has more than one salt
- **THEN** only products with exactly the same salts and strengths are shown

### Requirement: Price data is dated
The system SHALL show the date of the price data and state that prices are approximate and that switching should be checked with the doctor or pharmacist.

#### Scenario: Price note
- **WHEN** alternatives are shown
- **THEN** a note gives the dataset date and the advice to confirm with the pharmacist
