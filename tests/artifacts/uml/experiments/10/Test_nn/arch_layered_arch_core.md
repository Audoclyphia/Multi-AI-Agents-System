<!-- repo=repo://AbanobEssam19/Test_nn  variation=arch_layered -->

```mermaid
architecture-beta
    title Core Module Architecture

    %% User/Client Tier - The application entry point
    group client_tier[Application Client]
        service main_app(internet)[Main Application]
    end

    %% Business Logic Tier - Core Neural Network Components
    group logic_tier[Neural Network Core]
        service neural_network(server)[Neural Network]
        service layers(server)[Network Layers]
        service activations(server)[Activation Functions]
        service optimizers(server)[Optimization]
    end

    %% Data & Computation Tier - Data handling and mathematical operations
    group data_tier[Data & Computation]
        service loss_functions(server)[Loss Functions]
        service tensor_ops(server)[Tensor Operations]
        service config(server)[Configuration]
        service init(server)[Weight Initialization]
    end

    %% Application flow: Client -> Neural Network -> Layers -> Activations
    main_app:B --> T:neural_network
    neural_network:B --> T:layers
    layers:B --> T:activations

    %% Lateral connections within logic tier
    neural_network:R --> L:optimizers

    %% Downward flow to data tier
    neural_network:B --> T:loss_functions
    neural_network:B --> T:tensor_ops
    neural_network:B --> T:config
    layers:B --> T:init

    %% Data tier lateral connections
    loss_functions:R --> L:tensor_ops
    tensor_ops:R --> L:config
    config:R --> L:init
```
