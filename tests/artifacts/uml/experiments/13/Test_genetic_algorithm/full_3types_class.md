<!-- repo=repo://AbanobEssam19/Test_genetic_algorithm  variation=full_3types -->

```mermaid
classDiagram
    direction TB

    namespace chromosome {
        class Chromosome {
            <<Interface>>
            +copy() Chromosome
            +length() int
            +getGenes() List~T~
            +setGenes(List~T~) void
            +getFitness() double
        }
        class IntegerChromosome {
            +IntegerChromosome(List~Integer~)
            +copy() Chromosome
            +getFitness() double
        }
        class BinaryChromosome {
            +BinaryChromosome(List~Integer~)
            +copy() Chromosome
            +getFitness() double
        }
        class FloatingPointChromosome {
            +FloatingPointChromosome(List~Double~)
            +copy() Chromosome
            +getFitness() double
        }
        class FitnessFunction {
            <<Interface>>
            +evaluate(Chromosome) double
        }
        class InfeasibleCheck {
            <<Interface>>
            +isFeasible(Chromosome) boolean
        }
    }

    namespace chromosome_factory {
        class ChromosomeFactory {
            <<Interface>>
            +createRandomChromosome() Chromosome
        }
        class IntegerChromosomeFactory {
            +createRandomChromosome() Chromosome
        }
        class BinaryChromosomeFactory {
            +createRandomChromosome() Chromosome
        }
        class FloatingPointChromosomeFactory {
            +createRandomChromosome() Chromosome
        }
        class Range {
            -lower: double
            -upper: double
        }
    }

    namespace operators {
        class SelectionStrategy {
            <<Interface>>
            +select(List~Chromosome~, int) List~Chromosome~
        }
        class TournamentSelection {
            +select(List~Chromosome~, int) List~Chromosome~
        }
        class RankSelection {
            +select(List~Chromosome~, int) List~Chromosome~
        }
        class Crossover {
            <<Interface>>
            +crossover(Chromosome, Chromosome) List~Chromosome~
        }
        class SinglePointCrossover {
            +crossover(Chromosome, Chromosome) List~Chromosome~
        }
        class NPointCrossover {
            +crossover(Chromosome, Chromosome) List~Chromosome~
        }
        class Mutation {
            <<Interface>>
            +mutate(Chromosome) Chromosome
        }
        class UniformMutation {
            +mutate(Chromosome) Chromosome
        }
        class FlipMutation {
            +mutate(Chromosome) Chromosome
        }
        class Replacement {
            <<Interface>>
            +replace(List~Chromosome~, List~Chromosome~) List~Chromosome~
        }
        class GenerationalReplacement {
            +replace(List~Chromosome~, List~Chromosome~) List~Chromosome~
        }
        class ElitistReplacement {
            +replace(List~Chromosome~, List~Chromosome~) List~Chromosome~
        }
    }

    namespace core {
        class GeneticAlgorithmEngine {
            -config: GAConfig
            +run() List~Chromosome~
        }
        class GAConfig {
            -populationSize: int
            -maxGenerations: int
            -selectionStrategy: SelectionStrategy
            -crossover: Crossover
            -mutation: Mutation
            -replacement: Replacement
        }
        class GAProgressListener {
            <<Interface>>
            +onGenerationComplete(int, Chromosome) void
            +onRunComplete(List~Chromosome~) void
        }
    }

    namespace usecases {
        class ShapeInfeasibleCheck {
            +isFeasible(Chromosome) boolean
        }
        class ShapeMSE {
            +evaluate(Chromosome) double
        }
    }

    IntegerChromosome ..|> Chromosome
    BinaryChromosome ..|> Chromosome
    FloatingPointChromosome ..|> Chromosome

    IntegerChromosomeFactory ..|> ChromosomeFactory
    BinaryChromosomeFactory ..|> ChromosomeFactory
    FloatingPointChromosomeFactory ..|> ChromosomeFactory

    TournamentSelection ..|> SelectionStrategy
    RankSelection ..|> SelectionStrategy

    SinglePointCrossover ..|> Crossover
    NPointCrossover ..|> Crossover

    UniformMutation ..|> Mutation
    FlipMutation ..|> Mutation

    GenerationalReplacement ..|> Replacement
    ElitistReplacement ..|> Replacement

    ShapeInfeasibleCheck ..|> InfeasibleCheck
    ShapeMSE ..|> FitnessFunction

    GeneticAlgorithmEngine --> GAConfig
    GAConfig --> SelectionStrategy
    GAConfig --> Crossover
    GAConfig --> Mutation
    GAConfig --> Replacement
    GeneticAlgorithmEngine ..> GAProgressListener
```
