<!-- repo=repo://AbanobEssam19/Test_nn  variation=full_3types -->

```mermaid
C4Container
    title Architecture Diagram
    Person(user, "User", "End user or developer using the library")

    System_Boundary(lib, "Neural Network Library") {
        Container(core, "Neural Network Core", "Java", "Manages network lifecycle: forward/backward propagation, training")
        Container(config, "Configuration", "Java", "Holds network and training settings (layers, learning rate, etc.)")
        Container(layers, "Layers", "Java", "Implements layer types (Dense, Input) and activation integrations")
        Container(activations, "Activation Functions", "Java", "Provides ReLU, Sigmoid, Tanh, Linear")
        Container(loss, "Loss Functions", "Java", "Computes error (MSE, CrossEntropy) and gradients")
        Container(optimizers, "Optimizers", "Java", "Updates weights (e.g., Gradient Descent)")
        Container(initialization, "Weight Initialization", "Java", "Strategies: Xavier, Random Uniform")
        Container(tensor, "Tensor Operations", "Java", "Core math: matrix ops, dimension validation")
        Container(exceptions, "Exceptions", "Java", "Error types: DimensionMismatch, TrainingException, etc.")
    }

    System_Boundary(usecases, "Use Cases") {
        Container(egypt_housing, "Egypt Housing Prediction", "Java", "End-to-end regression use case")
        Container(data_pipeline, "Data Pipeline", "Java", "Loads, preprocesses, and splits dataset")
    }

    Rel_R(user, egypt_housing, "Uses", "Java API")
    Rel_D(egypt_housing, data_pipeline, "Loads and preprocesses", "CSV")
    Rel_D(egypt_housing, core, "Trains and predicts", "Java")
    Rel_D(core, layers, "Uses layers", "Java")
    Rel_D(core, tensor, "Performs computations", "Tensors")
    Rel_D(core, loss, "Computes loss", "Java")
    Rel_D(core, optimizers, "Updates weights", "Java")
    Rel_D(optimizers, initialization, "Initializes weights", "Java")
    Rel_D(layers, activations, "Applies activation", "Java")
    Rel_D(config, core, "Configures network", "NetworkConfig")
    Rel_D(exceptions, core, "Handles errors", "Runtime Exceptions")
    Rel_D(data_pipeline, tensor, "Converts data to tensors", "Java")
```
