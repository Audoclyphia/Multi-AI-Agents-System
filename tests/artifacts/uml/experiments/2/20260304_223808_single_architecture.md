<!-- Generated: 20260304_223808 -->

```mermaid
C4Context
    System_Boundary(nn_system, "Neural Network Library") {
        Container(core, "Core Engine", "Java", "Manages neural network training and inference lifecycle")
        Container(activations, "Activation Functions", "Java", "Implements Sigmoid, ReLU, Tanh, Linear")
        Container(loss, "Loss Functions", "Java", "Implements MSE, CrossEntropy")
        Container(optimizers, "Optimizers", "Java", "Implements Gradient Descent")
        Container(layers, "Layers", "Java", "Manages Dense and Input layers")
        Container(config, "Configuration", "Java", "Holds network and training configuration")
        Container(initialization, "Weight Initialization", "Java", "Implements Xavier, Random Uniform")
        Container(exceptions, "Exceptions", "Java", "Handles dimension, config, and training errors")
    }

    System_Boundary(usecase, "Egypt Housing Prices Prediction") {
        Container(preprocessing, "Data Preprocessing", "Java", "Normalizes, encodes, and splits housing data")
        Container(dataset, "Dataset Management", "Java", "Loads and stores housing price dataset")
    }

    Rel(core, activations, "Uses", "Java method call")
    Rel(core, loss, "Uses", "Java method call")
    Rel(core, optimizers, "Uses", "Java method call")
    Rel(core, layers, "Orchestrates", "Java")
    Rel(layers, activations, "Applies", "Java")
    Rel(core, initialization, "Uses for weights", "Java")
    Rel(core, config, "Reads", "Java")
    Rel(core, exceptions, "Throws/handles", "Java exceptions")
    Rel(preprocessing, dataset, "Loads from", "File I/O")
    Rel(preprocessing, core, "Provides training data to", "Tensor objects")
```
