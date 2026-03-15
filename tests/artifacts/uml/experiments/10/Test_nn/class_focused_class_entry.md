<!-- repo=repo://AbanobEssam19/Test_nn  variation=class_focused -->

```mermaid
classDiagram
direction TB

namespace activations {
    class ActivationFunction {
        <<Interface>>
        +forward(input: double) double
        +derivative(input: double) double
    }
    class Linear {
        +Linear()
        +forward(input: double) double
        +derivative(input: double) double
    }
    class ReLU {
        +ReLU()
        +forward(input: double) double
        +derivative(input: double) double
    }
    class Sigmoid {
        +Sigmoid()
        +forward(input: double) double
        +derivative(input: double) double
    }
    class Tanh {
        +Tanh()
        +forward(input: double) double
        +derivative(input: double) double
    }
}

namespace core {
    class NeuralNetwork {
        +compile(config: NetworkConfig)
        +train(features: Tensor, labels: Tensor, config: TrainingConfig)
        +predict(features: Tensor) Tensor
        +evaluate(features: Tensor, labels: Tensor) double
    }
    class Tensor {
        +dot(other: Tensor) Tensor
        +add(other: Tensor) Tensor
        +subtract(other: Tensor) Tensor
        +multiply(other: Tensor) Tensor
        +transpose() Tensor
    }
}

namespace layers {
    class Layer {
        <<Interface>>
        +forward(input: Tensor) Tensor
        +backward(gradient: Tensor) Tensor
        +updateParameters(optimizer: Optimizer)
    }
    class DenseLayer {
        +DenseLayer(inputSize: int, outputSize: int, activation: ActivationFunction, initializer: WeightInitializer)
        +forward(input: Tensor) Tensor
        +backward(gradient: Tensor) Tensor
        +updateParameters(optimizer: Optimizer)
    }
    class InputLayer {
        +InputLayer()
        +forward(input: Tensor) Tensor
        +backward(gradient: Tensor) Tensor
        +updateParameters(optimizer: Optimizer)
    }
}

namespace config {
    class NetworkConfig {
        +layers: List~Layer~
        +lossFunction: LossFunction
        +optimizer: Optimizer
        +weightInitializer: WeightInitializer
    }
    class TrainingConfig {
        +epochs: int
        +batchSize: int
        +learningRate: double
        +useBias: boolean
    }
}

namespace initialization {
    class WeightInitializer {
        <<Interface>>
        +initialize(rows: int, cols: int) double[][]
    }
    class Xavier {
        +Xavier()
        +initialize(rows: int, cols: int) double[][]
    }
    class RandomUniform {
        +RandomUniform()
        +initialize(rows: int, cols: int) double[][]
    }
}

namespace loss {
    class LossFunction {
        <<Interface>>
        +compute(predicted: Tensor, target: Tensor) double
        +gradient(predicted: Tensor, target: Tensor) Tensor
    }
    class MeanSquaredError {
        +MeanSquaredError()
        +compute(predicted: Tensor, target: Tensor) double
        +gradient(predicted: Tensor, target: Tensor) Tensor
    }
    class CrossEntropy {
        +CrossEntropy()
        +compute(predicted: Tensor, target: Tensor) double
        +gradient(predicted: Tensor, target: Tensor) Tensor
    }
}

namespace optimizers {
    class Optimizer {
        <<Interface>>
        +update(weights: double[][], gradients: double[][])
    }
    class GradientDescent {
        +GradientDescent(learningRate: double)
        +update(weights: double[][], gradients: double[][])
    }
}

namespace exceptions {
    class TrainingException {
        +TrainingException(message: String)
    }
    class DimensionMismatchException {
        +DimensionMismatchException(message: String)
    }
    class InvalidConfigurationException {
        +InvalidConfigurationException(message: String)
    }
}

ActivationFunction <|.. Linear
ActivationFunction <|.. ReLU
ActivationFunction <|.. Sigmoid
ActivationFunction <|.. Tanh
Layer <|.. DenseLayer
Layer <|.. InputLayer
WeightInitializer <|.. Xavier
WeightInitializer <|.. RandomUniform
LossFunction <|.. MeanSquaredError
LossFunction <|.. CrossEntropy
Optimizer <|.. GradientDescent

NeuralNetwork --> NetworkConfig : configures
NeuralNetwork --> TrainingConfig : trains with
DenseLayer --> ActivationFunction : uses
DenseLayer --> WeightInitializer : initializes with
NetworkConfig --> Layer : contains
NetworkConfig --> LossFunction : uses
NetworkConfig --> Optimizer : uses
NetworkConfig --> WeightInitializer : uses
NeuralNetwork --> Layer : contains
NeuralNetwork --> Optimizer : uses
NeuralNetwork --> LossFunction : uses

Linear ~~~ ReLU
ReLU ~~~ Sigmoid
Sigmoid ~~~ Tanh
DenseLayer ~~~ InputLayer
Xavier ~~~ RandomUniform
MeanSquaredError ~~~ CrossEntropy
```
