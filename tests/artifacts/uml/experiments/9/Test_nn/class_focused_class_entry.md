<!-- repo=repo://AbanobEssam19/Test_nn  variation=class_focused -->

```mermaid
classDiagram
direction TB

namespace activations {
    class ActivationFunction {
        <<Interface>>
        +forward(double x) double
        +derivative(double x) double
    }
    class ReLU {
        
    }
    class Sigmoid {
        
    }
    class Tanh {
        
    }
    class Linear {
        
    }
}

namespace layers {
    class Layer {
        <<Interface>>
        +forward(Tensor input) Tensor
        +backward(Tensor gradOutput) Tensor
        +updateParameters(Optimizer optimizer) void
        +getInputData() Tensor
        +getOutputData() Tensor
        +getOutputSize() int
        +build(int inputSize) void
    }
    class DenseLayer {
        -Tensor input
        -Tensor output
        -int inputSize
        -int outputSize
        -Tensor weights
        -Tensor biases
        -Tensor weightGradients
        -Tensor biasGradients
        -Tensor z
        -ActivationFunction activationFunction
    }
    class InputLayer {
        -Tensor input
        -int inputSize
    }
}

namespace loss {
    class LossFunction {
        <<Interface>>
        +computeError(Tensor predicted, Tensor target) double
    }
    class MeanSquaredError {
        
    }
    class CrossEntropy {
        
    }
}

namespace optimizers {
    class Optimizer {
        <<Interface>>
        +update(Tensor params, Tensor grads) Tensor
    }
    class GradientDescent {
        -double learningRate
    }
}

namespace core {
    class NeuralNetwork {
        -List~Layer~ layers
        -LossFunction lossFunction
        -Optimizer optimizer
        +train(Tensor[] inputs, Tensor[] targets, int epochs) void
        +predict(Tensor input) Tensor
    }
    class Tensor {
        -double[][] data
        -int rows
        -int cols
        +add(Tensor other) Tensor
        +multiply(Tensor other) Tensor
        +transpose() Tensor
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

GradientDescent ..|> Optimizer

NeuralNetwork "1" *-- "*" Layer : contains
NeuralNetwork --> LossFunction : uses
NeuralNetwork --> Optimizer : uses
DenseLayer --> ActivationFunction : uses
DenseLayer ..> Optimizer : updates via

ReLU ~~~ Sigmoid
Sigmoid ~~~ Tanh
Tanh ~~~ Linear

MeanSquaredError ~~~ CrossEntropy

DenseLayer ~~~ InputLayer
```
