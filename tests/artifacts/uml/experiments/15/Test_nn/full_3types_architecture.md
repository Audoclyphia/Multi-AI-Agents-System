<!-- repo=repo://AbanobEssam19/Test_nn  variation=full_3types -->

```mermaid
architecture-beta
    group data_tier[Data Tier]
    service data_loader(disk)[Data Loader] in data_tier
    service raw_dataset(disk)[Raw Dataset] in data_tier
    service processed_data(disk)[Processed Dataset] in data_tier

    group core_tier[Core Tier]
    service neural_network(server)[Neural Network] in core_tier
    service layers(server)[Layers] in core_tier
    service activations(server)[Activations] in core_tier
    service loss(server)[Loss Functions] in core_tier
    service optimizer(server)[Optimizer] in core_tier
    service tensor(server)[Tensor Ops] in core_tier

    group config_tier[Config Tier]
    service network_config(server)[Network Config] in config_tier
    service training_config(server)[Training Config] in config_tier
    service weight_init(server)[Weight Initializers] in config_tier

    group usecase_tier[Use Case Tier]
    service main_app(internet)[Main Application] in usecase_tier
    service preprocessor(server)[Preprocessor] in usecase_tier

    data_loader:B --> T:raw_dataset
    raw_dataset:B --> T:preprocessor
    preprocessor:B --> T:processed_data
    processed_data:B --> T:neural_network
    network_config:B --> T:neural_network
    training_config:B --> T:neural_network
    weight_init:B --> T:layers
    neural_network:B --> T:layers
    layers:B --> T:activations
    neural_network:B --> T:loss
    neural_network:B --> T:optimizer
    neural_network:B --> T:tensor
    main_app:B --> T:neural_network
```
