<!-- repo=repo://AbanobEssam19/Test_nn  variation=class_focused -->

```mermaid
classDiagram
    direction TB

    namespace fcai_sclibrary_nn_config {
        class NetworkConfig {
            <<Class>>
            +compile(): NeuralNetwork
        }
        class TrainingConfig {
            <<Class>>
            +getLearningRate(): double
            +getEpochs(): int
            +getBatchSize(): int
        }
    }

    namespace fcai_sclibrary_nn_core {
        class NeuralNetwork {
            <<Class>>
            +compile(config: NetworkConfig): void
            +train(input: Tensor, target: Tensor): void
            +predict(input: Tensor): Tensor
            +evaluate(input: Tensor, target: Tensor): double
        }
        class Tensor {
            <<Class>>
            +getData(): double[][]
            +getShape(): int[]
        }
    }

    namespace fcai_sclibrary_nn_layers {
        class Layer {
            <<Interface>>
            +forward(input: Tensor): Tensor
            +backward(outputGradient: Tensor): Tensor
            +updateParameters(optimizer: Optimizer): void
        }
        class DenseLayer {
            <<Class>>
            +forward(input: Tensor): Tensor
            +backward(outputGradient: Tensor): Tensor
            +updateParameters(optimizer: Optimizer): void
        }
        class InputLayer {
            <<Class>>
            +forward(input: Tensor): Tensor
        }
    }

    namespace fcai_sclibrary_nn_activations {
        class ActivationFunction {
            <<Interface>>
            +forward(x: double): double
            +derivative(x: double): double
        }
        class ReLU {
            <<Class>>
            +forward(x: double): double
            +derivative(x: double): double
        }
        class Linear {
            <<Class>>
            +forward(x: double): double
            +derivative(x: double): double
        }
        class Tanh {
            <<Class>>
            +forward(x: double): double
            +derivative(x: double): double
        }
        class Sigmoid {
            <<Class>>
            +forward(x: double): double
            +derivative(x: double): double
        }
    }

    namespace fcai_sclibrary_nn_loss {
        class LossFunction {
            <<Interface>>
            +computeError(predicted: Tensor, target: Tensor): double
            +computeGradient(predicted: Tensor, target: Tensor): Tensor
        }
        class MeanSquaredError {
            <<Class>>
            +computeError(predicted: Tensor, target: Tensor): double
            +computeGradient(predicted: Tensor, target: Tensor): Tensor
        }
        class CrossEntropy {
            <<Class>>
            +computeError(predicted: Tensor, target: Tensor): double
            +computeGradient(predicted: Tensor, target: Tensor): Tensor
        }
    }

    namespace fcai_sclibrary_nn_optimizers {
        class Optimizer {
            <<Interface>>
            +update(weightGradient: Tensor, biasGradient: Tensor): void
        }
        class GradientDescent {
            <<Class>>
            +update(weightGradient: Tensor, biasGradient: Tensor): void
        }
    }

    namespace fcai_sclibrary_nn_initialization {
        class WeightInitializer {
            <<Interface>>
            +initialize(rows: int, cols: int): Tensor
        }
        class Xavier {
            <<Class>>
            +initialize(rows: int, cols: int): Tensor
        }
        class RandomUniform {
            <<Class>>
            +initialize(rows: int, cols: int): Tensor
        }
    }

    namespace fcai_sclibrary_usecases_EgyptHousingPricesPrediction_Dataset {
        class DataLoader {
            <<Class>>
            +load(path: String, schema: List~ColumnType~): RawDataset
        }
        class RawDataset {
            <<Class>>
            +getRows(): List~DataRow~
        }
        class DataRow {
            <<Class>>
            +get(index: int): Object
        }
        class ColumnType {
            <<Enumeration>>
            NUMERIC
            CATEGORICAL
        }
    }

    namespace fcai_sclibrary_usecases_EgyptHousingPricesPrediction_Preprocessing {
        class Preprocessor {
            <<Class>>
            +process(dataset: RawDataset): ProcessedDataset
        }
        class ProcessedDataset {
            <<Class>>
            +getFeatures(): Tensor
            +getLabels(): Tensor
            +getState(): PreprocessingState
        }
        class PreprocessingState {
            <<Class>>
            +getMin(): double
            +getMax(): double
        }
        class Split {
            <<Class>>
            +trainTestSplit(data: ProcessedDataset, ratio: double): Map~String, ProcessedDataset~
        }
    }

    namespace fcai_sclibrary_usecases_EgyptHousingPricesPrediction {
        class Main {
            <<Class>>
            +main(args: String[]): void
        }
    }

    %% Inheritance and Implementation Relationships
    DenseLayer --|> Layer
    InputLayer --|> Layer
    ReLU --|> ActivationFunction
    Linear --|> ActivationFunction
    Tanh --|> ActivationFunction
    Sigmoid --|> ActivationFunction
    MeanSquaredError --|> LossFunction
    CrossEntropy --|> LossFunction
    GradientDescent --|> Optimizer
    Xavier --|> WeightInitializer
    RandomUniform --|> WeightInitializer

    %% Core dependencies
    NetworkConfig --> Layer : contains
    NetworkConfig --> LossFunction : uses
    NetworkConfig --> Optimizer : uses
    NetworkConfig --> WeightInitializer : uses
    NeuralNetwork --> TrainingConfig : uses
    NeuralNetwork --> Tensor : uses
    DenseLayer --> ActivationFunction : uses
    DenseLayer --> WeightInitializer : uses
    NeuralNetwork --> LossFunction : uses
    NeuralNetwork --> Optimizer : uses
    Main --> DataLoader : uses
    Main --> Preprocessor : uses
    Main --> Split : uses
    Main --> NeuralNetwork : uses
    Preprocessor --> ProcessedDataset
    Preprocessor --> PreprocessingState
    Split --> ProcessedDataset
    DataLoader --> RawDataset
    RawDataset --> DataRow
    DataLoader --> ColumnType
```
