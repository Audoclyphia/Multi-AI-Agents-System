<!-- repo=repo://AbanobEssam19/Test_nn  variation=full_3types -->

```mermaid
classDiagram
    direction TB

    namespace core {
        class NeuralNetwork {
            +compile(NetworkConfig config) void
            +train(Tensor X_train, Tensor Y_train, TrainingConfig config) void
            +predict(Tensor X) Tensor
            +evaluate(Tensor X, Tensor Y) double
        }
        class Tensor {
            +data: double[][]
            +dot(Tensor other) Tensor
            +add(Tensor other) Tensor
            +transpose() Tensor
        }
    }

    namespace layers {
        class Layer {
            <<Interface>>
            +forward(Tensor input) Tensor
            +backward(Tensor grad) Tensor
            +updateParams(Optimizer optimizer, double learningRate) void
        }
        class DenseLayer {
            -weights: Tensor
            -bias: Tensor
            +DenseLayer(int inputSize, int outputSize, ActivationFunction activation, WeightInitializer initializer)
        }
        class InputLayer {
            +forward(Tensor input) Tensor
        }
    }

    namespace activations {
        class ActivationFunction {
            <<Interface>>
            +forward(Tensor input) Tensor
            +derivative(Tensor input) Tensor
        }
        class ReLU {
            <<Interface>>
            +forward(Tensor input) Tensor
            +derivative(Tensor input) Tensor
        }
        class Sigmoid {
            <<Interface>>
            +forward(Tensor input) Tensor
            +derivative(Tensor input) Tensor
        }
        class Tanh {
            <<Interface>>
            +forward(Tensor input) Tensor
            +derivative(Tensor input) Tensor
        }
        class Linear {
            <<Interface>>
            +forward(Tensor input) Tensor
            +derivative(Tensor input) Tensor
        }
    }

    namespace loss {
        class LossFunction {
            <<Interface>>
            +compute(Tensor predictions, Tensor targets) double
            +derivative(Tensor predictions, Tensor targets) Tensor
        }
        class MeanSquaredError {
            <<Interface>>
            +compute(Tensor predictions, Tensor targets) double
            +derivative(Tensor predictions, Tensor targets) Tensor
        }
        class CrossEntropy {
            <<Interface>>
            +compute(Tensor predictions, Tensor targets) double
            +derivative(Tensor predictions, Tensor targets) Tensor
        }
    }

    namespace optimizers {
        class Optimizer {
            <<Interface>>
            +update(Tensor weights, Tensor gradients, double learningRate) void
        }
        class GradientDescent {
            <<Interface>>
            +update(Tensor weights, Tensor gradients, double learningRate) void
        }
    }

    namespace initialization {
        class WeightInitializer {
            <<Interface>>
            +initialize(int rows, int cols) Tensor
        }
        class Xavier {
            <<Interface>>
            +initialize(int rows, int cols) Tensor
        }
        class RandomUniform {
            <<Interface>>
            +initialize(int rows, int cols) Tensor
        }
    }

    namespace config {
        class NetworkConfig {
            -layers: List~Layer~
            -lossFunction: LossFunction
            -optimizer: Optimizer
            -weightInitializer: WeightInitializer
        }
        class TrainingConfig {
            -epochs: int
            -batchSize: int
            -learningRate: double
            -useBias: boolean
        }
    }

    DenseLayer ..|> Layer
    InputLayer ..|> Layer
    ReLU ..|> ActivationFunction
    Sigmoid ..|> ActivationFunction
    Tanh ..|> ActivationFunction
    Linear ..|> ActivationFunction
    MeanSquaredError ..|> LossFunction
    CrossEntropy ..|> LossFunction
    GradientDescent ..|> Optimizer
    Xavier ..|> WeightInitializer
    RandomUniform ..|> WeightInitializer

    NeuralNetwork --> NetworkConfig : configures
    NeuralNetwork --> TrainingConfig : uses
    NeuralNetwork --> Layer : contains
    DenseLayer --> ActivationFunction : uses
    DenseLayer --> WeightInitializer : initializes with
    NetworkConfig --> Layer : contains
    NetworkConfig --> LossFunction : uses
    NetworkConfig --> Optimizer : uses
    NetworkConfig --> WeightInitializer : uses

    ReLU ~~~ Sigmoid
    Sigmoid ~~~ Tanh
    Tanh ~~~ Linear
    MeanSquaredError ~~~ CrossEntropy
    Xavier ~~~ RandomUniform
```
