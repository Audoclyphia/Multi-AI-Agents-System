<!-- repo=repo://AbanobEssam19/Test_nn  variation=full_3types -->

```mermaid
sequenceDiagram
    autonumber
    box "User"
        actor User
    end
    box "Application"
        participant Main as "Main"
        participant Preprocessor as "Preprocessor"
        participant DataLoader as "DataLoader"
        participant NeuralNetwork as "NeuralNetwork"
        participant InputLayer as "InputLayer"
        participant DenseLayer1 as "DenseLayer1"
        participant DenseLayer2 as "DenseLayer2"
        participant LossFn as "LossFunction"
        participant Optimizer as "Optimizer"
    end

    User->>+Main: run() with dataset path
    Main->>+DataLoader: loadCSV(path)
    DataLoader-->>-Main: RawDataset
    Main->>+Preprocessor: preprocess(RawDataset)
    Preprocessor-->>-Main: ProcessedDataset
    Main->>+NeuralNetwork: compile()
    NeuralNetwork->>+InputLayer: build()
    InputLayer-->>-NeuralNetwork:
    NeuralNetwork->>+DenseLayer1: build(inSize)
    DenseLayer1-->>-NeuralNetwork:
    NeuralNetwork->>+DenseLayer2: build(inSize)
    DenseLayer2-->>-NeuralNetwork:
    NeuralNetwork-->>-Main:

    loop For each epoch
        Main->>+NeuralNetwork: train(X_train#59; y_train)
        NeuralNetwork->>+InputLayer: forward(X)
        InputLayer-->>-NeuralNetwork: output
        NeuralNetwork->>+DenseLayer1: forward(output)
        DenseLayer1-->>-NeuralNetwork: output
        NeuralNetwork->>+DenseLayer2: forward(output)
        DenseLayer2-->>-NeuralNetwork: output
        NeuralNetwork->>+LossFn: computeError(output#59; y_train)
        LossFn-->>-NeuralNetwork: lossValue
        NeuralNetwork->>+DenseLayer2: backward(gradient)
        DenseLayer2->>+Optimizer: updateParameters()
        Optimizer-->>-DenseLayer2:
        DenseLayer2-->>-NeuralNetwork: gradient
        NeuralNetwork->>+DenseLayer1: backward(gradient)
        DenseLayer1->>+Optimizer: updateParameters()
        Optimizer-->>-DenseLayer1:
        DenseLayer1-->>-NeuralNetwork: gradient
        NeuralNetwork-->>-Main:
    end

    Main->>+NeuralNetwork: predict(X_test)
    NeuralNetwork->>+InputLayer: forward(X_test)
    InputLayer-->>-NeuralNetwork: output
    NeuralNetwork->>+DenseLayer1: forward(output)
    DenseLayer1-->>-NeuralNetwork: output
    NeuralNetwork->>+DenseLayer2: forward(output)
    DenseLayer2-->>-NeuralNetwork: predictions
    NeuralNetwork-->>-Main: predictions
    Main-->>User: Display predictions & evaluation
```
