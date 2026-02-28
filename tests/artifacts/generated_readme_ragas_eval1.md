# test
A data preprocessing and neural network implementation project.

This project provides a foundation for building and evaluating neural network models, with a focus on data preprocessing techniques and core neural network functionalities. It includes modules for data normalization, encoding, splitting datasets, and defining various network layers and activation functions. The primary use case is to facilitate rapid prototyping and experimentation with neural network architectures.

## Installation

The installation process involves cloning the repository and navigating to the project directory. As the project does not specify a package manager, manual setup within a Java development environment is required.

```bash
# Clone the repository
git clone https://github.com/user/test.git
cd test/Soft-Computing
```

Ensure a Java Development Kit (JDK) is installed and configured correctly. The project can then be compiled and run using standard Java tools.

## Usage

This project provides core components for neural network development. Key areas include data preprocessing and neural network initialization.

**1. Data Preprocessing:**

The `fcai.sclibrary.usecases.EgyptHousingPricesPrediction.Preprocessing` package contains classes for preprocessing data, such as `Preprocessor` for normalization and encoding, and `Split` for dividing datasets.

**2. Neural Network Initialization:**

The `fcai.sclibrary.nn.core.NeuralNetwork` class serves as the primary entry point for creating and training a neural network. Configuration is managed through `fcai.sclibrary.nn.config.NetworkConfig` and `fcai.sclibrary.nn.config.TrainingConfig` objects.

**3. Activation Functions:**

Implementations of common activation functions, such as ReLU and Sigmoid, are available in `fcai.sclibrary.nn.activations`.

```java
// Example of using ReLU activation function
ActivationFunction relu = new ReLU();
double input = -2.0;
double output = relu.forward(input);
// output will be 0.0
```

## Features

*   **Data Preprocessing:** Normalization, encoding, and transformation of data for machine learning.
*   **Dataset Splitting:** Division of datasets into training and testing subsets.
*   **Neural Network Core:**  Configurable layers and training parameters.
*   **Activation Functions:** ReLU, Sigmoid, Tanh, and Linear implementations.
*   **Layer Variety:** Dense and input layer support.
*   **Weight Initialization:** RandomUniform and Xavier strategies.
*   **Loss Functions:** Mean Squared Error and Cross Entropy implementations.
*   **Optimization:** Gradient Descent algorithm for training.

## Architecture

The project follows a modular design. The `fcai.sclibrary.nn` package encapsulates the core neural network functionalities, providing reusable components for building different network architectures.  The `fcai.sclibrary.usecases` package demonstrates a practical application with the Egypt Housing Prices Prediction use case.

The primary components interact as follows:

1.  **Activation Functions:** Apply non-linear transformations to layer outputs.
2.  **Layers:** Form the fundamental building blocks of the network, performing linear operations and activation.
3.  **Loss Functions:** Quantify the discrepancy between predictions and actual values.
4.  **Optimizers:** Adjust network weights to minimize the loss.
5.  **NeuralNetwork:**  Coordinates the entire process of training and prediction.

Data flows through the network during the forward pass, and weight updates occur during the backward pass based on the calculated loss.

## Project Structure

```
Soft-Computing/
├── src/               # Source code
│   └── main/
│       └── java/
│           └── fcai/
│               └── sclibrary/
│                   ├── nn/          # Core neural network implementation
│                   │   ├── activations/  # Activation function implementations
│                   │   ├── config/         # Configuration classes
│                   │   ├── core/           # Core Neural Network class
│                   │   ├── exceptions/     # Custom exceptions
│                   │   ├── initialization/ # Weight initialization strategies
│                   │   ├── layers/          # Layer implementations
│                   │   ├── loss/            # Loss function implementations
│                   │   └── optimizers/      # Optimization algorithm implementations
│                   └── usecases/     # Specific use case implementations
│                       └── EgyptHousingPricesPrediction/
│                           ├── Dataset/      # Dataset related classes
│                           └── Preprocessing/ # Data preprocessing classes
└── ... (other files and directories)
```

## Contributing

Contributions to this project are welcome. Please follow these guidelines:

1.  Fork the repository.
2.  Create a new branch for your changes.
3.  Ensure your code adheres to standard Java coding conventions.
4.  Submit a pull request with a clear description of your changes.
5.  Report any issues or bugs through the issue tracker.

## License

This project is currently without a specified license.