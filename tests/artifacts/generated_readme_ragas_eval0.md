# Neural Network Implementation

A Java-based neural network library for machine learning applications.

---

## Installation

```bash
# Clone the repository
git clone https://github.com/user/repo.git
cd Soft-Computing

# Compile the source code
javac -d bin src/main/java/fcai/*.java
```

---

## Usage

```java
import fcai.*;

public class Main {
    public static void main(String[] args) {
        // Create network configuration
        NetworkConfig config = new NetworkConfig();
        config.addLayer(2, 4); // Input layer with 2 neurons, hidden layer with 4 neurons
        config.addLayer(4, 1); // Hidden layer with 4 neurons, output layer with 1 neuron
        
        // Create neural network
        NeuralNetwork network = new NeuralNetwork(config);
        
        // Training data
        double[][] inputs = {{0, 0}, {0, 1}, {1, 0}, {1, 1}};
        double[][] outputs = {{0}, {1}, {1}, {0}};
        
        // Training configuration
        TrainingConfig trainingConfig = new TrainingConfig();
        trainingConfig.setLearningRate(0.1);
        trainingConfig.setEpochs(1000);
        
        // Train the network
        network.train(inputs, outputs, trainingConfig);
        
        // Test the network
        for (int i = 0; i < inputs.length; i++) {
            double[] prediction = network.predict(inputs[i]);
            System.out.println("Input: " + java.util.Arrays.toString(inputs[i]) + 
                             " Prediction: " + java.util.Arrays.toString(prediction));
        }
    }
}
```

---

## Features

- **Modular Architecture**: Clean separation between network configuration, training parameters, and core neural network logic
- **Configurable Layers**: Support for multiple layer types with customizable neuron counts
- **Loss Functions**: Multiple loss function implementations for different training scenarios
- **Training Configuration**: Flexible training parameters including learning rate and epoch count
- **Extensible Design**: Easy to add new layer types and loss functions through well-defined interfaces

---

## Architecture

The library follows a layered architecture with clear separation of concerns:

```
┌─────────────────┐     ┌─────────────────┐     ┌─────────────────┐
│  NeuralNetwork  │────▶│  TrainingConfig │────▶│  NetworkConfig  │
└─────────────────┘     └─────────────────┘     └─────────────────┘
         │                         │                         │
         ▼                         ▼                         ▼
┌─────────────────┐     ┌─────────────────┐     ┌─────────────────┐
│     Layer       │────▶│  LossFunction   │────▶│     Neuron      │
└─────────────────┘     └─────────────────┘     └─────────────────┘
```

- **NeuralNetwork**: Main class that orchestrates training and prediction
- **NetworkConfig**: Manages network architecture and layer configuration
- **TrainingConfig**: Handles training parameters and optimization settings
- **Layer**: Abstract base class for different layer implementations
- **LossFunction**: Interface for various loss function implementations

---

## Project Structure

```
Soft-Computing/
├── src/
│   └── main/
│       └── java/
│           └── fcai/
│               ├── NeuralNetwork.java      # Main neural network implementation
│               ├── NetworkConfig.java      # Network configuration management
│               ├── TrainingConfig.java     # Training parameters configuration
│               ├── Layer.java              # Layer abstraction
│               ├── DenseLayer.java         # Dense layer implementation
│               ├── LossFunction.java       # Loss function abstraction
│               ├── MSELoss.java            # Mean Squared Error loss implementation
│               └── SigmoidActivation.java  # Sigmoid activation function
└── README.md
```

---

## Contributing

Contributions are welcome! Please follow these guidelines:

1. Fork the repository and create a feature branch
2. Ensure all code follows Java coding standards
3. Add appropriate unit tests for new functionality
4. Submit a pull request with a clear description of changes
5. Ensure all existing tests pass before submission

Report issues and feature requests in the GitHub Issues section.

---

## License

This project is licensed under the None License - see the [LICENSE](LICENSE) file for details.