<!-- repo=repo://AbanobEssam19/Test_nn  variation=full_3types -->

```mermaid
classDiagram
    direction TB

    %% Core Neural Network Components
    namespace nn_core {
        class NeuralNetwork {
            +compile()
        }
        class Tensor
    }

    %% Configuration
    namespace nn_config {
        class NetworkConfig
        class TrainingConfig
    }

    %% Layers
    namespace nn_layers {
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
            +forward(input: Tensor): Tensor
            +backward(gradOutput: Tensor): Tensor
            +updateParameters(optimizer: Optimizer): void
        }
        class InputLayer
    }

    %% Activations
    namespace nn_activations {
        class ActivationFunction {
            <<Interface>>
            +forward(x: double): double
            +derivative(x: double): double
        }
        class ReLU
        class Linear
        class Tanh
        class Sigmoid
    }

    %% Loss Functions
    namespace nn_loss {
        class LossFunction {
            <<Interface>>
            +computeError(predicted: Tensor, target: Tensor): double
            +computeGradient(predicted: Tensor, target: Tensor): Tensor
        }
        class MeanSquaredError
        class CrossEntropy
    }

    %% Optimizers
    namespace nn_optimizers {
        class Optimizer {
            <<Interface>>
            +update(parameter: Tensor, gradient: Tensor): Tensor
        }
        class GradientDescent
    }

    %% Initialization
    namespace nn_initialization {
        class WeightInitializer {
            <<Interface>>
            +initialize(rows: int, cols: int): Tensor
        }
        class RandomUniform
        class Xavier
    }

    %% Exceptions
    namespace nn_exceptions {
        class TrainingException
        class DimensionMismatchException
        class InvalidConfigurationException
    }

    %% Usecase: Egypt Housing Prices
    namespace usecases_EgyptHousing {
        class DataRow
        class ColumnType {
            <<Enumeration>>
            NUMERIC
            CATEGORICAL
        }
        class RawDataset
        class DataLoader {
            +load(path: String, schema: List~ColumnType~): RawDataset
        }
        class Preprocessor
        class ProcessedDataset
        class Split
    }

    %% Relationships
    NeuralNetwork --> NetworkConfig : uses
    NeuralNetwork --> TrainingConfig : uses
    NetworkConfig --> Layer : contains "1..*"
    NetworkConfig --> LossFunction : uses
    NetworkConfig --> Optimizer : uses
    NetworkConfig --> WeightInitializer : uses

    DenseLayer ..|> Layer
    InputLayer ..|> Layer

    DenseLayer --> ActivationFunction : uses
    DenseLayer --> Tensor : uses for weights, biases, etc.

    ReLU ..|> ActivationFunction
    Linear ..|> ActivationFunction
    Tanh ..|> ActivationFunction
    Sigmoid ..|> ActivationFunction

    MeanSquaredError ..|> LossFunction
    CrossEntropy ..|> LossFunction

    GradientDescent ..|> Optimizer

    RandomUniform ..|> WeightInitializer
    Xavier ..|> WeightInitializer

    DataLoader --> RawDataset : returns
    DataLoader --> DataRow : creates
    RawDataset --> DataRow : contains "0..*"
    RawDataset --> ColumnType : uses schema

    Preprocessor --> ProcessedDataset : produces
    Preprocessor --> Split : uses
    ProcessedDataset --> Tensor : stores features/labels
```
