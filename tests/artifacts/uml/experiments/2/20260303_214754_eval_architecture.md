<!-- Evaluation run: 20260303_214754 -->

C4Context
    Person(user, "Data Scientist", "Uses the library to build and train neural networks for tasks like housing price prediction")

    System(nn_library, "Neural Network Library", "A Java library for building and training neural networks")

    System(usecase_system, "Egypt Housing Prices Prediction", "A use case demonstrating the library on a real-world dataset")

    Container_Boundary(nn_components, "Core Neural Network Components") {
        Container(layers, "Layers", "Java", "Manages neural network layers including InputLayer and DenseLayer")
        Container(activations, "Activation Functions", "Java", "Implements functions like Sigmoid, ReLU, Tanh, and Linear")
        Container(loss, "Loss Functions", "Java", "Implements MeanSquaredError and CrossEntropy for training")
        Container(optimizers, "Optimizers", "Java", "Implements GradientDescent and other optimization algorithms")
        Container(initialization, "Weight Initialization", "Java", "Handles weight initialization via Xavier and RandomUniform")
        Container(core, "Core Engine", "Java", "Contains NeuralNetwork class managing forward/backward propagation")
        Container(config, "Configuration", "Java", "Manages NetworkConfig and TrainingConfig")
        Container(tensor, "Tensor", "Java", "Represents data flow through the network")
    }

    Container_Boundary(usecase_processing, "Data Preprocessing") {
        Container(preprocessor, "Preprocessor", "Java", "Handles normalization, encoding, and transformation of input data")
        Container(split, "Dataset Splitter", "Java", "Splits dataset into training and testing subsets")
        Container(state, "Preprocessing State", "Java", "Stores encoding maps and normalization parameters")
        Container(processed_data, "ProcessedDataset", "Java", "Stores final preprocessed data ready for training")
    }

    Rel(user, usecase_system, "Uses for model training", "Java")
    Rel(usecase_system, preprocessor, "Preprocesses housing data", "Java")
    Rel(preprocessor, state, "Saves scaling/encoding state", "Java")
    Rel(preprocessor, processed_data, "Outputs processed dataset", "Java")
    Rel(split, processed_data, "Splits into train/test sets", "Java")
    Rel(usecase_system, nn_library, "Utilizes neural network components", "Java")
    Rel(nn_library, layers, "Uses layer types", "Java")
    Rel(layers, activations, "Applies activation functions", "Java")
    Rel(core, loss, "Computes loss during training", "Java")
    Rel(core, optimizers, "Updates weights using gradients", "Java")
    Rel(optimizers, initialization, "Initializes weights at start", "Java")
    Rel(core, tensor, "Transfers data between layers", "Java")
    Rel(config, core, "Configures network structure and training", "Java")

    UpdateElementStyle(user, $fontColor="black", $borderColor="black", $bgColor="#D6D6D6")
    UpdateElementStyle(nn_library, $fontColor="black", $borderColor="black", $bgColor="#F0F8FF")
    UpdateElementStyle(usecase_system, $fontColor="black", $borderColor="black", $bgColor="#E0FFE0")
