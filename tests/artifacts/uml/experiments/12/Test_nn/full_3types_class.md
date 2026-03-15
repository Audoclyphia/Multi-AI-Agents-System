<!-- repo=repo://AbanobEssam19/Test_nn  variation=full_3types -->

```mermaid
classDiagram
    direction TB

    namespace activations {
        class ActivationFunction {
            <<Interface>>
            +forward(input: double): double
            +derivative(input: double): double
        }
        class ReLU {
            +ReLU()
            +forward(input: double): double
            +derivative(input: double): double
        }
        class Linear {
            +Linear()
            +forward(input: double): double
            +derivative(input: double): double
        }
        class Tanh {
            +Tanh()
            +forward(input: double): double
            +derivative(input: double): double
        }
        class Sigmoid {
            +Sigmoid()
            +forward(input: double): double
            +derivative(input: double): double
        }
    }

    namespace layers {
        class Layer {
            <<Interface>>
        }
        class DenseLayer {
            +forward(input: Tensor): Tensor
            +backward(gradient: Tensor): Tensor
        }
        class InputLayer {
            +forward(input: Tensor): Tensor
        }
    }

    namespace loss {
        class LossFunction {
            <<Interface>>
        }
        class MeanSquaredError {
            +compute(predicted: Tensor, target: Tensor): double
        }
        class CrossEntropy {
            +compute(predicted: Tensor, target: Tensor): double
        }
    }

    namespace initialization {
        class WeightInitializer {
            <<Interface>>
        }
        class Xavier {
            +initialize(rows: int, cols: int): Tensor
        }
        class RandomUniform {
            +initialize(rows: int, cols: int): Tensor
        }
    }

    namespace optimizers {
        class Optimizer {
            <<Interface>>
        }
        class GradientDescent {
            +update(parameters: List~Tensor~, gradients: List~Tensor~)
        }
    }

    namespace core {
        class NeuralNetwork {
            -layers: List~Layer~
            -lossFunction: LossFunction
            -optimizer: Optimizer
            +compile(config: NetworkConfig)
            +train(features: Tensor, labels: Tensor, config: TrainingConfig)
            +predict(features: Tensor): Tensor
        }
        class Tensor {
            -data: double[][]
            +dot(other: Tensor): Tensor
            +add(other: Tensor): Tensor
            +transpose(): Tensor
        }
    }

    namespace config {
        class TrainingConfig {
            -epochs: int
            -batchSize: int
            -learningRate: double
            -useBias: boolean
        }
        class NetworkConfig {
            -layers: List~Layer~
            -lossFunction: LossFunction
            -optimizer: Optimizer
            -weightInitializer: WeightInitializer
        }
    }

    namespace exceptions {
        class TrainingException
        class DimensionMismatchException
        class InvalidConfigurationException
    }

    namespace dataset {
        class DataRow
        class DataLoader
        class RawDataset
        class ColumnType {
            <<Enumeration>>
        }
    }

    namespace preprocessing {
        class Preprocessor
        class PreprocessingState
        class ProcessedDataset
        class Split
    }

    %% Implementation relationships
    ReLU ..|> ActivationFunction
    Linear ..|> ActivationFunction
    Tanh ..|> ActivationFunction
    Sigmoid ..|> ActivationFunction

    DenseLayer ..|> Layer
    InputLayer ..|> Layer

    MeanSquaredError ..|> LossFunction
    CrossEntropy ..|> LossFunction

    Xavier ..|> WeightInitializer
    RandomUniform ..|> WeightInitializer

    GradientDescent ..|> Optimizer

    %% Composition and usage relationships
    NeuralNetwork --> Layer
    NeuralNetwork --> LossFunction
    NeuralNetwork --> Optimizer
    NeuralNetwork ..> NetworkConfig : "uses"
    NeuralNetwork ..> TrainingConfig : "uses"

    NetworkConfig --> Layer
    NetworkConfig --> LossFunction
    NetworkConfig --> Optimizer
    NetworkConfig --> WeightInitializer

    DenseLayer ..> ActivationFunction : "uses"
    DenseLayer ..> Tensor : "operates on"
    GradientDescent ..> Tensor : "updates"

    %% Exception usage
    NeuralNetwork ..> TrainingException : "throws"
    Tensor ..> DimensionMismatchException : "throws"
    NetworkConfig ..> InvalidConfigurationException : "throws"
```
