<!-- repo=repo://AbanobEssam19/Test_nn  variation=full_3types -->

```mermaid
architecture-beta
    title Test_nn Architecture Diagram
    %% 3-tier architecture for a neural network library with housing price prediction use case.

    group user_tier[User Tier]
        service main_app(internet)[Main Application]
    end

    group app_tier[Application Tier]
        service nn_core(server)[Neural Network Core]
        service data_processing(server)[Data Processing]
    end

    group components_tier[Core Components]
        service layers(server)[Layers]
        service activations(server)[Activations]
        service loss(server)[Loss Functions]
        service optimizers(server)[Optimizers]
        service initialization(server)[Initialization]
        service tensor_ops(server)[Tensor Operations]
        service config_exc(server)[Config & Exceptions]
    end

    %% Inter-tier connections
    main_app:B --> T:nn_core
    nn_core:B --> T:data_processing
    nn_core:B --> T:layers
    nn_core:B --> T:activations
    nn_core:B --> T:loss
    nn_core:B --> T:optimizers
    nn_core:B --> T:initialization
    nn_core:B --> T:tensor_ops
    nn_core:B --> T:config_exc

    %% Intra-tier connections within Core Components
    layers:R --> L:activations
    loss:R --> L:optimizers
    initialization:R --> L:tensor_ops
```
