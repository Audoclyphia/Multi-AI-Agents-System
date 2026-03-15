<!-- repo=repo://AbanobEssam19/Test_genetic_algorithm  variation=arch_layered -->

```mermaid
C4Container
    title Core Module Architecture
    Person(user, "User", "End user of the genetic algorithm library")

    System_Boundary(ga_system, "Genetic Algorithm Core") {
        Container(chromosome, "Chromosome Module", "Java", "Handles chromosome representations (binary, integer, floating-point) and fitness evaluation")
        Container(operators, "Operators Module", "Java", "Manages genetic operators: selection, crossover, mutation, replacement")
        Container(core_engine, "Core Engine", "Java", "Orchestrates GA lifecycle: configuration, execution, progress tracking")
        Container(factory, "Factory Module", "Java", "Creates chromosomes and operators based on configuration")
    }

    System_Boundary(usecases, "Use Cases") {
        Container(artistic_approx, "Artistic Image Approximation", "Java", "Application of GA to approximate images using shapes")
    }

    Rel_R(user, core_engine, "Configures and runs", "API")
    Rel_D(core_engine, chromosome, "Uses for population", "Genes/Fitness")
    Rel_D(core_engine, operators, "Applies during evolution", "Selection/Crossover/Mutation/Replacement")
    Rel_D(core_engine, factory, "Delegates creation of", "Chromosomes/Operators")
    Rel_D(operators, chromosome, "Modifies", "Genes")
    Rel_L(artistic_approx, chromosome, "Uses shape-based", "Chromosomes")
    Rel_L(artistic_approx, operators, "Customizes", "Mutation")
    Rel_U(artistic_approx, core_engine, "Executes via", "GA Engine")
```
