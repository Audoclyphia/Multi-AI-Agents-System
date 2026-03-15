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
    box "Neural Network"
        participant NeuralNetwork as "NeuralNetwork"
        participant DenseLayer as "DenseLayer"
        participant InputLayer as "InputLayer"
        participant LossFunction as "LossFunction"
        participant Optimizer as "Optimizer"
        participant WeightInitializer as "WeightInitializer"
    end

    User->>+Main: Execute main()
    note over Main: Load and preprocess dataset
    Main->>+DataLoader: loadCSV(filePath)
    DataLoader-->>-Main: RawDataset
    Main->>+Preprocessor: preprocess(RawDataset)
    Preprocessor-->>-Main: ProcessedDataset
    Main->>+Split: trainTestSplit(ProcessedDataset)
    Split-->>-Main: trainX#59; trainY#59; testX#59; testY (Tensors)

    note over Main: Build and compile network
    Main->>+NeuralNetwork: compile()
    NeuralNetwork->>NeuralNetwork: validate layers
    loop for each layer i from 1
        NeuralNetwork->>+DenseLayer: build(inSize)
        DenseLayer-->>-NeuralNetwork: self
        NeuralNetwork->>+WeightInitializer: initialize(DenseLayer#59; useBias)
        WeightInitializer-->>-NeuralNetwork: initialized DenseLayer
    end
    NeuralNetwork-->>-Main: void

    note over Main: Train network
    Main->>+NeuralNetwork: train(trainX#59; trainY)
    loop for each epoch
        NeuralNetwork->>+InputLayer: forward(trainX)
        InputLayer-->>-NeuralNetwork: output
        loop for each DenseLayer
            NeuralNetwork->>+DenseLayer: forward(output)
            DenseLayer-->>-NeuralNetwork: output
        end
        NeuralNetwork->>+LossFunction: computeError(output#59; trainY)
        LossFunction-->>-NeuralNetwork: lossValue
        NeuralNetwork->>NeuralNetwork: compute gradient
        loop for each layer i from last to 1
            NeuralNetwork->>+DenseLayer: backward(gradient)
            DenseLayer-->>-NeuralNetwork: gradient
            NeuralNetwork->>+Optimizer: update(DenseLayer)
            Optimizer-->>-NeuralNetwork: void
        end
    end
    NeuralNetwork-->>-Main: void

    note over Main: Evaluate and predict
    Main->>+NeuralNetwork: evaluateMSE(testX#59; testY)
    NeuralNetwork->>+NeuralNetwork: predict(testX)
    NeuralNetwork-->>-NeuralNetwork: predictions
    NeuralNetwork->>+LossFunction: computeError(predictions#59; testY)
    LossFunction-->>-NeuralNetwork: mse
    NeuralNetwork-->>-Main: mse

    Main->>+NeuralNetwork: runPredictionMenu()
    loop Interactive menu
        User->>+Main: Provide house features
        Main-->>-User: Request features
        Main->>+NeuralNetwork: predict(featureVector)
        NeuralNetwork-->>-Main: normalizedPrice
        Main->>+Preprocessor: denormalizePrice(normalizedPrice)
        Preprocessor-->>-Main: priceEGP
        Main->>Main: formatEGP(priceEGP)
        Main-->>User: Display predicted price
    end
```
