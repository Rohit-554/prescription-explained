## ADDED Requirements

### Requirement: Show cheaper equivalents
The system SHALL list medicines with the same salt, strength and dosage form at a lower price, including Jan Aushadhi generics, with the price per unit and the approximate saving for the prescribed course.

#### Scenario: Jan Aushadhi option exists
- **WHEN** the prescribed brand costs more than the Jan Aushadhi product with the same salt and strength
- **THEN** the system shows the Jan Aushadhi product, its price and the saving for the course

#### Scenario: Combination medicines
- **WHEN** the prescribed medicine has more than one salt
- **THEN** only products with exactly the same salts and strengths are shown

### Requirement: Price data is dated
The system SHALL show the date of the price data and state that prices are approximate and that switching should be checked with the doctor or pharmacist.

#### Scenario: Price note
- **WHEN** alternatives are shown
- **THEN** a note gives the dataset date and the advice to confirm with the pharmacist
