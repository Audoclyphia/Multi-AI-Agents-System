<!-- repo=repo://AbanobEssam19/Test_genetic_algorithm  variation=sequence_flows -->

```mermaid
sequenceDiagram
    autonumber
    participant Main as "main(String[] args)"
    participant UI as "ArtisticApproximationUI"
    participant Init as "initUI()"
    participant Control as "createControlPanel()"
    participant Image as "createImagePanel()"
    participant Status as "createStatusPanel()"

    %% Main execution entry point
    Main->>+UI: ArtisticApproximationUI()
    UI->>+Init: initUI()
    Init->>+Control: createControlPanel()
    Init->>+Image: createImagePanel()
    Init->>+Status: createStatusPanel()
    
    %% Return from panel creation
    Status-->>-Init: Panel created
    Image-->>-Init: Panel created
    Control-->>-Init: Panel created
    
    %% Return from initUI
    Init-->>-UI: UI initialized
    UI-->>-Main: Instance created
    
    note over Main,UI: Main execution initializes ArtisticApproximationUI#59; which sets up control, image, and status panels.
```
