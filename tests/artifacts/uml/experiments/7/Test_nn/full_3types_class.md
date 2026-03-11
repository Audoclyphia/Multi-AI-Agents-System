<!-- repo=repo://AbanobEssam19/Test_nn  variation=full_3types -->

```mermaid
classDiagram
    direction TB

    %% Neural Network Core Component
    namespace nn_core {
        class NeuralNetwork {
            +compile(NetworkConfig config)
            +train(Tensor input, Tensor target)
            +predict(Tensor input): Tensor
            +evaluate(Tensor input, Tensor target): double
        }
        class Tensor {
            +getRows(): int
            +getCols(): int
            +get(i: int, j: int): double
        }
    }

    %% Configuration
    namespace nn_config {
        class NetworkConfig {
            +getLayers(): List~Layer~
            +getLossFunction(): LossFunction
            +getOptimizer(): Optimizer
            +getWeightInitializer(): WeightInitializer
        }
        class TrainingConfig {
            +getEpochs(): int
            +getLearningRate(): double
            +getBatchSize(): int
            +isUseBias(): boolean
        }
    }

    %% Layers
    namespace nn_layers {
        class Layer {
            <<Interface>>
            +forward(Tensor input): Tensor
            +backward(Tensor outputGradient): Tensor
            +updateParameters(Optimizer optimizer)
        }
        class DenseLayer {
            +forward(Tensor input): Tensor
            +backward(Tensor outputGradient): Tensor
            +updateParameters(Optimizer optimizer)
            +getOutputSize(): int
        }
        class InputLayer {
            +forward(Tensor input): Tensor
            +backward(Tensor outputGradient): Tensor
        }
    }

    %% Activations
    namespace nn_activations {
        class ActivationFunction {
            <<Interface>>
            +forward(double x): double
            +derivative(double x): double
        }
        class ReLU {
            <<Interface>>
        }
        class Sigmoid {
            <<Interface>>
        }
        class Tanh {
            <<Interface>>
        }
        class Linear {
            <<Interface>>
        }
    }

    %% Initialization
    namespace nn_initialization {
        class WeightInitializer {
            <<Interface>>
            +initialize(rows: int, cols: int): Tensor
        }
        class Xavier {
            <<Interface>>
        }
        class RandomUniform {
            <<Interface>>
        }
    }

    %% Loss Functions
    namespace nn_loss {
        class LossFunction {
            <<Interface>>
            +computeError(Tensor predicted, Tensor target): double
        }
        class MeanSquaredError {
            <<Interface>>
        }
        class CrossEntropy {
            <<Interface>>
        }
    }

    %% Optimizers
    namespace nn_optimizers {
        class Optimizer {
            <<Interface>>
            +update(weights: Tensor, gradients: Tensor): Tensor
        }
        class GradientDescent {
            <<Interface>>
        }
    }

    %% Exceptions
    namespace nn_exceptions {
        class TrainingException {
            <<Interface>>
        }
        class DimensionMismatchException {
            <<Interface>>
        }
        class InvalidConfigurationException {
            <<Interface>>
        }
    }

    %% Egypt Housing Use Case - Dataset
    namespace usecases_EgyptHousingPricesPrediction_Dataset {
        class ColumnType {
            <<Enumeration>>
            NUMERIC
            CATEGORICAL
        }
        class DataRow {
            +DataRow(List~Object~ values)
            +get(int index): Object
        }
        class RawDataset {
            +RawDataset(List~String~ headers, List~ColumnType~ schema, List~DataRow~ rows)
        }
        class DataLoader {
            +load(String path, List~ColumnType~ schema): RawDataset
        }
    }

    %% Egypt Housing Use Case - Preprocessing
    namespace usecases_EgyptHousingPricesPrediction_Preprocessing {
        class Preprocessor {
            +preprocess(RawDataset): ProcessedDataset
        }
        class ProcessedDataset {
            +getFeatures(): Tensor
            +getLabels(): Tensor
            +getSplit(): Split
        }
        class Split {
            +getTrainingData(): ProcessedDataset
            +getTestData(): ProcessedDataset
        }
        class PreprocessingState {
            +getCurrentStep(): String
            +isCompleted(): boolean
        }
    }

    %% Relationships - Inheritance & Implementation
    NeuralNetwork --> NetworkConfig : uses
    NeuralNetwork --> TrainingConfig : uses
    NeuralNetwork --> Tensor : uses

    DenseLayer ..|> Layer
    InputLayer ..|> Layer

    ReLU ..|> ActivationFunction
    Sigmoid ..|> ActivationFunction
    Tanh ..|> ActivationFunction
    Linear ..|> ActivationFunction

    Xavier ..|> WeightInitializer
    RandomUniform ..|> WeightInitializer

    MeanSquaredError ..|> LossFunction
    CrossEntropy ..|> LossFunction

    GradientDescent ..|> Optimizer

    TrainingException <|-- DimensionMismatchException
    TrainingException <|-- InvalidConfigurationException

    DenseLayer --> ActivationFunction : uses
    DenseLayer --> WeightInitializer : uses
    DenseLayer --> Optimizer : uses
    DenseLayer --> Tensor : uses

    NetworkConfig --> Layer : contains
    NetworkConfig --> LossFunction : uses
    NetworkConfig --> Optimizer : uses
    NetworkConfig --> WeightInitializer : uses

    DataLoader --> RawDataset : produces
    DataLoader --> DataRow : uses
    DataLoader --> ColumnType : uses

    Preprocessor --> RawDataset : consumes
    Preprocessor --> ProcessedDataset : produces
    Preprocessor --> PreprocessingState : manages

    ProcessedDataset --> Tensor : contains
    ProcessedDataset --> Split : stores
```
