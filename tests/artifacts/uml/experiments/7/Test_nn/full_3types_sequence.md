<!-- repo=repo://AbanobEssam19/Test_nn  variation=full_3types -->

```mermaid
sequenceDiagram
    %% Actors and services grouped by function
    box "User Interface"
        actor User
    end
    box "Egypt Housing Prediction"
        participant Main as "Main.java"
    end
    box "Data & Model Processing"
        participant Preprocessor as "Preprocessor"
        participant NeuralNetwork as "NeuralNetwork"
        participant DataLoader as "DataLoader"
    end

    autonumber

    User->>Main: Start Application
    Main->>DataLoader: loadDataset("housing_data.csv")
    activate DataLoader
    DataLoader-->>Main: RawDataset
    deactivate DataLoader

    Main->>Preprocessor: preprocess(RawDataset)
    activate Preprocessor
    Preprocessor-->>Main: ProcessedDataset
    deactivate Preprocessor

    Main->>NeuralNetwork: compile()
    activate NeuralNetwork
    NeuralNetwork-->>Main: Compiled Model
    deactivate NeuralNetwork

    Main->>NeuralNetwork: train(features, labels)
    activate NeuralNetwork
    NeuralNetwork-->>Main: Model Trained
    deactivate NeuralNetwork

    Main->>Main: mseDenormalized(predictions, actual)
    Main->>Main: maeDenormalized(predictions, actual)

    loop Interactive Predictions
        Main->>Main: runPredictionMenu()
        Main->>Main: readInt(), readDouble(), readCategory()
        Main->>Preprocessor: buildFeatureVector(inputs)
        activate Preprocessor
        Preprocessor-->>Main: normalizedInput
        deactivate Preprocessor
        Main->>NeuralNetwork: predict(normalizedInput)
        activate NeuralNetwork
        NeuralNetwork-->>Main: normalizedPrice
        deactivate NeuralNetwork
        Main->>Main: denormalizePrice(normalizedPrice)
        Main->>Main: formatEGP(finalPrice)
        Main-->>User: Display Predicted Price
    end
```
