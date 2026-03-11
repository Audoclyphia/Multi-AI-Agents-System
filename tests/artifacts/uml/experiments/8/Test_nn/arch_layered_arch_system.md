<!-- repo=repo://AbanobEssam19/Test_nn  variation=arch_layered -->

```mermaid
C4Container
    title System-Level Architecture
    Person(user, "Data Scientist", "Uses the library to build and train neural networks")

    System_Boundary(Test_nn, "Test_nn Neural Network Library") {
        Container(neural_core, "Neural Network Core", "Java", "Manages network lifecycle: forward/backward pass, training")
        Container(layers, "Layers & Activations", "Java", "Implements dense, input layers and activation functions (ReLU, Sigmoid, Tanh, etc.)")
        Container(config, "Configuration", "Java", "Holds network and training configurations (e.g. learning rate, layers)")
        Container(optimization, "Optimization", "Java", "Contains optimizers (e.g. Gradient Descent) and loss functions (MSE, CrossEntropy)")
        Container(initialization, "Weight Initialization", "Java", "Provides strategies like Xavier and Random Uniform")
        Container(tensor_ops, "Tensor Operations", "Java", "Core linear algebra and dimension validation for tensors")
        Container(exceptions, "Error Handling", "Java", "Custom exceptions for training, configuration, and dimension errors")
        Container(usecase_housing, "Egypt Housing Prediction", "Java", "End-to-end use case: data loading, preprocessing, model training")
    }

    Rel_R(user, usecase_housing, "Runs", "Java")
    Rel_D(usecase_housing, neural_core, "Trains model", "In-memory API")
    Rel_D(neural_core, layers, "Uses", "Method calls")
    Rel_D(neural_core, config, "Reads", "Configuration objects")
    Rel_D(neural_core, optimization, "Performs backpropagation with", "Gradients")
    Rel_D(neural_core, initialization, "Initializes weights via", "Strategy pattern")
    Rel_D(neural_core, tensor_ops, "Delegates tensor math to", "Linear algebra")
    Rel_D(neural_core, exceptions, "Throws/handles", "Custom exceptions")
    Rel_D(usecase_housing, config, "Sets up training parameters", "TrainingConfig")
    Rel_D(usecase_housing, tensor_ops, "Processes dataset tensors", "Tensor operations")
```
