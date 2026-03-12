<!-- repo=repo://AbanobEssam19/Test_genetic_algorithm  variation=full_3types -->

```mermaid
classDiagram
    direction TB

    %% Core GA Framework
    namespace ga_core {
        class Chromosome {
            <<Interface>>
            +getFitness() double
            +getGenes() List~Object~
            +setGenes(List~Object~) void
            +length() int
            +copy() Chromosome
        }

        class FitnessFunction {
            <<Interface>>
            +evaluate(Chromosome) double
        }

        class InfeasibleCheck {
            <<Interface>>
            +isFeasible(Chromosome) boolean
        }

        class GeneticAlgorithmEngine {
            +run() void
            +getBestChromosome() Chromosome
        }

        class GAConfig {
            +populationSize int
            +maxGenerations int
            +crossoverRate double
            +mutationRate double
        }

        class GAProgressListener {
            <<Interface>>
            +onGenerationComplete(int, Chromosome) void
            +onAlgorithmComplete() void
        }
    }

    %% Chromosome Implementations
    namespace chromosome_impl {
        class IntegerChromosome {
            -genes List~Integer~
            -fitness double
            +getFitness() double
            +getGenes() List~Integer~
            +setGenes(List~Integer~) void
        }

        class BinaryChromosome {
            -genes List~Integer~
            -fitness double
            +getFitness() double
            +getGenes() List~Integer~
            +setGenes(List~Integer~) void
        }

        class FloatingPointChromosome {
            -genes List~Double~
            -fitness double
            +getFitness() double
            +getGenes() List~Double~
            +setGenes(List~Double~) void
        }
    }

    %% Genetic Operators
    namespace operators {
        class Crossover {
            <<Interface>>
            +crossover(Chromosome, Chromosome) List~Chromosome~
        }

        class Mutation {
            <<Interface>>
            +mutate(Chromosome) Chromosome
        }

        class SelectionStrategy {
            <<Interface>>
            +select(List~Chromosome~) Chromosome
        }

        class Replacement {
            <<Interface>>
            +replace(List~Chromosome~, List~Chromosome~) List~Chromosome~
        }

        class SinglePointCrossover {
            +crossover(Chromosome, Chromosome) List~Chromosome~
        }

        class NPointCrossover {
            +crossover(Chromosome, Chromosome) List~Chromosome~
        }

        class OrderOneCrossover {
            +crossover(Chromosome, Chromosome) List~Chromosome~
        }

        class FlipMutation {
            +mutate(Chromosome) Chromosome
        }

        class UniformMutation {
            +mutate(Chromosome) Chromosome
        }

        class SwapMutation {
            +mutate(Chromosome) Chromosome
        }

        class InversionMutation {
            +mutate(Chromosome) Chromosome
        }

        class NonUniformMutation {
            +mutate(Chromosome) Chromosome
        }

        class PixelMutation {
            +mutate(Chromosome) Chromosome
        }

        class TournamentSelection {
            +select(List~Chromosome~) Chromosome
        }

        class RouletteWheelSelection {
            +select(List~Chromosome~) Chromosome
        }

        class RankSelection {
            +select(List~Chromosome~) Chromosome
        }

        class GenerationalReplacement {
            +replace(List~Chromosome~, List~Chromosome~) List~Chromosome~
        }

        class ElitistReplacement {
            +replace(List~Chromosome~, List~Chromosome~) List~Chromosome~
        }

        class SteadyStateReplacement {
            +replace(List~Chromosome~, List~Chromosome~) List~Chromosome~
        }
    }

    %% Use Case
    namespace usecase {
        class ShapeInfeasibleCheck {
            +isFeasible(Chromosome) boolean
        }

        class ShapeMutation {
            +mutate(Chromosome) Chromosome
        }
    }

    %% Inheritance/Implementation Relationships
    IntegerChromosome ..|> Chromosome
    BinaryChromosome ..|> Chromosome
    FloatingPointChromosome ..|> Chromosome

    ShapeInfeasibleCheck ..|> InfeasibleCheck
    ShapeMutation ..|> Mutation

    SinglePointCrossover ..|> Crossover
    NPointCrossover ..|> Crossover
    OrderOneCrossover ..|> Crossover

    FlipMutation ..|> Mutation
    UniformMutation ..|> Mutation
    SwapMutation ..|> Mutation
    InversionMutation ..|> Mutation
    NonUniformMutation ..|> Mutation
    PixelMutation ..|> Mutation

    TournamentSelection ..|> SelectionStrategy
    RouletteWheelSelection ..|> SelectionStrategy
    RankSelection ..|> SelectionStrategy

    GenerationalReplacement ..|> Replacement
    ElitistReplacement ..|> Replacement
    SteadyStateReplacement ..|> Replacement

    %% Core Engine Dependencies
    GeneticAlgorithmEngine --> GAConfig
    GeneticAlgorithmEngine --> FitnessFunction
    GeneticAlgorithmEngine --> SelectionStrategy
    GeneticAlgorithmEngine --> Crossover
    GeneticAlgorithmEngine --> Mutation
    GeneticAlgorithmEngine --> Replacement
    GeneticAlgorithmEngine --> Chromosome
    GeneticAlgorithmEngine ..> GAProgressListener
```
