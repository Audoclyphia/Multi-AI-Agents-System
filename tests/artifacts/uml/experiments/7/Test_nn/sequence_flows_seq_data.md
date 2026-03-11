<!-- repo=repo://AbanobEssam19/Test_nn  variation=sequence_flows -->

```mermaid
%% Data Processing Flow - Sequence Diagram
%% Based on repository context: data ingestion, transformation, and persistence for Egypt Housing Prices Prediction

sequenceDiagram
    autonumber
    box "Client"
        actor User as "User"
    end
    box "Data Ingestion"
        participant DataLoader as "DataLoader"
        participant RawDataset as "RawDataset"
        participant DataRow as "DataRow"
        participant ColumnType as "ColumnType"
    end
    box "Data Transformation"
        participant Preprocessor as "Preprocessor"
        participant ProcessedDataset as "ProcessedDataset"
        participant Split as "Split"
    end
    box "Model Training"
        participant NeuralNetwork as "NeuralNetwork"
        participant Tensor as "Tensor"
        participant WeightInitializer as "WeightInitializer"
    end

    User->>DataLoader: loadCSV(path)
    activate DataLoader
    DataLoader->>RawDataset: parseCSV(file)
    activate RawDataset
    RawDataset->>DataRow: createFromLine(line)
    activate DataRow
    DataRow->>ColumnType: determineType(values)
    activate ColumnType
    ColumnType-->>DataRow: return type
    deactivate ColumnType
    DataRow-->>RawDataset: return DataRow
    deactivate DataRow
    RawDataset-->>DataLoader: return RawDataset
    deactivate RawDataset
    DataLoader-->>User: return RawDataset
    deactivate DataLoader

    User->>Preprocessor: preprocess(rawData)
    activate Preprocessor
    Preprocessor->>Preprocessor: normalizeFeatures()
    Preprocessor->>Preprocessor: encodeCategorical()
    Preprocessor->>Preprocessor: handleMissingValues()
    Preprocessor->>Split: split(data, train_ratio)
    activate Split
    Split-->>Preprocessor: return Train/Test sets
    deactivate Split
    Preprocessor->>ProcessedDataset: encapsulate(features, labels, state)
    activate ProcessedDataset
    ProcessedDataset-->>Preprocessor: return ProcessedDataset
    deactivate ProcessedDataset
    Preprocessor-->>User: return ProcessedDataset
    deactivate Preprocessor

    User->>Tensor: fromDataset(processedData)
    activate Tensor
    Tensor-->>User: return feature/label Tensors
    deactivate Tensor

    User->>NeuralNetwork: compile()
    activate NeuralNetwork
    NeuralNetwork->>NeuralNetwork: validateLayerConfig()
    NeuralNetwork->>NeuralNetwork: initializeWeights()
    NeuralNetwork->>WeightInitializer: initialize(weights)
    activate WeightInitializer
    WeightInitializer-->>NeuralNetwork: initialized weights
    deactivate WeightInitializer
    NeuralNetwork-->>User: compilation complete
    deactivate NeuralNetwork

    User->>NeuralNetwork: train(X, y)
    activate NeuralNetwork
    loop for each epoch
        NeuralNetwork->>NeuralNetwork: forwardPass(X)
        NeuralNetwork->>NeuralNetwork: computeLoss(y_pred, y)
        NeuralNetwork->>NeuralNetwork: backwardPass()
        NeuralNetwork->>NeuralNetwork: updateWeights()
    end
    NeuralNetwork-->>User: training complete
    deactivate NeuralNetwork
```
