<!-- repo=repo://AbanobEssam19/Test_nn  variation=full_3types -->

```mermaid
sequenceDiagram
    autonumber
    box "User / Application"
        actor User as "User"
        participant Main as "Main Application"
    end
    box "Data Loading & Preprocessing"
        participant DataLoader as "DataLoader"
        participant Preprocessor as "Preprocessor"
        participant RawDataset as "RawDataset"
        participant ProcessedDataset as "ProcessedDataset"
    end
    box "Neural Network Core"
        participant NeuralNetwork as "NeuralNetwork"
        participant InputLayer as "InputLayer"
        participant DenseLayer as "DenseLayer"
        participant LossFunction as "LossFunction"
        participant Optimizer as "Optimizer"
        participant Tensor as "Tensor"
    end

    User->>+Main: Run Housing Prediction
    Main->>+DataLoader: loadCSV(filePath)
    DataLoader-->>-Main: RawDataset
    Main->>+Preprocessor: preprocess(RawDataset)
    Preprocessor-->>-Main: ProcessedDataset (X_train#59; y_train)
    Main->>+NeuralNetwork: compile()
    NeuralNetwork->>+InputLayer: validate as first layer
    InputLayer-->>-NeuralNetwork: OK
    loop for each layer i
        NeuralNetwork->>+DenseLayer: build(inSize)
        DenseLayer-->>-NeuralNetwork: Layer built
        NeuralNetwork->>WeightInitializer: initialize(Layer#59; useBias)
        WeightInitializer-->>NeuralNetwork: Initialized Layer
    end
    NeuralNetwork-->>-Main: Network compiled

    loop for each epoch
        Main->>+NeuralNetwork: train(X_train#59; y_train)
        NeuralNetwork->>+InputLayer: forward(X)
        InputLayer-->>-NeuralNetwork: Tensor output
        loop for each hidden/output Layer
            NeuralNetwork->>+DenseLayer: forward(prev_output)
            DenseLayer-->>-NeuralNetwork: Tensor output
        end
        NeuralNetwork->>+LossFunction: computeError(output#59; y_true)
        LossFunction-->>-NeuralNetwork: lossValue
        NeuralNetwork->>Tensor: calculate gradient
        Tensor-->>NeuralNetwork: gradient Tensor
        loop for each layer (reverse)
            NeuralNetwork->>+DenseLayer: backward(gradient)
            DenseLayer-->>-NeuralNetwork: updated gradient
            NeuralNetwork->>DenseLayer: updateParameters(Optimizer)
        end
        NeuralNetwork-->>-Main: Epoch completed
    end

    Main->>+NeuralNetwork: predict(X_test)
    NeuralNetwork->>+InputLayer: forward(X_test)
    InputLayer-->>-NeuralNetwork: Tensor output
    loop for each hidden/output Layer
        NeuralNetwork->>+DenseLayer: forward(prev_output)
        DenseLayer-->>-NeuralNetwork: Tensor output
    end
    NeuralNetwork-->>-Main: Predictions Tensor
    Main-->>-User: Display Results
```
