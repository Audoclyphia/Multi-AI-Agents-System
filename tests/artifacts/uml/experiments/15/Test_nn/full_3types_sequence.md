<!-- repo=repo://AbanobEssam19/Test_nn  variation=full_3types -->

```mermaid
sequenceDiagram
    autonumber
    box "User"
        actor User
    end
    box "Data Processing"
        participant DataLoader
        participant Preprocessor
        participant ProcessedDataset
    end
    box "Neural Network"
        participant NeuralNetwork
        participant InputLayer
        participant DenseLayer
        participant LossFunction
        participant Optimizer
    end

    %% Main workflow for Egypt Housing Price Prediction
    User->>+DataLoader: loadCSV(filePath)
    DataLoader-->>-User: RawDataset

    User->>+Preprocessor: preprocess(RawDataset)
    Preprocessor-->>-User: ProcessedDataset

    User->>+NeuralNetwork: compile()
    NeuralNetwork->>+InputLayer: build(inputSize)
    InputLayer-->>-NeuralNetwork: 
    loop for each layer i
        NeuralNetwork->>+DenseLayer: build(inSize)
        DenseLayer-->>-NeuralNetwork: 
        NeuralNetwork->>DenseLayer: initialize(useBias)
    end
    NeuralNetwork-->>-User: 

    User->>+NeuralNetwork: train(X, y)
    loop for each epoch
        NeuralNetwork->>+InputLayer: forward(X)
        InputLayer-->>-NeuralNetwork: output
        NeuralNetwork->>+DenseLayer: forward(output)
        DenseLayer-->>-NeuralNetwork: output
        NeuralNetwork->>+LossFunction: computeError(output, y)
        LossFunction-->>-NeuralNetwork: lossValue
        NeuralNetwork->>+DenseLayer: backward(gradient)
        DenseLayer-->>-NeuralNetwork: gradient
        NeuralNetwork->>+Optimizer: updateParameters()
        Optimizer-->>-DenseLayer: 
    end
    NeuralNetwork-->>-User: 

    User->>+NeuralNetwork: predict(X)
    NeuralNetwork->>+InputLayer: forward(X)
    InputLayer-->>-NeuralNetwork: output
    NeuralNetwork->>+DenseLayer: forward(output)
    DenseLayer-->>-NeuralNetwork: output
    NeuralNetwork-->>-User: prediction

    User->>+NeuralNetwork: evaluateMSE(X, yTrue)
    NeuralNetwork->>NeuralNetwork: predict(X)
    NeuralNetwork->>+LossFunction: computeError(yPred, yTrue)
    LossFunction-->>-NeuralNetwork: mse
    NeuralNetwork-->>-User: mse
```
