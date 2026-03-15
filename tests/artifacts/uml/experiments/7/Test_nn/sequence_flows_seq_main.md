<!-- repo=repo://AbanobEssam19/Test_nn  variation=sequence_flows -->

```mermaid
sequenceDiagram
    autonumber
    box "Client Application"
        actor User as "User"
    end
    box "Egypt Housing Prediction"
        participant Main as "Main.java"
        participant Preprocessor as "Preprocessor"
        participant DataLoader as "DataLoader"
        participant NeuralNetwork as "NeuralNetwork"
    end
    box "Core Components"
        participant NetworkConfig as "NetworkConfig"
        participant TrainingConfig as "TrainingConfig"
        participant DenseLayer as "DenseLayer"
        participant InputLayer as "InputLayer"
        participant Optimizer as "GradientDescent"
        participant LossFunction as "MeanSquaredError"
    end

    User->>Main: Start Application
    Main->>DataLoader: loadDataset("housing_data.csv")
    activate DataLoader
    DataLoader-->>Main: RawDataset
    deactivate DataLoader

    Main->>Preprocessor: preprocess(dataset)
    activate Preprocessor
    Preprocessor->>Preprocessor: normalizeNumericColumns()
    Preprocessor->>Preprocessor: encodeCategoricalColumns()
    Preprocessor-->>Main: ProcessedDataset
    deactivate Preprocessor

    Main->>NetworkConfig: createNetwork()
    activate NetworkConfig
    NetworkConfig->>InputLayer: setInputSize(8)
    NetworkConfig->>DenseLayer: addHiddenLayer(16, ReLU)
    NetworkConfig->>DenseLayer: addOutputLayer(1, Linear)
    NetworkConfig-->>Main: NetworkConfig
    deactivate NetworkConfig

    Main->>TrainingConfig: setLearningRate(0.01)
    activate TrainingConfig
    TrainingConfig->>Optimizer: setOptimizer(GradientDescent)
    TrainingConfig->>LossFunction: setLoss(MeanSquaredError)
    TrainingConfig-->>Main: TrainingConfig
    deactivate TrainingConfig

    Main->>NeuralNetwork: compile(config)
    activate NeuralNetwork
    NeuralNetwork->>NeuralNetwork: validateLayerDimensions()
    NeuralNetwork->>DenseLayer: initializeWeights(Xavier)
    NeuralNetwork-->>Main: Compiled Network
    deactivate NeuralNetwork

    Main->>NeuralNetwork: train(features, labels)
    activate NeuralNetwork
    loop For each epoch
        NeuralNetwork->>NeuralNetwork: forwardPass()
        NeuralNetwork->>LossFunction: computeLoss(predictions, labels)
        NeuralNetwork->>NeuralNetwork: backwardPass()
        NeuralNetwork->>Optimizer: updateWeights(learningRate)
    end
    NeuralNetwork-->>Main: Trained Model
    deactivate NeuralNetwork

    Main->>Main: evaluateModel(predictions, actuals)
    activate Main
    Main->>Main: computeMSEDenormalized()
    Main->>Main: computeMAEDenormalized()
    Main->>Main: showResults()

    Main->>Main: runPredictionMenu()
    Main->>Main: readUserInput()
    Main->>Main: buildFeatureVector()
    Main->>NeuralNetwork: predict(featureVector)
    NeuralNetwork-->>Main: normalizedPrice
    Main->>Preprocessor: denormalizePrice(normalizedPrice)
    Preprocessor-->>Main: actualPrice (EGP)
    Main->>Main: formatAsEGP(actualPrice)
    Main-->>User: Display Predicted Price
    deactivate Main
```
