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
        class DenseLayer {
            -input: Tensor
            -output: Tensor
            -weights: Tensor
            -biases: Tensor
            -activationFunction: ActivationFunction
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
        class Tensor {
        }
        class NeuralNetwork {
        }
    }

    ReLU ..|> ActivationFunction
    Linear ..|> ActivationFunction
    Tanh ..|> ActivationFunction
    Sigmoid ..|> ActivationFunction

    InputLayer ..|> Layer
    DenseLayer ..|> Layer

    MeanSquaredError ..|> LossFunction
    CrossEntropy ..|> LossFunction

    GradientDescent ..|> Optimizer

    Xavier ..|> WeightInitializer
    RandomUniform ..|> WeightInitializer

    DenseLayer --> ActivationFunction
    NeuralNetwork --> Layer
    NeuralNetwork --> LossFunction
    NeuralNetwork --> Optimizer
    Layer ..> Tensor
    LossFunction ..> Tensor
    Optimizer ..> Tensor

    %% Invisible links for layout - one per line
    ReLU ~~~ Linear
    Linear ~~~ Tanh
    Tanh ~~~ Sigmoid
    InputLayer ~~~ DenseLayer
    MeanSquaredError ~~~ CrossEntropy
    Xavier ~~~ RandomUniform
```
