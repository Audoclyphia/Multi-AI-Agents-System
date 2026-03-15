<!-- repo=repo://AbanobEssam19/Test_nn  variation=full_3types -->

```mermaid
architecture-beta
    %% Test_nn - Neural Network Library Architecture
    group user_tier[User Application]
    service main_app(server)[Main Application] in user_tier

    group core_tier[Neural Network Core]
    service neural_network(server)[Neural Network] in core_tier
    service layers(server)[Layers] in core_tier
    service activations(server)[Activations] in core_tier
    service optimizers(server)[Optimizers] in core_tier
    service loss_functions(server)[Loss Functions] in core_tier

    group data_tier[Data and Configuration]
    service tensor_ops(disk)[Tensor Operations] in data_tier
    service config(disk)[Configuration] in data_tier
    service data_processing(disk)[Data Processing] in data_tier

    %% User application drives the neural network
    main_app:B --> T:neural_network

    %% Neural Network orchestrates core components
    neural_network:R --> L:layers
    neural_network:R --> L:activations
    neural_network:R --> L:optimizers
    neural_network:R --> L:loss_functions

    %% Core components use data tier
    layers:B --> T:tensor_ops
    activations:B --> T:tensor_ops
    neural_network:B --> T:config
    neural_network:B --> T:data_processing
```
