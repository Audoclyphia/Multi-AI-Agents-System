<!-- Generated: 20260304_225558 -->

```mermaid
C4Context
    title Architecture Diagram

    Person(user, "User", "End user of the neural network library")

    System(nn_library, "Neural Network Library", "A Java library for building and training neural networks")

    Container_Boundary(core, "Core Components") {
        Container(neural_network, "NeuralNetwork", "Java", "Main class for managing the neural network lifecycle")
        Container(layers, "Layers", "Java", "Manages layer operations including forward and backward propagation")
        Container(tensor, "Tensor", "Java", "Represents multi-dimensional data arrays used in computations")
    }

    Container_Boundary(config, "Configuration & Setup") {
        Container(network_config, "NetworkConfig", "Java", "Holds configuration for network architecture")
        Container(training_config, "TrainingConfig", "Java", "Holds configuration for training process")
        Container(weight_init, "Weight Initialization", "Java", "Implements weight initialization strategies like Xavier and Random Uniform")
    }

    Container_Boundary(compute, "Computation Modules") {
        Container(activations, "Activation Functions", "Java", "Implements Sigmoid, ReLU, Tanh, Linear and their derivatives")
        Container(loss, "Loss Functions", "Java", "Implements MeanSquaredError, CrossEntropy")
        Container(optimizer, "Optimizers", "Java", "Implements GradientDescent for parameter updates")
    }

    Container_Boundary(usecase, "Use Case: Egypt Housing Prices Prediction") {
        Container(preprocessing, "Preprocessing", "Java", "Handles normalization, encoding, and splitting of housing dataset")
        Container(dataset, "Dataset", "Java", "Represents raw and processed housing price data")
    }

    Rel(user, nn_library, "Uses", "API")
    Rel(nn_library, neural_network, "Orchestrates", "Java")
    Rel(neural_network, layers, "Uses for forward/backward pass", "Java")
    Rel(layers, tensor, "Operates on", "Tensor computation")
    Rel(neural_network, network_config, "Initialized with", "Java")
    Rel(neural_network, training_config, "Trained with", "Java")
    Rel(layers, weight_init, "Initialized using", "Weight initialization")
    Rel(layers, activations, "Applies", "Activation function")
    Rel(neural_network, loss, "Computes loss using", "Java")
    Rel(neural_network, optimizer, "Updates weights using", "Gradient descent")
    Rel(nn_library, preprocessing, "Includes use case", "Java")
    Rel(preprocessing, dataset, "Processes", "Dataset")
    Rel(preprocessing, neural_network, "Feeds preprocessed data to", "Java")
```
