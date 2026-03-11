<!-- repo=repo://AbanobEssam19/Test_genetic_algorithm  variation=sequence_flows -->

```mermaid
sequenceDiagram
    autonumber
    title Main Execution Flow

    actor User as "User"
    participant Main as "main()"
    participant UI as "ArtisticApproximationUI"
    participant Init as "initUI()"
    participant Control as "createControlPanel()"
    participant Image as "createImagePanel()"
    participant Status as "createStatusPanel()"

    User->>Main: Start Application
    Main->>UI: Instantiate ArtisticApproximationUI
    UI->>Init: Initialize UI components
    Init->>Control: Build control panel with GA parameters
    Init->>Image: Create image display panel (target#59; generated)
    Init->>Status: Create status panel for progress metrics
```
