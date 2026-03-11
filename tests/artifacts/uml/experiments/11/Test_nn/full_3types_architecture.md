<!-- repo=repo://AbanobEssam19/Test_nn  variation=full_3types -->

```mermaid
architecture-beta
    %% Architecture Diagram for Test_nn
    %% 3-tier layout: Data Ingestion -> Neural Network Core -> Use Case Application

    group data_tier[Data Ingestion Tier]
        service data_loader(disk)[Data Loader]
        service preprocessor(server)[Preprocessor]
    end

    group core_tier[Neural Network Core Tier]
        service neural_network(server)[Neural Network]
        service layers(server)[Layers]
        service activations(server)[Activations]
        service optimizers(server)[Optimizers]
        service loss(server)[Loss Functions]
    end

    group application_tier[Application Tier]
        service use_case_main(server)[Prediction Use Case]
    end

    %% Data flow: Data Ingestion -> Neural Network Core
    data_loader:B --> T:preprocessor
    preprocessor:B --> T:neural_network

    %% Internal core peer connections
    neural_network:R --> L:layers
    layers:R --> L:activations
    activations:R --> L:optimizers
    optimizers:R --> L:loss

    %% Core processing -> Application
    neural_network:B --> T:use_case_main
```
