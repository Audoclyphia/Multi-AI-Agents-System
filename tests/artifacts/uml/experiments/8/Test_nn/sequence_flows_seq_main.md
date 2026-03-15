<!-- repo=repo://AbanobEssam19/Test_nn  variation=sequence_flows -->

```mermaid
sequenceDiagram
    autonumber
    box "Client"
        actor User as "End User"
    end
    box "Main Application"
        participant Main as "Main.java"
    end
    box "Data Processing"
        participant DataLoader as "DataLoader"
        participant Preprocessor as "Preprocessor"
        participant Split as "Split"
    end
    box "Neural Network Core"
        participant NeuralNetwork as "NeuralNetwork"
        participant compile as "compile()"
        participant train as "train()"
    end

    User->>Main: Start Program
    Main->>DataLoader: loadDataset(#34#59;housing_data.csv#34#59;)
    activate DataLoader
    DataLoader-->>Main: RawDataset
    deactivate DataLoader

    Main->>Preprocessor: preprocess(RawDataset)
    activate Preprocessor
    Preprocessor->>Preprocessor: normalizeNumeric()
    Preprocessor->>Preprocessor: encodeCategorical()
    Preprocessor-->>Main: ProcessedDataset
    deactivate Preprocessor

    Main->>Split: split(ProcessedDataset, 0.8)
    activate Split
    Split-->>Main: trainingData, testData
    deactivate Split

    Main->>NeuralNetwork: buildNetwork(config)
    activate NeuralNetwork
    NeuralNetwork->>compile: validate and initialize layers
    activate compile
    compile-->>NeuralNetwork: Layers initialized
    deactivate compile

    NeuralNetwork->>train: start training loop
    activate train
    train->>train: forward pass
    train->>train: compute loss (MSE)
    train->>train: backpropagate
    train->>train: update weights (GradientDescent)
    loop for epoch in epochs
        train->>train: process batch
    end
    train-->>Main: Model trained
    deactivate train
    deactivate NeuralNetwork

    Main->>Main: evaluate on test set
    Main->>Main: mseDenormalized(), maeDenormalized()
    Main->>Main: runPredictionMenu()
    activate Main
    loop for user queries
        Main->>Main: readInt(), readDouble(), readCategory()
        Main->>Main: buildFeatureVector()
        Main->>Main: denormalizePrice()
        Main->>Main: formatEGP()
        Main-->>User: Predicted Price (EGP)
    end
    deactivate Main
```
