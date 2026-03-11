<!-- repo=repo://AbanobEssam19/Test_nn  variation=full_3types -->

```mermaid
architecture-beta
    group user_tier[User Tier]
    service user_app(server)[Application Main] in user_tier

    group core_tier[Core Library Tier]
    service network_core(server)[Neural Network Core] in core_tier
    service layers(server)[Layer Management] in core_tier
    service activations(server)[Activation Functions] in core_tier
    service loss(server)[Loss Functions] in core_tier
    service optimizers(server)[Optimizers] in core_tier
    service tensor_ops(server)[Tensor Operations] in core_tier
    service config(server)[Configuration] in core_tier

    group data_tier[Data Tier]
    service data_loader(server)[Data Loader] in data_tier
    service preprocessor(server)[Data Preprocessor] in data_tier
    service dataset(database)[Dataset Models] in data_tier

    user_app:B --> T:network_core
    user_app:B --> T:data_loader
    data_loader:B --> T:preprocessor
    preprocessor:B --> T:network_core

    network_core:R --> L:layers
    layers:R --> L:activations
    activations:R --> L:loss
    loss:R --> L:optimizers
    network_core:R --> L:tensor_ops
    tensor_ops:R --> L:config
```
