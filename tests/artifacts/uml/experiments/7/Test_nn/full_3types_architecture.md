<!-- repo=repo://AbanobEssam19/Test_nn  variation=full_3types -->

```mermaid
C4Container
    title Architecture Diagram
    Person(user, "Data Scientist", "Uses the library to train models")

    System_Boundary(nn_library, "Neural Network Library") {
        Container(neural_network, "Neural Network", "Java", "Core engine for forward/backward propagation and training")
        Container(config, "Configuration", "Java", "Manages network and training parameters")
        Container(layers, "Layers", "Java", "Manages layer composition (Dense, Input, etc.)")
        Container(activations, "Activation Functions", "Java", "Implements ReLU, Sigmoid, Tanh, Linear")
        Container(loss, "Loss Functions", "Java", "Computes MSE, Cross-Entropy for training")
        Container(optimizers, "Optimizers", "Java", "Implements Gradient Descent for weight updates")
        Container(initialization, "Weight Initialization", "Java", "Xavier, RandomUniform strategies")
        Container(tensor, "Tensor Core", "Java", "Manages multi-dimensional arrays and operations")
        Container(exceptions, "Error Handling", "Java", "Custom exceptions for training and dimensions")
    }

    System_Boundary(usecases, "Use Case: Egypt Housing Prices") {
        Container(data_loader, "Data Loader", "Java", "Parses CSV files into structured data")
        Container(preprocessing, "Preprocessing", "Java", "Normalizes, splits, and prepares features")
        Container(main_app, "Main Application", "Java", "Orchestrates training and prediction flow")
    }

    Rel_R(user, main_app, "Uses", "Java API")
    Rel_D(main_app, config, "Specifies", "NetworkConfig, TrainingConfig")
    Rel_D(main_app, data_loader, "Loads dataset from", "CSV")
    Rel_D(data_loader, preprocessing, "Outputs raw data for", "Preprocessing")
    Rel_D(preprocessing, neural_network, "Feeds processed data to", "Tensor input")
    Rel_D(main_app, neural_network, "Trains and Predicts", "forward/backward pass")
    Rel_D(neural_network, layers, "Composed of", "Layer instances")
    Rel_R(layers, activations, "Uses activation", "ReLU, Sigmoid, etc.")
    Rel_D(neural_network, loss, "Calculates loss", "MSE for regression")
    Rel_D(neural_network, optimizers, "Updates weights via", "Gradient Descent")
    Rel_R(optimizers, initialization, "Initializes weights using", "Xavier, RandomUniform")
    Rel_D(neural_network, tensor, "Operates on", "Tensors")
    Rel_U(neural_network, exceptions, "Throws on errors", "TrainingException, DimensionMismatch")
```
