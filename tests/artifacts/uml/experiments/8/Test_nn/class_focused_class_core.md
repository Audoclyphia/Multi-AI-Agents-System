<!-- repo=repo://AbanobEssam19/Test_nn  variation=class_focused -->

```mermaid
classDiagram
    direction TB

    namespace activations {
        class ActivationFunction {
            <<Interface>>
            +forward(x: double): double
            +derivative(x: double): double
        }
        class ReLU {
            +forward(x: double): double
            +derivative(x: double): double
        }
        class Linear {
            +forward(x: double): double
            +derivative(x: double): double
        }
        class Tanh {
            +forward(x: double): double
            +derivative(x: double): double
        }
        class Sigmoid {
            +forward(x: double): double
            +derivative(x: double): double
        }
    }

    namespace layers {
        class Layer {
            <<Interface>>
            +forward(input: Tensor): Tensor
            +backward(gradOutput: Tensor): Tensor
            +updateParameters(optimizer: Optimizer): void
        }
        class DenseLayer {
            -input: Tensor
            -output: Tensor
            -inputSize: int
            -outputSize: int
            -weights: Tensor
            -biases: Tensor
            -activationFunction: ActivationFunction
            +forward(input: Tensor): Tensor
            +backward(gradOutput: Tensor): Tensor
            +updateParameters(optimizer: Optimizer): void
            +build(inputSize: int): void
        }
        class InputLayer {
            +forward(input: Tensor): Tensor
            +backward(gradOutput: Tensor): Tensor
            +updateParameters(optimizer: Optimizer): void
        }
    }

    namespace initialization {
        class WeightInitializer {
            <<Interface>>
            +initialize(rows: int, cols: int): Tensor
        }
        class RandomUniform {
            +initialize(rows: int, cols: int): Tensor
        }
        class Xavier {
            +initialize(rows: int, cols: int): Tensor
        }
    }

    namespace loss {
        class LossFunction {
            <<Interface>>
            +computeError(predicted: Tensor, target: Tensor): double
        }
        class MeanSquaredError {
            +computeError(predicted: Tensor, target: Tensor): double
        }
        class CrossEntropy {
            +computeError(predicted: Tensor, target: Tensor): double
        }
    }

    namespace optimizers {
        class Optimizer {
            <<Interface>>
            +update(weights: Tensor, gradients: Tensor): void
            +update(biases: Tensor, gradients: Tensor): void
        }
        class GradientDescent {
            +update(weights: Tensor, gradients: Tensor): void
            +update(biases: Tensor, gradients: Tensor): void
        }
    }

    namespace core {
        class NeuralNetwork {
            -networkConfig: NetworkConfig
            -trainingConfig: TrainingConfig
            +compile(): void
            +train(data: Tensor, labels: Tensor): void
            +predict(input: Tensor): Tensor
            +evaluate(testData: Tensor, testLabels: Tensor): double
        }
        class Tensor {
            -data: double[][]
            +get(row: int, col: int): double
            +set(row: int, col: int, value: double)
            +getRows(): int
            +getCols(): int
            +multiply(other: Tensor): Tensor
            +add(other: Tensor): Tensor
            +subtract(other: Tensor): Tensor
            +transpose(): Tensor
        }
    }

    namespace config {
        class NetworkConfig {
            -layers: List~Layer~
            -lossFunction: LossFunction
            -optimizer: Optimizer
            -weightInitializer: WeightInitializer
            +getLayers(): List~Layer~
            +getLossFunction(): LossFunction
            +getOptimizer(): Optimizer
            +getWeightInitializer(): WeightInitializer
        }
        class TrainingConfig {
            -epochs: int
            -batchSize: int
            -learningRate: double
            -useBias: boolean
            +getEpochs(): int
            +getBatchSize(): int
            +getLearningRate(): double
            +getUseBias(): boolean
        }
    }

    namespace exceptions {
        class TrainingException {
            +TrainingException(message: String)
            +TrainingException(message: String, cause: Throwable)
        }
        class DimensionMismatchException {
            +DimensionMismatchException(message: String)
        }
        class InvalidConfigurationException {
            +InvalidConfigurationException(message: String)
        }
    }

    ActivationFunction <|-- ReLU
    ActivationFunction <|-- Linear
    ActivationFunction <|-- Tanh
    ActivationFunction <|-- Sigmoid

    Layer <|-- DenseLayer
    Layer <|-- InputLayer

    WeightInitializer <|-- RandomUniform
    WeightInitializer <|-- Xavier

    LossFunction <|-- MeanSquaredError
    LossFunction <|-- CrossEntropy

    Optimizer <|-- GradientDescent

    NeuralNetwork --> NetworkConfig : owns
    NeuralNetwork --> TrainingConfig : owns
    NeuralNetwork --> Layer : uses
    NeuralNetwork --> Tensor : uses

    NetworkConfig --> Layer : contains
    NetworkConfig --> LossFunction : specifies
    NetworkConfig --> Optimizer : specifies
    NetworkConfig --> WeightInitializer : specifies

    DenseLayer --> Tensor : weights, biases, input/output
    DenseLayer --> ActivationFunction : applies

    InputLayer --> Tensor : input/output

    GradientDescent --> Tensor : updates

    TrainingException <|-- DimensionMismatchException
    TrainingException <|-- InvalidConfigurationException
```
