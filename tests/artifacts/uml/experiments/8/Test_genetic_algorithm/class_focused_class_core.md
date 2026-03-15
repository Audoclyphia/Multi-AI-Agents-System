<!-- repo=repo://AbanobEssam19/Test_genetic_algorithm  variation=class_focused -->

```mermaid
classDiagram
    direction TB

    namespace chromosome {
        class Chromosome {
            <<Interface>>
            +copy(): Chromosome~T~
            +length(): int
            +getGenes(): List~T~
            +setGenes(List~T~): void
            +getFitness(): double
        }

        class BinaryChromosome {
            -genes: List~Integer~
            -fitnessFunction: FitnessFunction~Integer~
            -fitness: Double
            -range: Range~Integer~
            +copy(): Chromosome~Integer~
            +length(): int
            +getGenes(): List~Integer~
            +setGenes(List~Integer~): void
            +getFitness(): double
        }

        class IntegerChromosome {
            -genes: List~Integer~
            -fitnessFunction: FitnessFunction~Integer~
            -fitness: Double
            -range: Range~Integer~
            +copy(): Chromosome~Integer~
            +length(): int
            +getGenes(): List~Integer~
            +setGenes(List~Integer~): void
            +getFitness(): double
        }

        class FloatingPointChromosome {
            -genes: List~Double~
            -fitnessFunction: FitnessFunction~Double~
            -fitness: Double
            -range: Range~Double~
            +copy(): Chromosome~Double~
            +length(): int
            +getGenes(): List~Double~
            +setGenes(List~Double~): void
            +getFitness(): double
        }
    }

    namespace chromosome_factory {
        class ChromosomeFactory {
            <<Interface>>
            +createRandomChromosome(int, Range~T~, Range~T~, FitnessFunction~T~): Chromosome~T~
        }

        class BinaryChromosomeFactory {
            +createRandomChromosome(int, Range~Integer~, Range~Integer~, FitnessFunction~Integer~): Chromosome~Integer~
        }

        class IntegerChromosomeFactory {
            +createRandomChromosome(int, Range~Integer~, Range~Integer~, FitnessFunction~Integer~): Chromosome~Integer~
        }

        class FloatingPointChromosomeFactory {
            +createRandomChromosome(int, Range~Double~, Range~Double~, FitnessFunction~Double~): Chromosome~Double~
        }
    }

    namespace core {
        class GeneticAlgorithmEngine {
            -config: GAConfig
            -progressListener: GAProgressListener
            +run(): void
            +stop(): void
        }

        class GAConfig {
            -populationSize: int
            -maxGenerations: int
            -mutationRate: double
            -crossoverRate: double
        }

        class GAProgressListener {
            <<Interface>>
            +onGenerationComplete(int, double)
            +onAlgorithmFinished(Chromosome~T~)
        }

        class Optimization {
            <<Enumeration>>
            MINIMIZE
            MAXIMIZE
        }
    }

    namespace operators_selection {
        class SelectionStrategy {
            <<Interface>>
            +select(List~Chromosome~T~~, FitnessFunction~T~): List~Chromosome~T~~
        }

        class TournamentSelection {
            +select(List~Chromosome~T~~, FitnessFunction~T~): List~Chromosome~T~~
        }

        class RouletteWheelSelection {
            +select(List~Chromosome~T~~, FitnessFunction~T~): List~Chromosome~T~~
        }

        class RankSelection {
            +select(List~Chromosome~T~~, FitnessFunction~T~): List~Chromosome~T~~
        }
    }

    namespace operators_crossover {
        class Crossover {
            <<Interface>>
            +crossover(Chromosome~T~, Chromosome~T~): List~Chromosome~T~~
        }

        class SinglePointCrossover {
            +crossover(Chromosome~T~, Chromosome~T~): List~Chromosome~T~~
        }

        class NPointCrossover {
            +crossover(Chromosome~T~, Chromosome~T~): List~Chromosome~T~~
        }

        class OrderOneCrossover {
            +crossover(Chromosome~T~, Chromosome~T~): List~Chromosome~T~~
        }
    }

    namespace operators_mutation {
        class Mutation {
            <<Interface>>
            +mutate(Chromosome~T~): void
        }

        class FlipMutation {
            +mutate(Chromosome~T~): void
        }

        class UniformMutation {
            +mutate(Chromosome~T~): void
        }

        class SwapMutation {
            +mutate(Chromosome~T~): void
        }

        class InversionMutation {
            +mutate(Chromosome~T~): void
        }

        class NonUniformMutation {
            +mutate(Chromosome~T~): void
        }
    }

    namespace operators_replacement {
        class Replacement {
            <<Interface>>
            +replace(List~Chromosome~T~~, List~Chromosome~T~~): List~Chromosome~T~~
        }

        class GenerationalReplacement {
            +replace(List~Chromosome~T~~, List~Chromosome~T~~): List~Chromosome~T~~
        }

        class ElitistReplacement {
            +replace(List~Chromosome~T~~, List~Chromosome~T~~): List~Chromosome~T~~
        }

        class SteadyStateReplacement {
            +replace(List~Chromosome~T~~, List~Chromosome~T~~): List~Chromosome~T~~
        }
    }

    class FitnessFunction {
        <<Interface>>
        +evaluate(Chromosome~T~, Range~T~): double
    }

    class Range~T~ {
        -lower: T
        -upper: T
        +getLower(): T
        +getUpper(): T
    }

    class InfeasibleCheck {
        <<Interface>>
        +isInfeasible(Chromosome~T~): boolean
    }

    %% Inheritance relationships
    Chromosome <|-- BinaryChromosome
    Chromosome <|-- IntegerChromosome
    Chromosome <|-- FloatingPointChromosome

    ChromosomeFactory <|-- BinaryChromosomeFactory
    ChromosomeFactory <|-- IntegerChromosomeFactory
    ChromosomeFactory <|-- FloatingPointChromosomeFactory

    SelectionStrategy <|-- TournamentSelection
    SelectionStrategy <|-- RouletteWheelSelection
    SelectionStrategy <|-- RankSelection

    Crossover <|-- SinglePointCrossover
    Crossover <|-- NPointCrossover
    Crossover <|-- OrderOneCrossover

    Mutation <|-- FlipMutation
    Mutation <|-- UniformMutation
    Mutation <|-- SwapMutation
    Mutation <|-- InversionMutation
    Mutation <|-- NonUniformMutation

    Replacement <|-- GenerationalReplacement
    Replacement <|-- ElitistReplacement
    Replacement <|-- SteadyStateReplacement

    %% Association and usage relationships
    GeneticAlgorithmEngine --> GAConfig : uses
    GeneticAlgorithmEngine --> GAProgressListener : notifies
    GeneticAlgorithmEngine --> SelectionStrategy : uses
    GeneticAlgorithmEngine --> Crossover : uses
    GeneticAlgorithmEngine --> Mutation : uses
    GeneticAlgorithmEngine --> Replacement : uses

    BinaryChromosomeFactory --> Range : uses
    IntegerChromosomeFactory --> Range : uses
    FloatingPointChromosomeFactory --> Range : uses

    BinaryChromosome --> FitnessFunction : uses
    IntegerChromosome --> FitnessFunction : uses
    FloatingPointChromosome --> FitnessFunction : uses

    BinaryChromosome --> InfeasibleCheck : optional
    IntegerChromosome --> InfeasibleCheck : optional
    FloatingPointChromosome --> InfeasibleCheck : optional
```
