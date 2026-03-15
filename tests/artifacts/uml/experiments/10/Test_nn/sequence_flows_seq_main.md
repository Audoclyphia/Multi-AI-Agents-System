<!-- repo=repo://AbanobEssam19/Test_nn  variation=sequence_flows -->

```mermaid
sequenceDiagram
    autonumber
    box "Application Entry Point"
        participant Main as Main
    end
    box "Data Loading & Preprocessing"
        participant DataLoader as DataLoader
        participant Preprocessor as Preprocessor
    end
    box "Neural Network Core"
        participant NeuralNetwork as NeuralNetwork
        participant InputLayer as InputLayer
        participant DenseLayer as DenseLayer
        participant WeightInitializer as WeightInitializer
    end
    box "Training & Evaluation"
        participant LossFunction as LossFunction
        participant Optimizer as Optimizer
    end

    Main->>DataLoader: loadDataset(path)
    activate DataLoader
    DataLoader-->>Main: RawDataset
    deactivate DataLoader

    Main->>Preprocessor: preprocess(RawDataset)
    activate Preprocessor
    Preprocessor-->>Main: ProcessedDataset
    deactivate Preprocessor

    Main->>NeuralNetwork: compile()
    activate NeuralNetwork
    loop For each layer (i from 1)
        alt First layer
            NeuralNetwork->>InputLayer: build()
        else Hidden/Output layers
            NeuralNetwork->>DenseLayer: build(inSize)
            NeuralNetwork->>WeightInitializer: initialize(layer#44#59; useBias)
        end
    end
    NeuralNetwork-->>Main: 
    deactivate NeuralNetwork

    Main->>NeuralNetwork: train(X#44#59; y)
    activate NeuralNetwork
    loop For each epoch
        NeuralNetwork->>InputLayer: forward(X)
        InputLayer-->>NeuralNetwork: output
        NeuralNetwork->>DenseLayer: forward(output)
        DenseLayer-->>NeuralNetwork: output
        NeuralNetwork->>LossFunction: computeError(output#44#59; y)
        LossFunction-->>NeuralNetwork: lossValue
        NeuralNetwork->>DenseLayer: backward(gradient)
        DenseLayer-->>NeuralNetwork: gradient
        NeuralNetwork->>DenseLayer: updateParameters(optimizer)
        NeuralNetwork->>Optimizer: step()
    end
    NeuralNetwork-->>Main: 
    deactivate NeuralNetwork

    Main->>NeuralNetwork: predict(X_test)
    activate NeuralNetwork
    NeuralNetwork->>InputLayer: forward(X_test)
    InputLayer-->>NeuralNetwork: output
    NeuralNetwork->>DenseLayer: forward(output)
    DenseLayer-->>NeuralNetwork: predictions
    NeuralNetwork-->>Main: predictions
    deactivate NeuralNetwork

    Main->>NeuralNetwork: evaluateMSE(X_test#44#59; y_test)
    activate NeuralNetwork
    NeuralNetwork->>LossFunction: computeError(predictions#44#59; y_test)
    LossFunction-->>NeuralNetwork: mse
    NeuralNetwork-->>Main: mse
    deactivate NeuralNetwork
```
