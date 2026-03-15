<!-- Evaluation run: 20260303_212425 -->

<!-- Generated: 20260303_204548 -->

```mermaid
C4Context
    Title Architecture Diagram

    Person(developer, "Developer", "Uses the neural network library for machine learning tasks")
    System(nn_library, "Neural Network Library", "A Java library for building and training neural networks")
    System(usecase_housing, "Egypt Housing Prices Prediction", "Example use case demonstrating end-to-end workflow")

    System_Boundary(nn_core, "Core Framework") {
        Container(config, "NetworkConfig & TrainingConfig", "Java", "Configuration for network structure and training parameters")
        Container(layers, "Layer & DenseLayer", "Java", "Base and dense layers for network construction")
        Container(input_layer, "InputLayer", "Java", "Handles input data feeding into the network")
        Container(tensor, "Tensor", "Java", "Data structure for holding numerical data")
        Container(nn_core_impl, "NeuralNetwork", "Java", "Main class managing forward and backward passes")
    }

    System_Boundary(activations, "Activation Functions") {
        Container(activation_interface, "ActivationFunction", "Java", "Interface for activation functions")
        Container(sigmoid, "Sigmoid", "Java", "Sigmoid activation and derivative")
        Container(relu, "ReLU", "Java", "Rectified Linear Unit activation")
        Container(tanh, "Tanh", "Java", "Hyperbolic tangent activation")
        Container(linear, "Linear", "Java", "Linear/identity activation")
    }

    System_Boundary(loss_functions, "Loss Functions") {
        Container(loss_interface, "LossFunction", "Java", "Interface for loss calculation")
        Container(mse, "MeanSquaredError", "Java", "MSE loss for regression")
        Container(cross_entropy, "CrossEntropy", "Java", "Cross-entropy loss for classification")
    }

    System_Boundary(optimizers, "Optimizers") {
        Container(optimizer_interface, "Optimizer", "Java", "Interface for weight update rules")
        Container(grad_descent, "GradientDescent", "Java", "Standard gradient descent optimizer")
    }

    System_Boundary(initialization, "Weight Initialization") {
        Container(init_interface, "WeightInitializer", "Java", "Interface for weight initialization strategies")
        Container(xavier, "Xavier", "Java", "Xavier/Glorot initialization")
        Container(random_uniform, "RandomUniform", "Java", "Random uniform initialization")
    }

    System_Boundary(preprocessing, "Data Preprocessing") {
        Container(dataset, "Dataset", "Java", "Loads and holds raw housing price data")
        Container(preprocessor, "Preprocessor", "Java", "Normalizes, encodes, and transforms housing data")
        Container(preprocessing_state, "PreprocessingState", "Java", "Stores normalization and encoding mappings")
        Container(processed_dataset, "ProcessedDataset", "Java", "Stores processed feature and target data")
        Container(split, "Split", "Java", "Splits dataset into train/test sets")
    }

    Rel(developer, nn_library, "Uses", "Java API")
    Rel(nn_library, usecase_housing, "Includes example for", "End-to-end regression")

    Rel(config, nn_core_impl, "Configures", "Java")
    Rel(layers, nn_core_impl, "Composes network", "Java")
    Rel(input_layer, nn_core_impl, "Feeds input data", "Java")
    Rel(tensor, nn_core_impl, "Carries data", "Java")
    Rel(nn_core_impl, activation_interface, "Uses", "Java")
    Rel(nn_core_impl, loss_interface, "Uses", "Java")
    Rel(nn_core_impl, optimizer_interface, "Uses", "Java")

    Rel(activation_interface, sigmoid, "Implemented by", "Java")
    Rel(activation_interface, relu, "Implemented by", "Java")
    Rel(activation_interface, tanh, "Implemented by", "Java")
    Rel(activation_interface, linear, "Implemented by", "Java")

    Rel(loss_interface, mse, "Implemented by", "Java")
    Rel(loss_interface, cross_entropy, "Implemented by", "Java")

    Rel(optimizer_interface, grad_descent, "Implemented by", "Java")

    Rel(init_interface, xavier, "Implemented by", "Java")
    Rel(init_interface, random_uniform, "Implemented by", "Java")

    Rel(usecase_housing, dataset, "Loads data", "CSV")
    Rel(dataset, preprocessor, "Provides raw data", "Java")
    Rel(preprocessor, preprocessing_state, "Saves state", "Java")
    Rel(preprocessor, processed_dataset, "Outputs processed data", "Java")
    Rel(processed_dataset, split, "Splits data", "Java")
    Rel(split, nn_core_impl, "Feeds training/testing data", "Java")
```

