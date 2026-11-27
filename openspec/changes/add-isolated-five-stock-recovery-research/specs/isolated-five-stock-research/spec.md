## ADDED Requirements

### Requirement: Historical decision isolation
The research runner SHALL separate training label times from each future evaluation period and use only close-available features at each scoring date.

#### Scenario: Year boundary
- **WHEN** a training label requires an opening quote on or after the evaluation start
- **THEN** that row SHALL be excluded from training for this fold

### Requirement: Quote-only comparison
The research runner SHALL label costed open-quote replay as non-canonical research and SHALL NOT change production configuration or submit orders.

#### Scenario: Unavailable opening quote
- **WHEN** a held name has no quote on the intended exit session
- **THEN** the replay SHALL retain the position and count the blocked exit
