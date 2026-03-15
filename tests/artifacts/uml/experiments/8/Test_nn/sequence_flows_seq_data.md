<!-- repo=repo://AbanobEssam19/Test_nn  variation=sequence_flows -->

```mermaid
sequenceDiagram
    autonumber
    box "Client"
        actor User as "User"
    end
    box "Data Layer"
        participant DataLoader as "DataLoader"
        participant RawDataset as "RawDataset"
        participant DataRow as "DataRow"
    end
    box "Preprocessing"
        participant Preprocessor as "Preprocessor"
        participant ProcessedDataset as "ProcessedDataset"
        participant Split as "Split"
    end
    box "Model Core"
        participant NeuralNetwork as "NeuralNetwork"
        participant Tensor as "Tensor"
    end

    User->>DataLoader: load(path)
    activate DataLoader
    note over DataLoader,RawDataset: Ingest CSV file into RawDataset
    DataLoader->>RawDataset: parseCSV()
    activate RawDataset
    RawDataset->>DataRow: createRow(values)
    activate DataRow
    DataRow-->>RawDataset: return structured row
    deactivate DataRow
    RawDataset-->>DataLoader: return RawDataset
    deactivate RawDataset
    DataLoader-->>User: return RawDataset
    deactivate DataLoader

    User->>Preprocessor: preprocess(RawDataset)
    activate Preprocessor
    note over Preprocessor: Transform categorical/numeric columns using ColumnType
    Preprocessor->>Preprocessor: normalizeFeatures()
    Preprocessor->>Preprocessor: encodeCategorical()
    Preprocessor->>ProcessedDataset: store(features, labels, state)
    activate ProcessedDataset
    Preprocessor-->>User: return ProcessedDataset
    deactivate Preprocessor

    User->>Split: split(ProcessedDataset, trainRatio)
    activate Split
    note over Split: Divide into training and test sets
    Split->>Split: shuffleData()
    Split->>Split: partitionData()
    Split-->>User: return (trainX, trainY, testX, testY)
    deactivate Split

    User->>Tensor: fromMatrix(data)
    activate Tensor
    note over Tensor: Convert to tensor format for model input
    Tensor-->>User: return Tensor objects
    deactivate Tensor

    User->>NeuralNetwork: compile()
    activate NeuralNetwork
    note over NeuralNetwork: Validate layer configuration
    NeuralNetwork-->>User: ready for training
    deactivate NeuralNetwork

    User->>NeuralNetwork: train(trainX, trainY)
    activate NeuralNetwork
    note over NeuralNetwork: Forward pass#59; loss calculation#59; backpropagation
    NeuralNetwork-->>User: model trained
    deactivate NeuralNetwork
```
