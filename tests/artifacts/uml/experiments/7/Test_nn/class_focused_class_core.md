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
        class DenseLayer {
            +forward(input: Tensor): Tensor
            +backward(gradOutput: Tensor): Tensor
            +updateParameters(optimizer: Optimizer): void
            +getInputData(): Tensor
            +getOutputData(): Tensor
            +getOutputSize(): int
            +build(inputSize: int): void
        }
        class InputLayer {
            +forward(input: Tensor): Tensor
            +backward(gradOutput: Tensor): Tensor
            +updateParameters(optimizer: Optimizer): void
            +getInputData(): Tensor
            +getOutputData(): Tensor
            +getOutputSize(): int
            +build(inputSize: int): void
        }
    }

    namespace core {
        class NeuralNetwork {
            -networkConfig: NetworkConfig
            -trainingConfig: TrainingConfig
            +compile(): void
            +train(data: Tensor, labels: Tensor): void
            +predict(input: Tensor): Tensor
        }
        class Tensor {
            -data: double[][]
            -rows: int
            -cols: int
            +getData(): double[][]
            +getRows(): int
            +getCols(): int
            +multiply(other: Tensor): Tensor
            +add(other: Tensor): Tensor
            +subtract(other: Tensor): Tensor
            +transpose(): Tensor
        }
    }

    namespace config {
        class NetworkConfig {
            -layers: List~Layer~
            -lossFunction: LossFunction
            -optimizer: Optimizer
            -weightInitializer: WeightInitializer
            +getLayers(): List~Layer~
            +getLossFunction(): LossFunction
            +getOptimizer(): Optimizer
            +getWeightInitializer(): WeightInitializer
        }
        class TrainingConfig {
            -epochs: int
            -batchSize: int
            -learningRate: double
            -useBias: boolean
            +getEpochs(): int
            +getBatchSize(): int
            +getLearningRate(): double
            +getUseBias(): boolean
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
            +update(weights: Tensor, gradients: Tensor): Tensor
        }
        class GradientDescent {
            +update(weights: Tensor, gradients: Tensor): Tensor
        }
    }

    namespace initialization {
        class WeightInitializer {
            <<Interface>>
            +initialize(rows: int, cols: int): Tensor
        }
        class RandomUniform {
            +initialize(rows: int, cols: int): Tensor
        }
        class Xavier {
            +initialize(rows: int, cols: int): Tensor
        }
    }

    namespace exceptions {
        class TrainingException {
            +TrainingException(message: String)
        }
        class InvalidConfigurationException {
            +InvalidConfigurationException(message: String)
        }
        class DimensionMismatchException {
            +DimensionMismatchException(message: String)
        }
    }

    namespace Dataset {
        class DataRow {
            -values: List~String~
            +getValues(): List~String~
            +getValue(index: int): String
        }
        class RawDataset {
            -rows: List~DataRow~
            -header: List~String~
            +getRows(): List~DataRow~
            +getHeader(): List~String~
        }
        class ColumnType {
            <<Enumeration>>
            NUMERIC
            CATEGORICAL
        }
        class DataLoader {
            +load(filePath: String): RawDataset
        }
    }

    namespace Preprocessing {
        class Preprocessor {
            +preprocess(dataset: RawDataset, columnTypes: Map~String,ColumnType~): ProcessedDataset
        }
        class Split {
            +split(dataset: ProcessedDataset, trainRatio: double): Map~String,ProcessedDataset~
        }
        class PreprocessingState {
            -normalizationParams: Map~String,Map~String,Double~~
            +getNormalizationParams(): Map~String,Map~String,Double~~
        }
        class ProcessedDataset {
            -features: Tensor
            -labels: Tensor
            -state: PreprocessingState
            +getFeatures(): Tensor
            +getLabels(): Tensor
            +getState(): PreprocessingState
        }
    }

    namespace usecases {
        class EgyptHousingPricesPrediction_Main {
            +main(args: String[]): void
        }
    }

    ReLU ..|> ActivationFunction
    Linear ..|> ActivationFunction
    Tanh ..|> ActivationFunction
    Sigmoid ..|> ActivationFunction

    DenseLayer ..|> Layer
    InputLayer ..|> Layer

    RandomUniform ..|> WeightInitializer
    Xavier ..|> WeightInitializer

    MeanSquaredError ..|> LossFunction
    CrossEntropy ..|> LossFunction

    GradientDescent ..|> Optimizer

    NeuralNetwork --> NetworkConfig
    NeuralNetwork --> TrainingConfig
    NetworkConfig --> Layer : contains
    NetworkConfig --> LossFunction
    NetworkConfig --> Optimizer
    NetworkConfig --> WeightInitializer

    DataLoader --> RawDataset
    RawDataset --> DataRow
    Preprocessor --> ProcessedDataset
    Preprocessor --> PreprocessingState
    Split --> ProcessedDataset
    ProcessedDataset --> Tensor
    EgyptHousingPricesPrediction_Main --> NeuralNetwork
    EgyptHousingPricesPrediction_Main --> DataLoader
    EgyptHousingPricesPrediction_Main --> Preprocessor
    EgyptHousingPricesPrediction_Main --> Split
```
