<!-- repo=repo://AbanobEssam19/Test_nn  variation=full_3types -->

```mermaid
sequenceDiagram
    autonumber
    box "Application Entry Point"
        actor User as "User"
        participant Main as "Main"
    end
    box "Data Processing"
        participant DataLoader as "DataLoader"
        participant Preprocessor as "Preprocessor"
        participant Split as "Split"
    end
    box "Neural Network Core"
        participant NeuralNetwork as "NeuralNetwork"
        participant InputLayer as "InputLayer"
        participant DenseLayer as "DenseLayer"
        participant Optimizer as "Optimizer"
        participant LossFunction as "LossFunction"
    end
    box "Data Structures"
        participant Tensor as "Tensor"
    end

    User->>+Main: run application
    Main->>+DataLoader: load CSV dataset
    DataLoader-->>-Main: RawDataset
    Main->>+Preprocessor: preprocess data
    Preprocessor-->>-Main: ProcessedDataset
    Main->>+Split: split data
    Split-->>-Main: train_X#44#59; train_y#44#59; test_X#44#59; test_y

    %% Neural Network Setup
    Main->>+NeuralNetwork: compile()
    NeuralNetwork->>+InputLayer: build()
    InputLayer-->>-NeuralNetwork: 
    NeuralNetwork->>+DenseLayer: build()
    DenseLayer-->>-NeuralNetwork: 
    NeuralNetwork->>+DenseLayer: initialize()
    DenseLayer-->>-NeuralNetwork: 
    NeuralNetwork-->>-Main: 

    %% Training Loop
    loop For each epoch
        Main->>+NeuralNetwork: train(train_X#44#59; train_y)
        NeuralNetwork->>+InputLayer: forward(train_X)
        InputLayer-->>-NeuralNetwork: output
        NeuralNetwork->>+DenseLayer: forward(output)
        DenseLayer-->>-NeuralNetwork: output
        NeuralNetwork->>+LossFunction: computeError(output#44#59; train_y)
        LossFunction-->>-NeuralNetwork: lossValue
        NeuralNetwork->>+Tensor: operations for gradient
        Tensor-->>-NeuralNetwork: gradient
        NeuralNetwork->>+DenseLayer: backward(gradient)
        DenseLayer-->>-NeuralNetwork: gradient
        NeuralNetwork->>+DenseLayer: updateParameters(Optimizer)
        DenseLayer-->>-NeuralNetwork: 
        NeuralNetwork-->>-Main: 
    end

    %% Prediction
    Main->>+NeuralNetwork: predict(test_X)
    NeuralNetwork->>+InputLayer: forward(test_X)
    InputLayer-->>-NeuralNetwork: output
    NeuralNetwork->>+DenseLayer: forward(output)
    DenseLayer-->>-NeuralNetwork: output
    NeuralNetwork-->>-Main: predictions

    %% Evaluation
    Main->>+NeuralNetwork: evaluateMSE(test_X#44#59; test_y)
    NeuralNetwork->>+LossFunction: computeError(predictions#44#59; test_y)
    LossFunction-->>-NeuralNetwork: MSE
    NeuralNetwork-->>-Main: MSE
    Main-->>-User: Display results
```
