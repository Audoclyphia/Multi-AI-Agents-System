<!-- Evaluation run: 20260303_205437 -->

<!-- Generated: 20260303_204548 -->

```mermaid
C4Context
    Person(user, "Data Scientist", "Uses the library to build and train neural networks")

    System(nn_library, "Soft-Computing Library", "A neural network library for building, training, and evaluating models")

    System_Boundary(nn_components, "Neural Network Core Components") {
        Container(activations, "Activation Functions", "Java", "Implements Sigmoid, ReLU, Tanh, Linear")
        Container(layers, "Layers", "Java", "Manages InputLayer and DenseLayer")
        Container(core, "NeuralNetwork", "Java", "Orchestrates forward and backward propagation")
        Container(config, "Configuration", "Java", "Holds NetworkConfig and TrainingConfig")
        Container(loss, "Loss Functions", "Java", "MeanSquaredError, CrossEntropy")
        Container(optimizers, "Optimizers", "Java", "GradientDescent")
        Container(initialization, "Weight Initialization", "Java", "Xavier, RandomUniform")
        Container(tensor, "Tensor", "Java", "Data structure for multi-dimensional arrays")
    }

    System_Boundary(usecase, "Egypt Housing Prices Prediction") {
        Container(preprocessing, "Preprocessing", "Java", "Handles normalization, encoding, and splitting")
        Container(dataset, "Dataset", "Java", "Loads and stores housing data")
        Container(training, "Model Training", "Java", "Trains neural network on housing data")
    }

    Rel(user, nn_library, "Uses API to build models", "Java")
    Rel(nn_library, preprocessing, "Preprocesses input data", "Java")
    Rel(preprocessing, dataset, "Loads raw data", "CSV")
    Rel(preprocessing, preprocessing, "Splits into train/test", "Split.java")
    Rel(preprocessing, core, "Feeds processed data", "Tensor")
    Rel(config, core, "Configures network and training", "NetworkConfig, TrainingConfig")
    Rel(activations, layers, "Used by DenseLayer", "ActivationFunction interface")
    Rel(layers, core, "Composes network layers", "Layer interface")
    Rel(core, loss, "Calculates loss", "LossFunction interface")
    Rel(core, optimizers, "Updates weights", "Optimizer interface")
    Rel(initialization, layers, "Initializes weights", "WeightInitializer interface")
    Rel(core, tensor, "Processes data", "Forward/Backward pass")
    Rel(training, core, "Trains model", "train() method")
    Rel(training, loss, "Evaluates performance", "Loss computation")
```

