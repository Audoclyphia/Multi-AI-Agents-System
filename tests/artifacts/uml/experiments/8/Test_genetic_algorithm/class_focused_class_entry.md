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
        }
        class GAConfig {
            <<Class>>
            +populationSize: int
            +mutationRate: double
            +crossoverRate: double
            +maxGenerations: int
        }
        class Optimization {
            <<Class>>
            +MINIMIZE
            +MAXIMIZE
        }
        class GAProgressListener {
            <<Interface>>
            +onGenerationCompleted(int, double)
            +onAlgorithmFinished(Chromosome)
        }
    }

    namespace fcai_sclibrary_ga_chromosome {
        class Chromosome~T~ {
            <<Interface>>
            +copy(): Chromosome~T~
            +length(): int
            +getGenes(): List~T~
            +setGenes(List~T~)
            +getFitness(): double
            +getFitnessFunction(): FitnessFunction~T~
        }
        class FitnessFunction~T~ {
            <<Interface>>
            +evaluate(Chromosome~T~): double
        }
        class InfeasibleCheck~T~ {
            <<Interface>>
            +isInfeasible(Chromosome~T~): boolean
        }
        class Range~T~ {
            <<Class>>
            +lower: T
            +upper: T
        }
        class BinaryChromosome {
            <<Class>>
        }
        class IntegerChromosome {
            <<Class>>
        }
        class FloatingPointChromosome {
            <<Class>>
        }
    }

    namespace fcai_sclibrary_ga_chromosome_factory {
        class ChromosomeFactory~T~ {
            <<Interface>>
            +createRandomChromosome(int, Range~T~, Range~T~, FitnessFunction~T~): Chromosome~T~
        }
        class BinaryChromosomeFactory {
            <<Class>>
            +createRandomChromosome(): Chromosome~Integer~
        }
        class IntegerChromosomeFactory {
            <<Class>>
            +createRandomChromosome(): Chromosome~Integer~
        }
        class FloatingPointChromosomeFactory {
            <<Class>>
            +createRandomChromosome(): Chromosome~Double~
        }
    }

    namespace fcai_sclibrary_ga_operators_selection {
        class SelectionStrategy {
            <<Interface>>
            +select(population): List~Chromosome~
        }
    }

    namespace fcai_sclibrary_ga_operators_crossover {
        class Crossover {
            <<Interface>>
            +cross(Population): Population
        }
    }

    namespace fcai_sclibrary_ga_operators_mutation {
        class Mutation {
            <<Interface>>
            +mutate(Chromosome): void
        }
    }

    namespace fcai_sclibrary_ga_operators_replacement {
        class Replacement {
            <<Interface>>
            +replace(Population, Population): Population
        }
    }

    namespace fcai_sclibrary_usecases_artisticImageApproximation {
        class ArtisticApproximationUI {
            <<Class>>
            +main(String[]): void
            +startGaAction(): void
            +stopGaAction(): void
        }
    }

    GeneticAlgorithmEngine --> GAConfig : uses
    GeneticAlgorithmEngine --> GAProgressListener : notifies
    GeneticAlgorithmEngine --> Chromosome : evolves
    GeneticAlgorithmEngine --> SelectionStrategy : uses
    GeneticAlgorithmEngine --> Crossover : uses
    GeneticAlgorithmEngine --> Mutation : uses
    GeneticAlgorithmEngine --> Replacement : uses

    Chromosome <|-- BinaryChromosome
    Chromosome <|-- IntegerChromosome
    Chromosome <|-- FloatingPointChromosome

    Chromosome --> FitnessFunction : uses
    Chromosome --> InfeasibleCheck : uses
    Chromosome --> Range : uses

    ChromosomeFactory --> Chromosome : creates
    BinaryChromosomeFactory ..|> ChromosomeFactory : implements
    IntegerChromosomeFactory ..|> ChromosomeFactory : implements
    FloatingPointChromosomeFactory ..|> ChromosomeFactory : implements

    ArtisticApproximationUI --> GeneticAlgorithmEngine : controls
    ArtisticApproximationUI --> Chromosome : visualizes
```
