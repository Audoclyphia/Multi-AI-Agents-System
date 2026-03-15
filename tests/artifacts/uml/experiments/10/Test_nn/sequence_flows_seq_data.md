<!-- repo=repo://AbanobEssam19/Test_nn  variation=sequence_flows -->

```mermaid
sequenceDiagram
    autonumber
    box "Data Loading"
        participant DataLoader as "DataLoader"
        participant RawDataset as "RawDataset"
        participant DataRow as "DataRow"
    end
    box "Preprocessing"
        participant Preprocessor as "Preprocessor"
        participant ProcessedDataset as "ProcessedDataset"
    end
    box "Neural Network"
        participant NeuralNetwork as "NeuralNetwork"
        participant InputLayer as "InputLayer"
        participant DenseLayer as "DenseLayer"
        participant LossFunction as "LossFunction"
        participant Optimizer as "Optimizer"
        participant Tensor as "Tensor"
    end

    %% Step 1: Data Loading
    DataLoader->>DataLoader: load(filePath)
    DataLoader->>+RawDataset: RawDataset(headers, schema, rows)
    loop For each CSV line
        DataLoader->>DataLoader: parseRow(line, schema)
        DataLoader->>DataRow: DataRow(values)
    end
    RawDataset-->>-DataLoader: return RawDataset

    %% Step 2: Data Preprocessing
    Preprocessor->>Preprocessor: preprocess(RawDataset)
    Preprocessor->>+ProcessedDataset: ProcessedDataset(features, labels, state)
    ProcessedDataset-->>-Preprocessor: return ProcessedDataset

    %% Step 3: Neural Network Training Preparation
    NeuralNetwork->>NeuralNetwork: compile()
    loop For each layer
        NeuralNetwork->>DenseLayer: build(inSize)
        NeuralNetwork->>DenseLayer: initialize(weightInitializer, useBias)
    end

    %% Step 4: Training Loop
    loop For each epoch
        NeuralNetwork->>+InputLayer: forward(X)
        InputLayer-->>-NeuralNetwork: output
        loop For each DenseLayer
            NeuralNetwork->>+DenseLayer: forward(prev_output)
            DenseLayer-->>-NeuralNetwork: output
        end
        NeuralNetwork->>+LossFunction: computeError(output, y)
        LossFunction-->>-NeuralNetwork: lossValue
        NeuralNetwork->>+Tensor: subtract(y)
        Tensor-->>-NeuralNetwork: gradient
        loop For each layer (reverse)
            NeuralNetwork->>+DenseLayer: backward(gradient)
            DenseLayer-->>-NeuralNetwork: gradient
            NeuralNetwork->>DenseLayer: updateParameters(optimizer)
        end
    end

    %% Step 5: Prediction
    NeuralNetwork->>NeuralNetwork: predict(X_test)
    loop For each layer
        NeuralNetwork->>DenseLayer: forward(output)
        DenseLayer-->>NeuralNetwork: output
    end
    NeuralNetwork-->>NeuralNetwork: return predictions
```
