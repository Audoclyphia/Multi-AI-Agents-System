<!-- repo=repo://AbanobEssam19/Test_nn  variation=full_3types -->

```mermaid
sequenceDiagram
    autonumber
    box "Application"
        actor User as "User"
        participant Main as "Main"
    end
    box "Data Processing"
        participant DataLoader as "DataLoader"
        participant Preprocessor as "Preprocessor"
        participant ProcessedDataset as "ProcessedDataset"
    end
    box "Neural Network"
        participant NeuralNetwork as "NeuralNetwork"
        participant InputLayer as "InputLayer"
        participant DenseLayer as "DenseLayer"
        participant LossFunction as "LossFunction"
        participant Optimizer as "Optimizer"
        participant WeightInitializer as "WeightInitializer"
    end

    User->>+Main: run()
    Main->>+DataLoader: loadCSV(filePath)
    DataLoader-->>-Main: RawDataset
    Main->>+Preprocessor: preprocess(RawDataset)
    Preprocessor-->>-Main: ProcessedDataset
    Main->>+NeuralNetwork: compile()
    NeuralNetwork->>NeuralNetwork: validate layers
    NeuralNetwork->>+InputLayer: build()
    InputLayer-->>-NeuralNetwork: 
    loop for each DenseLayer
        NeuralNetwork->>+DenseLayer: build(inSize)
        DenseLayer-->>-NeuralNetwork: 
        NeuralNetwork->>+WeightInitializer: initialize(DenseLayer, useBias)
        WeightInitializer-->>-NeuralNetwork: DenseLayer
    end
    NeuralNetwork-->>-Main: 
    Main->>+NeuralNetwork: train(X_train, y_train)
    loop for each epoch
        NeuralNetwork->>+InputLayer: forward(X)
        InputLayer-->>-NeuralNetwork: output
        loop for each DenseLayer
            NeuralNetwork->>+DenseLayer: forward(output)
            DenseLayer-->>-NeuralNetwork: output
        end
        NeuralNetwork->>+LossFunction: computeError(output, y)
        LossFunction-->>-NeuralNetwork: lossValue
        NeuralNetwork->>NeuralNetwork: calculate gradient
        loop for each DenseLayer (reverse)
            NeuralNetwork->>+DenseLayer: backward(gradient)
            DenseLayer-->>-NeuralNetwork: gradient
            NeuralNetwork->>+DenseLayer: updateParameters(Optimizer)
            DenseLayer-->>-NeuralNetwork: 
        end
    end
    NeuralNetwork-->>-Main: 
    Main->>+NeuralNetwork: predict(X_test)
    NeuralNetwork->>+InputLayer: forward(X_test)
    InputLayer-->>-NeuralNetwork: output
    loop for each DenseLayer
        NeuralNetwork->>+DenseLayer: forward(output)
        DenseLayer-->>-NeuralNetwork: output
    end
    NeuralNetwork-->>-Main: predictions
    Main->>+NeuralNetwork: evaluateMSE(X_test, y_test)
    NeuralNetwork->>NeuralNetwork: predict(X_test)
    NeuralNetwork->>NeuralNetwork: yPred
    NeuralNetwork->>+LossFunction: computeError(yPred, y_test)
    LossFunction-->>-NeuralNetwork: mse
    NeuralNetwork-->>-Main: mse
    Main-->>-User: Display results
```
