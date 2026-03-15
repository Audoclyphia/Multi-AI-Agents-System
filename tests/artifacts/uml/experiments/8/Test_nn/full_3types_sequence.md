<!-- repo=repo://AbanobEssam19/Test_nn  variation=full_3types -->

```mermaid
sequenceDiagram
    autonumber
    box "Egypt Housing Prediction Use Case"
        actor User as "User"
        participant Main as "Main.java"
    end
    box "Data & Model Processing"
        participant Preprocessor as "Preprocessor"
        participant NeuralNetwork as "NeuralNetwork"
        participant DataLoader as "DataLoader"
        participant Split as "Split"
    end

    User->>Main: Start Program
    Main->>DataLoader: loadDataset("data.csv")
    activate DataLoader
    DataLoader-->>Main: RawDataset
    deactivate DataLoader

    Main->>Preprocessor: preprocess(RawDataset)
    activate Preprocessor
    Preprocessor-->>Main: ProcessedDataset
    deactivate Preprocessor

    Main->>Split: split(ProcessedDataset, 0.8)
    activate Split
    Split-->>Main: Training & Test Sets
    deactivate Split

    Main->>NeuralNetwork: compile()
    activate NeuralNetwork
    NeuralNetwork-->>Main: Validated Network
    deactivate NeuralNetwork

    Main->>NeuralNetwork: train(X_train, y_train)
    activate NeuralNetwork
    NeuralNetwork-->>Main: Trained Model
    deactivate NeuralNetwork

    Main->>NeuralNetwork: predict(X_test)
    activate NeuralNetwork
    NeuralNetwork-->>Main: Predictions
    deactivate NeuralNetwork

    Main->>Main: denormalizePrice(predictions)
    Main->>Main: mseDenormalized(y_test, predictions)
    Main->>Main: maeDenormalized(y_test, predictions)
    Main->>Main: formatEGP(price)

    Main->>Main: runPredictionMenu()
    activate Main
    Main->>Main: readInt(), readDouble(), readCategory()
    Main->>Main: buildFeatureVector(inputs)
    Main->>NeuralNetwork: predict(featureVector)
    activate NeuralNetwork
    NeuralNetwork-->>Main: Predicted Price
    deactivate NeuralNetwork
    Main->>Main: denormalizePrice(predicted)
    Main->>Main: formatEGP(finalPrice)
    Main-->>User: Display Predicted Price
    deactivate Main
```
