<!-- repo=repo://AbanobEssam19/Test_nn  variation=full_3types -->

```mermaid
classDiagram
    direction TB

    namespace activations {
        class ActivationFunction {
            <<Interface>>
            +forward(Tensor) Tensor
            +derivative(Tensor) Tensor
        }
        class ReLU {
            +forward(Tensor) Tensor
            +derivative(Tensor) Tensor
        }
        class Linear {
            +forward(Tensor) Tensor
            +derivative(Tensor) Tensor
        }
        class Sigmoid {
            +forward(Tensor) Tensor
            +derivative(Tensor) Tensor
        }
        class Tanh {
            +forward(Tensor) Tensor
            +derivative(Tensor) Tensor
        }
    }

    namespace layers {
        class Layer {
            <<Interface>>
            +forward(Tensor) Tensor
            +backward(Tensor, Tensor) Tensor
            +updateParameters(Optimizer) void
        }
        class DenseLayer {
            +DenseLayer(int, int, ActivationFunction)
            +forward(Tensor) Tensor
            +backward(Tensor, Tensor) Tensor
            +updateParameters(Optimizer) void
        }
        class InputLayer {
            +InputLayer(int)
            +forward(Tensor) Tensor
            +backward(Tensor, Tensor) Tensor
            +updateParameters(Optimizer) void
        }
    }

    namespace loss {
        class LossFunction {
            <<Interface>>
            +compute(Tensor, Tensor) double
        }
        class MeanSquaredError {
            +compute(Tensor, Tensor) double
        }
        class CrossEntropy {
            +compute(Tensor, Tensor) double
        }
    }

    namespace initialization {
        class WeightInitializer {
            <<Interface>>
            +initialize(int, int) Tensor
        }
        class Xavier {
            +initialize(int, int) Tensor
        }
        class RandomUniform {
            +initialize(int, int) Tensor
        }
    }

    namespace optimizers {
        class Optimizer {
            <<Interface>>
            +update(Tensor, Tensor) void
        }
        class GradientDescent {
            +GradientDescent(double)
            +update(Tensor, Tensor) void
        }
    }

    namespace core {
        class NeuralNetwork {
            +NeuralNetwork(NetworkConfig)
            +compile() void
            +train(Tensor, Tensor, TrainingConfig) void
            +predict(Tensor) Tensor
        }
        class Tensor {
            +Tensor(double[][])
            +dot(Tensor) Tensor
            +add(Tensor) Tensor
            +subtract(Tensor) Tensor
            +multiply(Tensor) Tensor
            +transpose() Tensor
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

    ActivationFunction <|.. ReLU
    ActivationFunction <|.. Linear
    ActivationFunction <|.. Sigmoid
    ActivationFunction <|.. Tanh
    Layer <|.. DenseLayer
    Layer <|.. InputLayer
    LossFunction <|.. MeanSquaredError
    LossFunction <|.. CrossEntropy
    WeightInitializer <|.. Xavier
    WeightInitializer <|.. RandomUniform
    Optimizer <|.. GradientDescent

    NeuralNetwork "1" --> "1" NetworkConfig
    NeuralNetwork "1" --> "1" TrainingConfig
    NeuralNetwork ..> Tensor : uses
    DenseLayer "1" --> "1" ActivationFunction
    DenseLayer "1" --> "1" WeightInitializer
    DenseLayer "1" --> "1" Optimizer
    NetworkConfig "1" *-- "1..*" Layer
    NetworkConfig "1" --> "1" LossFunction
    NetworkConfig "1" --> "1" Optimizer
    NetworkConfig "1" --> "1" WeightInitializer
```
