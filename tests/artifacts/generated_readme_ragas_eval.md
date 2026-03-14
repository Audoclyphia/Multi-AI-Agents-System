# Soft-Computing Library

A Java-based neural network framework with comprehensive machine learning capabilities, including specialized utilities for housing price prediction and general-purpose neural network operations.

This library provides a complete implementation of feedforward neural networks with support for various activation functions, layer types, optimization algorithms, and data preprocessing workflows. Built with a modular architecture, it offers robust configuration management and extensible components for both research and production applications.

## Installation

This project requires Java 8 or higher and Maven 3.6+ for building. To install and set up the development environment:

```bash
# Clone the repository
git clone <repository-url>
cd Soft-Computing

# Build the project using Maven
mvn clean compile

# Package the library
mvn package
```

## Usage

### Basic Neural Network Creation

```java
// Create network configuration
NetworkConfig config = new NetworkConfig();
config.setInputSize(10);
config.addLayerConfig(new LayerConfig("dense", 64, "relu"));
config.addLayerConfig(new LayerConfig("dense", 32, "sigmoid"));
config.addLayerConfig(new LayerConfig("dense", 1, "linear"));

// Create and initialize the neural network
NeuralNetwork network = new NeuralNetwork(config);
network.initialize(new Xavier());

// Prepare training data
Tensor input = new Tensor(new double[][]{{...}});
Tensor target = new Tensor(new double[][]{{...}});

// Configure training
TrainingConfig trainConfig = new TrainingConfig();
trainConfig.setEpochs(100);
trainConfig.setLearningRate(0.01);
trainConfig.setLossFunction("mse");

// Train the network
network.train(input, target, trainConfig);
```

### Housing Price Prediction Preprocessing

```java
// Load and preprocess housing data
Preprocessing preprocessor = new Preprocessing();
Dataset housingData = Dataset.loadFromCSV("housing_data.csv");

// Apply normalization and encoding
housingData = preprocessor.normalize(housingData);
housingData = preprocessor.encodeCategorical(housingData);

// Split dataset for training and evaluation
Dataset[] split = housingData.split(0.8); // 80% training, 20% testing
Dataset trainingData = split[0];
Dataset testingData = split[1];
```

### Custom Activation Functions

```java
// Use different activation functions
ActivationFunction relu = new ReLU();
ActivationFunction sigmoid = new Sigmoid();
ActivationFunction tanh = new Tanh();

// Apply activation to tensor data
Tensor input = new Tensor(new double[]{1.0, -2.0, 3.0});
Tensor output = relu.forward(input);
```

## Features

- **Complete Neural Network Framework**: Feedforward networks with configurable layers and activation functions
- **Multiple Activation Functions**: ReLU, Sigmoid, Tanh, Linear, and custom implementations
- **Flexible Layer Architecture**: Dense layers, input layers, and extensible layer interface
- **Comprehensive Training System**: Backpropagation with gradient descent optimization
- **Multiple Loss Functions**: Mean Squared Error and Cross Entropy support
- **Data Preprocessing Utilities**: Specialized preprocessing for housing price prediction
- **Robust Configuration Management**: Type-safe configuration objects for network and training parameters
- **Tensor Operations**: Efficient numerical computation with tensor data structures
- **Weight Initialization**: Xavier and Random Uniform initialization strategies
- **Exception Handling**: Comprehensive error handling with domain-specific exceptions

## Architecture

The library follows a modular architecture organized into two main domains:

**Neural Network Core** (`fcai.sclibrary.nn`):
- **Core Components**: `NeuralNetwork`, `Tensor` - Main orchestrators and data structures
- **Layers**: `Layer`, `DenseLayer`, `InputLayer` - Neural network building blocks
- **Activations**: `ActivationFunction`, `ReLU`, `Sigmoid`, `Tanh`, `Linear` - Non-linear transformations
- **Optimization**: `Optimizer`, `GradientDescent` - Training algorithms
- **Loss Functions**: `LossFunction`, `MeanSquaredError`, `CrossEntropy` - Objective metrics
- **Configuration**: `NetworkConfig`, `TrainingConfig` - Network and training parameters

**Application Use Cases** (`fcai.sclibrary.usecases`):
- **EgyptHousingPricesPrediction**: Specialized preprocessing and dataset management for housing price prediction

## Project Structure

```
Soft-Computing/
└── src/
    └── main/
        └── java/
            └── fcai/
                └── sclibrary/
                    ├── nn/                          # Neural network core
                    │   ├── activations/             # Activation functions
                    │   │   ├── ActivationFunction.java
                    │   │   ├── Linear.java
                    │   │   ├── ReLU.java
                    │   │   ├── Sigmoid.java
                    │   │   └── Tanh.java
                    │   ├── config/                  # Configuration classes
                    │   │   ├── NetworkConfig.java
                    │   │   └── TrainingConfig.java
                    │   ├── core/                    # Core neural network
                    │   │   ├── NeuralNetwork.java
                    │   │   └── Tensor.java
                    │   ├── exceptions/              # Custom exceptions
                    │   │   ├── DimensionMismatchException.java
                    │   │   ├── InvalidConfigurationException.java
                    │   │   └── TrainingException.java
                    │   ├── initialization/          # Weight initialization
                    │   │   ├── RandomUniform.java
                    │   │   ├── WeightInitializer.java
                    │   │   └── Xavier.java
                    │   ├── layers/                  # Neural network layers
                    │   │   ├── DenseLayer.java
                    │   │   ├── InputLayer.java
                    │   │   └── Layer.java
                    │   ├── loss/                    # Loss functions
                    │   │   ├── CrossEntropy.java
                    │   │   ├── LossFunction.java
                    │   │   └── MeanSquaredError.java
                    │   └── optimizers/              # Optimization algorithms
                    │       ├── GradientDescent.java
                    │       └── Optimizer.java
                    └── usecases/                    # Application use cases
                        └── EgyptHousingPricesPrediction/
                            ├── Dataset.java
                            └── Preprocessing.java
```

## API Reference

### Core Classes

**NeuralNetwork**: Main class for creating, training, and using neural networks.
- `initialize(WeightInitializer)`: Initializes network weights
- `train(Tensor, Tensor, TrainingConfig)`: Trains the network on provided data
- `predict(Tensor)`: Makes predictions using the trained network

**Tensor**: Multi-dimensional array for numerical computations.
- Constructors for 1D and 2D data arrays
- Mathematical operations and transformations

**ActivationFunction**: Interface for activation function implementations.
- `forward(double)`: Applies activation function
- `derivative(double)`: Computes derivative for backpropagation

## Contributing

Contributions to the Soft-Computing Library are welcome. Please follow these guidelines:

1. Fork the repository and create a feature branch
2. Ensure code follows the existing style and conventions
3. Include comprehensive tests for new functionality
4. Update documentation accordingly
5. Submit a pull request with a clear description of changes

For major changes, please open an issue first to discuss proposed modifications.

## License

This project currently does not have a specified license. Please contact the repository maintainers for licensing information.