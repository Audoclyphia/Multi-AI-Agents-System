<!-- repo=repo://AbanobEssam19/Test_nn  variation=arch_layered -->

```mermaid
C4Container
    title Core Module Architecture
    Person(user, "User", "End user or client application using the neural network library")

    System_Boundary(nn_system, "Neural Network Core") {
        Container(neural_network, "NeuralNetwork", "Java", "Manages network lifecycle: compilation, training, prediction")
        Container(config, "Configuration", "Java", "Holds network and training settings (NetworkConfig, TrainingConfig)")
        Container(layers, "Layers", "Java", "Manages layer stack (DenseLayer, InputLayer)")
        Container(activations, "Activation Functions", "Java", "Non-linear transformations (ReLU, Sigmoid, Tanh, Linear)")
        Container(loss, "Loss Functions", "Java", "Error metrics (MSE, CrossEntropy)")
        Container(optimizers, "Optimizers", "Java", "Parameter updates (GradientDescent)")
        Container(initialization, "Weight Initialization", "Java", "Weight setup (Xavier, RandomUniform)")
        Container(tensor, "Tensor", "Java", "Core data structure with linear algebra operations")
    }

    System_Boundary(usecases, "Use Case: Egypt Housing Prices") {
        Container(data_loader, "DataLoader", "Java", "Loads and parses CSV datasets")
        Container(preprocessing, "Preprocessing", "Java", "Normalizes and splits data (Preprocessor, Split)")
        Container(processed_data, "ProcessedDataset", "Java", "Holds transformed data for training")
    }

    Rel_D(user, neural_network, "Trains and runs models", "Java API")
    Rel_D(neural_network, config, "Uses", "Reference")
    Rel_D(neural_network, layers, "Composes", "Layer stack")
    Rel_D(layers, activations, "Applies", "Forward/Backward pass")
    Rel_D(neural_network, loss, "Computes error", "Loss calculation")
    Rel_D(neural_network, optimizers, "Updates weights", "Optimization")
    Rel_D(optimizers, initialization, "Initializes", "Weights")
    Rel_D(neural_network, tensor, "Processes data", "Tensor operations")
    Rel_D(data_loader, preprocessing, "Feeds raw data", "DataRow objects")
    Rel_D(preprocessing, processed_data, "Outputs", "Normalized features/labels")
    Rel_D(processed_data, neural_network, "Provides training data", "Tensor batches")
```
