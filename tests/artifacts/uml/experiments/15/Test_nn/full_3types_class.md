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
            +updateParameters(optimizer: Optimizer, learningRate: double)
        }
        class DenseLayer {
            +forward(input: Tensor) Tensor
            +backward(gradient: Tensor) Tensor
            +updateParameters(optimizer: Optimizer, learningRate: double)
        }
        class InputLayer {
            +forward(input: Tensor) Tensor
            +backward(gradient: Tensor) Tensor
            +updateParameters(optimizer: Optimizer, learningRate: double)
        }
    }

    namespace loss {
        class LossFunction {
            <<Interface>>
            +compute(predicted: Tensor, target: Tensor) double
            +gradient(predicted: Tensor, target: Tensor) Tensor
        }
        class MeanSquaredError {
            +compute(predicted: Tensor, target: Tensor) double
            +gradient(predicted: Tensor, target: Tensor) Tensor
        }
        class CrossEntropy {
            +compute(predicted: Tensor, target: Tensor) double
            +gradient(predicted: Tensor, target: Tensor) Tensor
        }
    }

    namespace initialization {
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

    namespace optimizers {
        class Optimizer {
            <<Interface>>
            +update(weights: Tensor, gradients: Tensor)
        }
        class GradientDescent {
            +update(weights: Tensor, gradients: Tensor)
        }
    }

    namespace core {
        class NeuralNetwork {
            -layers: List~Layer~
            -lossFunction: LossFunction
            -optimizer: Optimizer
            +train(features: Tensor, labels: Tensor, config: TrainingConfig)
            +predict(features: Tensor) Tensor
            +evaluate(features: Tensor, labels: Tensor) double
        }
        class Tensor {
            +data: double[][]
            +rows: int
            +cols: int
            +dot(other: Tensor) Tensor
            +add(other: Tensor) Tensor
            +multiply(scalar: double) Tensor
            +transpose() Tensor
        }
    }

    namespace config {
        class NetworkConfig {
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

    ReLU ..|> ActivationFunction
    Sigmoid ..|> ActivationFunction
    Tanh ..|> ActivationFunction
    Linear ..|> ActivationFunction

    DenseLayer ..|> Layer
    InputLayer ..|> Layer

    MeanSquaredError ..|> LossFunction
    CrossEntropy ..|> LossFunction

    Xavier ..|> WeightInitializer
    RandomUniform ..|> WeightInitializer

    GradientDescent ..|> Optimizer

    NeuralNetwork "1" o-- "1..*" Layer : contains
    NeuralNetwork "1" --> "1" LossFunction : uses
    NeuralNetwork "1" --> "1" Optimizer : uses
    NeuralNetwork "1" ..> "1" TrainingConfig : uses for training

    DenseLayer "1" --> "1" WeightInitializer : uses for initialization
    DenseLayer "1" --> "1" ActivationFunction : applies

    NetworkConfig "1" --> "1" LossFunction : specifies
    NetworkConfig "1" --> "1" Optimizer : specifies
    NetworkConfig "1" --> "1" WeightInitializer : specifies
```
