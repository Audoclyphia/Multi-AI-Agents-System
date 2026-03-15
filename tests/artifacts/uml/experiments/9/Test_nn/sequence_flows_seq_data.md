<!-- repo=repo://AbanobEssam19/Test_nn  variation=sequence_flows -->

```mermaid
sequenceDiagram
    autonumber
    title Data Processing Flow

    box "Dataset Handling"
        participant DataLoader as "DataLoader"
        participant RawDataset as "RawDataset"
        participant Preprocessor as "Preprocessor"
        participant ProcessedDataset as "ProcessedDataset"
    end

    box "Neural Network"
        participant NeuralNetwork as "NeuralNetwork"
        participant InputLayer as "InputLayer"
        participant DenseLayer as "DenseLayer"
        participant LossFunction as "LossFunction"
        participant Optimizer as "Optimizer"
    end

    actor User as "User/Application"

    User->>+DataLoader: loadCSV(filePath)
    DataLoader->>+RawDataset: parse rows
    RawDataset-->>-DataLoader: List<DataRow>
    DataLoader-->>-User: RawDataset

    User->>+Preprocessor: preprocess(RawDataset)
    Preprocessor->>Preprocessor: split features#59; labels
    Preprocessor->>Preprocessor: normalize features
    Preprocessor->>+ProcessedDataset: store features#59; labels#59; state
    ProcessedDataset-->>-Preprocessor: confirmation
    Preprocessor-->>-User: ProcessedDataset

    User->>+NeuralNetwork: compile()
    NeuralNetwork->>NeuralNetwork: validate layers
    NeuralNetwork->>+InputLayer: build(inputSize)
    InputLayer-->>-NeuralNetwork: initialized
    loop for each DenseLayer
        NeuralNetwork->>+DenseLayer: build(prevLayerSize)
        DenseLayer-->>-NeuralNetwork: initialized
    end
    NeuralNetwork-->>-User: network compiled

    User->>+NeuralNetwork: train(X_Tensor#59; y_Tensor)
    loop for each epoch
        NeuralNetwork->>+InputLayer: forward(X)
        InputLayer-->>-NeuralNetwork: output
        loop for each DenseLayer
            NeuralNetwork->>+DenseLayer: forward(prevOutput)
            DenseLayer-->>-NeuralNetwork: output
        end
        NeuralNetwork->>+LossFunction: computeError(pred#59; y)
        LossFunction-->>-NeuralNetwork: lossValue
        NeuralNetwork->>NeuralNetwork: calculate gradient
        loop for each layer (backwards)
            NeuralNetwork->>+DenseLayer: backward(gradient)
            DenseLayer-->>-NeuralNetwork: grad
            NeuralNetwork->>+DenseLayer: updateParameters(Optimizer)
            DenseLayer-->>-NeuralNetwork: updated
        end
    end
    NeuralNetwork-->>-User: training complete

    User->>+NeuralNetwork: predict(X_new)
    NeuralNetwork->>InputLayer: forward(X_new)
    loop for each DenseLayer
        NeuralNetwork->>DenseLayer: forward(prevOutput)
    end
    NeuralNetwork-->>-User: prediction Tensor
```
