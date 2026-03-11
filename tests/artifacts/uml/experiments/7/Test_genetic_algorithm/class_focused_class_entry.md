<!-- repo=repo://AbanobEssam19/Test_genetic_algorithm  variation=class_focused -->

```mermaid
classDiagram
    direction TB

    namespace fcai_sclibrary_ga_core {
        class GeneticAlgorithmEngine {
            <<Class>>
            +start(): void
            +stop(): void
            +addProgressListener(GAProgressListener): void
            +setConfig(GAConfig): void
        }
        class GAConfig {
            <<Class>>
            +setPopulationSize(int): void
            +setMutationRate(double): void
            +setCrossoverRate(double): void
            +setOptimization(Optimization): void
        }
        class Optimization {
            <<Class>>
            +MINIMIZE: Optimization
            +MAXIMIZE: Optimization
        }
        class GAProgressListener {
            <<Interface>>
            +onGenerationCompleted(int, double): void
            +onAlgorithmStarted(): void
            +onAlgorithmFinished(): void
        }
    }

    namespace fcai_sclibrary_ga_chromosome {
        class Chromosome~T~ {
            <<Interface>>
            +copy(): Chromosome~T~
            +length(): int
            +getGenes(): List~T~
            +setGenes(List~T~): void
            +getFitness(): double
        }
        class FitnessFunction~T~ {
            <<Interface>>
            +evaluate(Chromosome~T~): double
        }
        class InfeasibleCheck~T~ {
            <<Interface>>
            +isInfeasible(Chromosome~T~): boolean
        }
    }

    namespace fcai_sclibrary_ga_operators_selection {
        class SelectionStrategy~T~ {
            <<Interface>>
            +select(List~Chromosome~T~~): List~Chromosome~T~~
        }
    }

    namespace fcai_sclibrary_ga_operators_crossover {
        class Crossover~T~ {
            <<Interface>>
            +cross(Chromosome~T~, Chromosome~T~): List~Chromosome~T~~
        }
    }

    namespace fcai_sclibrary_ga_operators_mutation {
        class Mutation~T~ {
            <<Interface>>
            +mutate(Chromosome~T~): void
        }
    }

    namespace fcai_sclibrary_ga_operators_replacement {
        class Replacement~T~ {
            <<Interface>>
            +replace(List~Chromosome~T~~, List~Chromosome~T~~): List~Chromosome~T~~
        }
    }

    namespace fcai_sclibrary_usecases_artisticImageApproximation {
        class ArtisticApproximationUI {
            <<Class>>
            +main(String[]): void
            +startGaAction(): void
            +stopGaAction(): void
            +loadImageAction(): void
            +saveImageAction(): void
        }
        class ImageRenderer {
            <<Class>>
            +render(Chromosome): BufferedImage
        }
        class ShapeMSE {
            <<Class>>
            +evaluate(Chromosome): double
        }
    }

    GeneticAlgorithmEngine --> GAConfig : "uses"
    GeneticAlgorithmEngine --> GAProgressListener : "notifies"
    GeneticAlgorithmEngine --> SelectionStrategy : "uses"
    GeneticAlgorithmEngine --> Crossover : "uses"
    GeneticAlgorithmEngine --> Mutation : "uses"
    GeneticAlgorithmEngine --> Replacement : "uses"
    GeneticAlgorithmEngine --> Chromosome : "evolves"
    GeneticAlgorithmEngine --> FitnessFunction : "applies"
    GeneticAlgorithmEngine --> InfeasibleCheck : "applies"

    ArtisticApproximationUI --> GeneticAlgorithmEngine : "controls"
    ArtisticApproximationUI --> ImageRenderer : "uses"
    ArtisticApproximationUI --> ShapeMSE : "uses"

    Chromosome <|-- BinaryChromosome
    Chromosome <|-- IntegerChromosome
    Chromosome <|-- FloatingPointChromosome

    FitnessFunction <|-- ShapeMSE
```
