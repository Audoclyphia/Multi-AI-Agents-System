<!-- repo=repo://AbanobEssam19/Test_genetic_algorithm  variation=full_3types -->

```mermaid
C4Container
    title Architecture Diagram
    Person(user, "User", "End user of the application")

    System_Boundary(ga_system, "Genetic Algorithm Library") {
        Container(chromosome, "Chromosome Module", "Java", "Binary, Integer, FloatingPoint chromosomes with fitness evaluation")
        Container(fitness, "Fitness & Feasibility", "Java", "FitnessFunction and InfeasibleCheck for constraints")
        Container(operators, "Genetic Operators", "Java", "Selection, Crossover, Mutation, Replacement strategies")
        Container(factory, "Factory Module", "Java", "ChromosomeFactory and OperatorFactory implementations")
        Container(core, "Core Engine", "Java", "GA execution via GeneticAlgorithmEngine and GAConfig")
    }

    System_Boundary(usecase_system, "Artistic Image Approximation") {
        Container(ui, "ArtisticApproximationUI", "Java", "UI for image approximation")
        Container(image_processing, "Image Renderer & Shapes", "Java", "Renders shapes and computes MSE via ShapeMSE")
        Container(shape_mutation, "Shape Mutation", "Java", "ShapeMutation for shape-based chromosomes")
    }

    Rel_R(user, ui, "Uses", "UI Interaction")
    Rel_D(ui, core, "Configures and starts", "GA Execution")
    Rel_D(core, factory, "Uses to create", "Chromosomes & Operators")
    Rel_D(factory, chromosome, "Instantiates", "Chromosome Types")
    Rel_D(core, operators, "Applies during evolution", "Genetic Operators")
    Rel_D(operators, chromosome, "Modifies", "Genetic Data")
    Rel_D(fitness, chromosome, "Evaluates", "FitnessFunction")
    Rel_U(chromosome, fitness, "Provides solution for", "Feasibility Check")
    Rel_D(image_processing, fitness, "Computes MSE as", "Fitness Input")
    Rel_D(shape_mutation, operators, "Extends mutation for", "Shape Mutation Strategy")
    Rel_R(ui, image_processing, "Displays result", "Rendered Image")
```
