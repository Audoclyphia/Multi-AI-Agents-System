<!-- Generated: 20260303_202626 -->

```mermaid
C4Context
    title Architecture Diagram

    Person(user, "User", "Interacts with the system")

    System_Boundary(soft_computing_boundary, "Soft Computing Library") {
        Container(nn_core, "Neural Network Core", "Java", "Core implementation of neural networks, including layers, training, and configuration.")
        Container(activations, "Activation Functions", "Java", "Implements various activation functions (e.g., ReLU, Sigmoid, Tanh).")
        Container(loss_functions, "Loss Functions", "Java", "Implements loss functions (e.g., MSE, Cross-Entropy).")
        Container(optimizers, "Optimizers", "Java", "Implements optimization algorithms (e.g., Gradient Descent).")
        Container(initialization, "Weight Initialization", "Java", "Provides weight initialization strategies (e.g., Random Uniform, Xavier).")
        Container(preprocessing, "Data Preprocessing", "Java", "Handles data preprocessing including normalization, encoding, and transformation.")
        Container(dataset_split, "Dataset Splitter", "Java", "Splits datasets into training and testing subsets.")
        Container(input_output, "Tensor I/O", "Java", "Retrieves input or output data tensors from neural network layers.")
        Container(layer_config, "Layer Configuration", "Java", "Determines output dimensions of neural network layers.")

        Rel(nn_core, activations, "Uses")
        Rel(nn_core, loss_functions, "Uses")
        Rel(nn_core, optimizers, "Uses")
        Rel(nn_core, initialization, "Uses")
        Rel(nn_core, input_output, "Uses")
        Rel(nn_core, layer_config, "Uses")

        Rel(preprocessing, dataset_split, "Uses")
    }

    Rel(user, soft_computing_boundary, "Uses")
```
