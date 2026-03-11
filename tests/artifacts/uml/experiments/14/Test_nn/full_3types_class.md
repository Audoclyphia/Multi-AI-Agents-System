<!-- repo=repo://AbanobEssam19/Test_nn  variation=full_3types -->

```mermaid
classDiagram
    direction TB

    namespace activations {
        class ActivationFunction {
            <<Interface>>
            +forward(input: double) double
            +derivative(input: double) double
        }
        class ReLU {
            +forward(input: double) double
            +derivative(input: double) double
        }
        class Sigmoid {
            +forward(input: double) double
            +derivative(input: double) double
        }
        class Tanh {
            +forward(input: double) double
            +derivative(input: double) double
        }
        class Linear {
            +forward(input: double) double
            +derivative(input: double) double
        }
    }

    namespace layers {
        class Layer {
            <<Interface>>
            +forward(input: Tensor) Tensor
            +backward(gradient: Tensor) Tensor
        }
        class DenseLayer {
            +forward(input: Tensor) Tensor
            +backward(gradient: Tensor) Tensor
        }
        class InputLayer {
            +forward(input: Tensor) Tensor
        }
    }

    namespace initialization {
        class WeightInitializer {
            <<Interface>>
            +initialize(rows: int, cols: int) double[][]
        }
        class Xavier {
            +initialize(rows: int, cols: int) double[][]
        }
        class RandomUniform {
            +initialize(rows: int, cols: int) double[][]
        }
    }

    namespace loss {
        class LossFunction {
            <<Interface>>
            +compute(predicted: Tensor, target: Tensor) double
            +derivative(predicted: Tensor, target: Tensor) Tensor
        }
        class MeanSquaredError {
            +compute(predicted: Tensor, target: Tensor) double
            +derivative(predicted: Tensor, target: Tensor) Tensor
        }
        class CrossEntropy {
            +compute(predicted: Tensor, target: Tensor) double
            +derivative(predicted: Tensor, target: Tensor) Tensor
        }
    }

    namespace optimizers {
        class Optimizer {
            <<Interface>>
            +update(weights: double[][], gradients: double[][])
        }
        class GradientDescent {
            +update(weights: double[][], gradients: double[][])
        }
    }

    namespace core {
        class NeuralNetwork {
            +compile(config: NetworkConfig)
            +train(x: Tensor, y: Tensor, config: TrainingConfig)
            +predict(input: Tensor) Tensor
        }
        class Tensor {
            +data: double[][]
            +shape: int[]
            +get(row: int, col: int) double
            +set(row: int, col: int, value: double)
        }
    }

    namespace config {
        class NetworkConfig {
            +layers: Layer[]
            +loss: LossFunction
            +optimizer: Optimizer
            +weightInitializer: WeightInitializer
        }
        class TrainingConfig {
            +epochs: int
            +learningRate: double
            +batchSize: int
        }
    }

    ReLU ..|> ActivationFunction
    Sigmoid ..|> ActivationFunction
    Tanh ..|> ActivationFunction
    Linear ..|> ActivationFunction

    DenseLayer ..|> Layer
    InputLayer ..|> Layer

    Xavier ..|> WeightInitializer
    RandomUniform ..|> WeightInitializer

    MeanSquaredError ..|> LossFunction
    CrossEntropy ..|> LossFunction

    GradientDescent ..|> Optimizer

    DenseLayer --> ActivationFunction : uses
    NeuralNetwork --> Layer : contains
    NeuralNetwork --> LossFunction : uses
    NeuralNetwork --> Optimizer : uses
    NeuralNetwork --> WeightInitializer : uses
    NetworkConfig --> Layer : configures
    NetworkConfig --> LossFunction : configures
    NetworkConfig --> Optimizer : configures
    NetworkConfig --> WeightInitializer : configures
```
