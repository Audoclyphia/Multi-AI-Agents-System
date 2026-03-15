<!-- repo=repo://AbanobEssam19/Test_nn  variation=full_3types -->

```mermaid
architecture-beta
    %% Neural Network Library & Egypt Housing Prediction Use Case Architecture

    group client_tier[User Tier]
    service user_client(internet)[User Application] in client_tier

    group usecase_tier[Use Case Tier]
    service main_app(server)[Prediction Main] in usecase_tier
    service data_loader(server)[Data Loader] in usecase_tier
    service preprocessor(server)[Data Preprocessor] in usecase_tier

    group nn_core_tier[Neural Network Core]
    service neural_network(server)[Neural Network] in nn_core_tier
    service dense_layer(server)[Dense Layer] in nn_core_tier
    service input_layer(server)[Input Layer] in nn_core_tier

    group nn_components_tier[NN Components]
    service activation_funcs(server)[Activations] in nn_components_tier
    service loss_funcs(server)[Loss Functions] in nn_components_tier
    service optimizer(server)[Optimizer] in nn_components_tier
    service weight_init(server)[Weight Initializer] in nn_components_tier

    group data_tier[Data & Config Tier]
    service tensor_ops(cloud)[Tensor Operations] in data_tier
    service config(cloud)[Network Config] in data_tier
    service exceptions(cloud)[Exceptions] in data_tier

    %% Data Flow: Client -> Use Case -> NN Core
    user_client:B --> T:main_app
    main_app:B --> T:data_loader
    data_loader:B --> T:preprocessor
    preprocessor:B --> T:neural_network

    %% NN Core Structure
    neural_network:R --> L:input_layer
    input_layer:R --> L:dense_layer

    %% NN Core to Supporting Components
    dense_layer:B --> T:activation_funcs
    dense_layer:B --> T:loss_funcs
    dense_layer:B --> T:optimizer
    dense_layer:B --> T:weight_init

    %% Component Dependencies within NN Components Tier
    activation_funcs:R --> L:loss_funcs
    loss_funcs:R --> L:optimizer
    optimizer:R --> L:weight_init

    %% Foundation Layer (Data/Config)
    neural_network:B --> T:tensor_ops
    neural_network:B --> T:config
    config:R --> L:exceptions
    tensor_ops:R --> L:exceptions
```
