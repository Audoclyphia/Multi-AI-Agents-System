<!-- repo=repo://AbanobEssam19/Test_genetic_algorithm  variation=arch_layered -->

```mermaid
C4Container
    title Container Diagram for Genetic Algorithm Library
    Person(user, "User", "End user interacting with the application")

    System_Boundary(ga_system, "Genetic Algorithm Library") {
        Container(chromosome, "Chromosome Module", "Java", "Handles chromosome representations (binary, integer, floating-point) and fitness evaluation")
        Container(core, "Core Engine", "Java", "Manages GA execution, configuration, and progress tracking")
        Container(operators, "Operators Module", "Java", "Implements selection, crossover, mutation, and replacement strategies")
        Container(factories, "Factories", "Java", "Creates chromosomes and operators based on configuration")
    }

    System_Ext(image_target, "Target Image", "External input for artistic approximation use case")
    System_Ext(ui_output, "UI Renderer", "Displays approximation results to user")

    Rel_D(user, core, "Configures and runs", "API")
    Rel_D(user, ui_output, "Views", "Rendered output")
    Rel_D(core, chromosome, "Uses for solution representation", "Object references")
    Rel_D(core, operators, "Delegates evolutionary operations", "Strategy pattern")
    Rel_D(core, factories, "Instantiates components", "Factory pattern")
    Rel_D(factories, chromosome, "Creates chromosome instances", "Factory method")
    Rel_D(factories, operators, "Creates operator instances", "Factory method")
    Rel_D(chromosome, image_target, "Compares against for fitness", "MSE calculation")
    Rel_R(operators, chromosome, "Modifies during evolution", "Gene manipulation")
    Rel_U(core, ui_output, "Sends progress and results", "Rendering data")
```
