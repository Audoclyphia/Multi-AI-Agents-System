<!-- repo=repo://AbanobEssam19/Test_nn  variation=class_focused -->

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
            +forward(input: double): double
            +derivative(input: double): double
        }
        class Linear {
            +forward(input: double): double
            +derivative(input: double): double
        }
        class Tanh {
            +forward(input: double): double
            +derivative(input: double): double
        }
        class Sigmoid {
            +forward(input: double): double
            +derivative(input: double): double
        }
    }

    namespace layers {
        class Layer {
            <<Interface>>
        }
        class DenseLayer {
        }
        class InputLayer {
        }
    }

    namespace loss {
        class LossFunction {
            <<Interface>>
        }
        class MeanSquaredError {
        }
        class CrossEntropy {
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

    namespace optimizers {
        class Optimizer {
            <<Interface>>
        }
        class GradientDescent {
        }
    }

    namespace core {
        class NeuralNetwork {
        }
        class Tensor {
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

    Xavier ..|> WeightInitializer
    RandomUniform ..|> WeightInitializer

    GradientDescent ..|> Optimizer

    ReLU ~~~ Linear
    Linear ~~~ Tanh
    Tanh ~~~ Sigmoid
    DenseLayer ~~~ InputLayer
    MeanSquaredError ~~~ CrossEntropy
    Xavier ~~~ RandomUniform
```
