<!-- repo=repo://AbanobEssam19/Test_nn  variation=class_focused -->

```mermaid
classDiagram
    direction TB

    namespace fcai_sclibrary_nn_core {
        class NeuralNetwork {
            <<Class>>
            +compile(NetworkConfig config): void
            +train(Tensor input, Tensor target): void
            +predict(Tensor input): Tensor
            +evaluate(Tensor input, Tensor target): double
        }
        class Tensor {
            <<Class>>
            +getRows(): int
            +getCols(): int
            +get(i, j): double
        }
    }

    namespace fcai_sclibrary_nn_config {
        class NetworkConfig {
            <<Class>>
            +layers: List~Layer~
            +lossFunction: LossFunction
            +optimizer: Optimizer
            +initializer: WeightInitializer
        }
        class TrainingConfig {
            <<Class>>
            +epochs: int
            +batchSize: int
            +learningRate: double
            +useBias: boolean
        }
    }

    namespace fcai_sclibrary_nn_layers {
        class Layer {
            <<Interface>>
            +forward(Tensor input): Tensor
            +backward(Tensor gradOutput): Tensor
            +updateParameters(Optimizer optimizer): void
        }
        class DenseLayer {
            <<Class>>
            +forward(Tensor input): Tensor
            +backward(Tensor gradOutput): Tensor
            +updateParameters(Optimizer optimizer): void
            +getOutputSize(): int
        }
        class InputLayer {
            <<Class>>
            +forward(Tensor input): Tensor
            +backward(Tensor gradOutput): Tensor
        }
    }

    namespace fcai_sclibrary_nn_activations {
        class ActivationFunction {
            <<Interface>>
            +forward(double x): double
            +derivative(double x): double
        }
        class ReLU {
            <<Class>>
            +forward(double x): double
            +derivative(double x): double
        }
        class Sigmoid {
            <<Class>>
            +forward(double x): double
            +derivative(double x): double
        }
        class Tanh {
            <<Class>>
            +forward(double x): double
            +derivative(double x): double
        }
        class Linear {
            <<Class>>
            +forward(double x): double
            +derivative(double x): double
        }
    }

    namespace fcai_sclibrary_nn_loss {
        class LossFunction {
            <<Interface>>
            +computeError(Tensor predicted, Tensor target): double
        }
        class MeanSquaredError {
            <<Class>>
            +computeError(Tensor predicted, Tensor target): double
        }
        class CrossEntropy {
            <<Class>>
            +computeError(Tensor predicted, Tensor target): double
        }
    }

    namespace fcai_sclibrary_nn_optimizers {
        class Optimizer {
            <<Interface>>
            +update(Tensor weights, Tensor gradients): void
            +update(Tensor biases, Tensor gradients): void
        }
        class GradientDescent {
            <<Class>>
            +update(Tensor weights, Tensor gradients): void
            +update(Tensor biases, Tensor gradients): void
        }
    }

    namespace fcai_sclibrary_nn_initialization {
        class WeightInitializer {
            <<Interface>>
            +initializeWeights(int rows, int cols): Tensor
        }
        class Xavier {
            <<Class>>
            +initializeWeights(int rows, int cols): Tensor
        }
        class RandomUniform {
            <<Class>>
            +initializeWeights(int rows, int cols): Tensor
        }
    }

    namespace fcai_sclibrary_usecases_EgyptHousingPricesPrediction {
        class Main {
            <<Class>>
            +main(String[] args): void
        }
        class DataLoader {
            <<Class>>
            +load(String path, List~ColumnType~ schema): RawDataset
        }
        class RawDataset {
            <<Class>>
            +getHeaders(): List~String~
            +getSchema(): List~ColumnType~
            +getRows(): List~DataRow~
        }
        class DataRow {
            <<Class>>
            +get(int index): Object
        }
        class ColumnType {
            <<Enumeration>>
            NUMERIC
            CATEGORICAL
        }
        class Preprocessor {
            <<Class>>
            +process(RawDataset dataset): ProcessedDataset
        }
        class ProcessedDataset {
            <<Class>>
            +getFeatures(): Tensor
            +getLabels(): Tensor
            +getState(): PreprocessingState
        }
        class PreprocessingState {
            <<Class>>
            +getFeatureMeans(): List~Double~
            +getFeatureStdDevs(): List~Double~
        }
        class Split {
            <<Class>>
            +trainTestSplit(ProcessedDataset dataset, double ratio): Map~String, Tensor~
        }
    }

    NeuralNetwork --> NetworkConfig : uses
    NeuralNetwork --> TrainingConfig : uses
    NeuralNetwork --> Tensor : uses
    NeuralNetwork --> Layer : manages
    NeuralNetwork --> LossFunction : uses
    NeuralNetwork --> Optimizer : uses

    NetworkConfig --> Layer : contains
    NetworkConfig --> LossFunction : uses
    NetworkConfig --> Optimizer : uses
    NetworkConfig --> WeightInitializer : uses

    DenseLayer ..|> Layer
    DenseLayer --> ActivationFunction : uses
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

    DataLoader --> RawDataset : produces
    DataLoader --> ColumnType : uses
    RawDataset --> DataRow : contains

    Preprocessor --> RawDataset : takes
    Preprocessor --> ProcessedDataset : produces
    ProcessedDataset --> PreprocessingState : includes
    ProcessedDataset --> Tensor : contains features/labels

    Split --> ProcessedDataset : takes
    Split --> Map~String, Tensor~ : returns

    Main --> DataLoader : uses
    Main --> Preprocessor : uses
    Main --> Split : uses
    Main --> NeuralNetwork : orchestrates
```
