<!-- repo=repo://AbanobEssam19/Test_nn  variation=arch_layered -->

```mermaid
architecture-beta
    title Core Module Architecture
    %% 3-tier layout: Data Input -> Neural Network Core -> Configuration
    %% All elements grounded in retrieved context from Test_nn repository.

    group data_input_tier[Data Input Tier]
        service data_loader(server)[Data Loader]
        service preprocessor(server)[Preprocessor]
        service processed_dataset(disk)[Processed Dataset]
    end

    group neural_network_core_tier[Neural Network Core Tier]
        service neural_network(server)[Neural Network]
        service layers(server)[Layers]
        service activations(server)[Activations]
        service loss(server)[Loss Functions]
        service optimizer(server)[Optimizer]
    end

    group config_tier[Configuration Tier]
        service network_config(disk)[Network Config]
        service training_config(disk)[Training Config]
        service weight_initializer(server)[Weight Initializer]
    end

    %% Data flow: Input -> Core Processing
    data_loader:B --> T:preprocessor
    preprocessor:B --> T:processed_dataset
    processed_dataset:B --> T:neural_network

    %% Core neural network internal dependencies (lateral within tier)
    neural_network:R --> L:layers
    layers:R --> L:activations
    activations:R --> L:loss
    loss:R --> L:optimizer

    %% Configuration flows into the core
    network_config:B --> T:neural_network
    training_config:B --> T:neural_network
    weight_initializer:B --> T:layers
```
