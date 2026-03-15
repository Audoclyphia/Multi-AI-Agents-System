<!-- repo=repo://AbanobEssam19/Test_nn  variation=full_3types -->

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
            +getInputData(): Tensor
            +getOutputData(): Tensor
            +getOutputSize(): int
            +build(inputSize: int): void
        }
        class DenseLayer {
            -input: Tensor
            -output: Tensor
            -inputSize: int
            -outputSize: int
            -weights: Tensor
            -biases: Tensor
            -weightGradients: Tensor
            -biasGradients: Tensor
            -z: Tensor
            -activationFunction: ActivationFunction
            +forward(input: Tensor): Tensor
            +backward(gradOutput: Tensor): Tensor
            +updateParameters(optimizer: Optimizer): void
            +getInputData(): Tensor
            +getOutputData(): Tensor
            +getOutputSize(): int
            +build(inputSize: int): void
        }
        class InputLayer {
            -input: Tensor
            -inputSize: int
            +forward(input: Tensor): Tensor
            +backward(gradOutput: Tensor): Tensor
            +updateParameters(optimizer: Optimizer): void
            +getInputData(): Tensor
            +getOutputData(): Tensor
            +getOutputSize(): int
            +build(inputSize: int): void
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
            +update(params: Tensor, grads: Tensor): Tensor
        }
        class GradientDescent {
            -learningRate: double
            +update(params: Tensor, grads: Tensor): Tensor
        }
    }

    namespace initialization {
        class WeightInitializer {
            <<Interface>>
        }
        class Xavier {
        }
        class RandomUniform {
        }
    }

    namespace core {
        class NeuralNetwork {
        }
        class Tensor {
        }
    }

    namespace config {
        class NetworkConfig {
        }
        class TrainingConfig {
        }
    }

    namespace exceptions {
        class TrainingException {
        }
        class DimensionMismatchException {
        }
        class InvalidConfigurationException {
        }
    }

    ReLU ..|> ActivationFunction
    Linear ..|> ActivationFunction
    Tanh ..|> ActivationFunction
    Sigmoid ..|> ActivationFunction

    DenseLayer ..|> Layer
    InputLayer ..|> Layer

    MeanSquaredError ..|> LossFunction
    CrossEntropy ..|> LossFunction

    GradientDescent ..|> Optimizer

    Xavier ..|> WeightInitializer
    RandomUniform ..|> WeightInitializer

    NeuralNetwork --> TrainingConfig
    NeuralNetwork --> NetworkConfig
    DenseLayer --> ActivationFunction
    DenseLayer --> Optimizer
    CrossEntropy ..> Tensor
    MeanSquaredError ..> Tensor
    GradientDescent ..> Tensor
    NeuralNetwork ..> Layer
    NeuralNetwork ..> LossFunction
    NeuralNetwork ..> Optimizer

    ReLU ~~~ Linear
    Linear ~~~ Tanh
    Tanh ~~~ Sigmoid
    DenseLayer ~~~ InputLayer
    MeanSquaredError ~~~ CrossEntropy
    Xavier ~~~ RandomUniform
    TrainingException ~~~ DimensionMismatchException
    DimensionMismatchException ~~~ InvalidConfigurationException
```
