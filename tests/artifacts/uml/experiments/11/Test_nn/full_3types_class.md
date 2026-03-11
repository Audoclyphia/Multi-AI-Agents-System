<!-- repo=repo://AbanobEssam19/Test_nn  variation=full_3types -->

```mermaid
classDiagram
    direction TB

    %% Core neural network interfaces and base classes
    namespace nn_activations {
        class ActivationFunction {
            <<Interface>>
            +forward(x: double) double
            +derivative(x: double) double
        }
        class ReLU {
            +forward(x: double) double
            +derivative(x: double) double
        }
        class Linear {
            +forward(x: double) double
            +derivative(x: double) double
        }
        class Sigmoid {
            +forward(x: double) double
            +derivative(x: double) double
        }
        class Tanh {
            +forward(x: double) double
            +derivative(x: double) double
        }
    }

    namespace nn_layers {
        class Layer {
            <<Interface>>
            +forward(input: Tensor) Tensor
            +backward(gradient: Tensor) Tensor
            +update(optimizer: Optimizer)
        }
        class DenseLayer {
            -weights: Tensor
            -bias: Tensor
            +DenseLayer(inputSize: int, outputSize: int, activation: ActivationFunction)
            +forward(input: Tensor) Tensor
            +backward(gradient: Tensor) Tensor
            +update(optimizer: Optimizer)
        }
        class InputLayer {
            +forward(input: Tensor) Tensor
            +backward(gradient: Tensor) Tensor
            +update(optimizer: Optimizer)
        }
    }

    namespace nn_loss {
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

    namespace nn_optimizers {
        class Optimizer {
            <<Interface>>
            +update(layer: Layer)
        }
        class GradientDescent {
            -learningRate: double
            +GradientDescent(learningRate: double)
            +update(layer: Layer)
        }
    }

    namespace nn_core {
        class NeuralNetwork {
            -layers: List~Layer~
            +NeuralNetwork(config: NetworkConfig)
            +compile()
            +train(X: Tensor, y: Tensor, config: TrainingConfig)
            +predict(X: Tensor) Tensor
        }
        class Tensor {
            -data: double[][]
            +Tensor(rows: int, cols: int)
            +dot(other: Tensor) Tensor
            +add(other: Tensor) Tensor
            +transpose() Tensor
        }
    }

    namespace nn_config {
        class NetworkConfig {
            -layers: List~Layer~
            -lossFunction: LossFunction
            -optimizer: Optimizer
        }
        class TrainingConfig {
            -epochs: int
            -batchSize: int
            -learningRate: double
        }
    }

    namespace nn_initialization {
        class WeightInitializer {
            <<Interface>>
            +initialize(rows: int, cols: int) Tensor
        }
        class Xavier {
            +initialize(rows: int, cols: int) Tensor
        }
        class RandomUniform {
            +initialize(rows: int, cols: int) Tensor
        }
    }

    %% Implementation relationships
    ReLU ..|> ActivationFunction
    Linear ..|> ActivationFunction
    Sigmoid ..|> ActivationFunction
    Tanh ..|> ActivationFunction

    DenseLayer ..|> Layer
    InputLayer ..|> Layer

    MeanSquaredError ..|> LossFunction
    CrossEntropy ..|> LossFunction

    GradientDescent ..|> Optimizer

    Xavier ..|> WeightInitializer
    RandomUniform ..|> WeightInitializer

    %% Key associations and dependencies
    NeuralNetwork --> Layer
    NeuralNetwork --> LossFunction
    NeuralNetwork --> Optimizer
    NeuralNetwork ..> NetworkConfig
    NeuralNetwork ..> TrainingConfig

    DenseLayer --> ActivationFunction
    DenseLayer ..> WeightInitializer
    DenseLayer --> Tensor

    Layer ..> Optimizer
    Layer ..> Tensor

    LossFunction ..> Tensor
```
