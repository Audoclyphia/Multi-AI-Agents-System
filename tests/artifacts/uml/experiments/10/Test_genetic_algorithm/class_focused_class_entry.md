<!-- repo=repo://AbanobEssam19/Test_genetic_algorithm  variation=class_focused -->

```mermaid
classDiagram
    direction TB

    namespace core {
        class GeneticAlgorithmEngine {
            <<Class>>
            +run()$
        }
        class GAConfig {
            <<Class>>
        }
        class GAProgressListener {
            <<Interface>>
        }
        class Optimization {
            <<Enumeration>>
        }
    }

    namespace chromosome {
        class Chromosome {
            <<Interface>>
            +getFitness()
            +getGenes()
            +setGenes()
            +length()
            +copy()
        }
        class FitnessFunction {
            <<Interface>>
        }
        class InfeasibleCheck {
            <<Interface>>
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
        class Range {
            <<Class>>
        }
    }

    namespace chromosome_factory {
        class ChromosomeFactory {
            <<Interface>>
        }
        class BinaryChromosomeFactory {
            <<Class>>
        }
        class IntegerChromosomeFactory {
            <<Class>>
        }
        class FloatingPointChromosomeFactory {
            <<Class>>
        }
    }

    namespace operators {
        class SelectionStrategy {
            <<Interface>>
        }
        class Crossover {
            <<Interface>>
        }
        class Mutation {
            <<Interface>>
        }
        class Replacement {
            <<Interface>>
        }
        class PopulationCrossover {
            <<Class>>
        }
    }

    namespace operators_selection {
        class TournamentSelection {
            <<Class>>
        }
        class RankSelection {
            <<Class>>
        }
        class RouletteWheelSelection {
            <<Class>>
        }
    }

    namespace operators_crossover {
        class SinglePointCrossover {
            <<Class>>
        }
        class NPointCrossover {
            <<Class>>
        }
        class OrderOneCrossover {
            <<Class>>
        }
    }

    namespace operators_mutation {
        class FlipMutation {
            <<Class>>
        }
        class UniformMutation {
            <<Class>>
        }
        class SwapMutation {
            <<Class>>
        }
        class InversionMutation {
            <<Class>>
        }
        class NonUniformMutation {
            <<Class>>
        }
        class PixelMutation {
            <<Class>>
        }
    }

    namespace operators_replacement {
        class GenerationalReplacement {
            <<Class>>
        }
        class ElitistReplacement {
            <<Class>>
        }
        class SteadyStateReplacement {
            <<Class>>
        }
    }

    namespace factory {
        class OperatorFactory {
            <<Interface>>
        }
        class DefaultOperatorFactory {
            <<Class>>
        }
        class BinaryOperatorFactory {
            <<Class>>
        }
        class IntegerOperatorFactory {
            <<Class>>
        }
        class FloatingPointOperatorFactory {
            <<Class>>
        }
    }

    BinaryChromosome ..|> Chromosome
    IntegerChromosome ..|> Chromosome
    FloatingPointChromosome ..|> Chromosome

    BinaryChromosomeFactory ..|> ChromosomeFactory
    IntegerChromosomeFactory ..|> ChromosomeFactory
    FloatingPointChromosomeFactory ..|> ChromosomeFactory

    TournamentSelection ..|> SelectionStrategy
    RankSelection ..|> SelectionStrategy
    RouletteWheelSelection ..|> SelectionStrategy

    SinglePointCrossover ..|> Crossover
    NPointCrossover ..|> Crossover
    OrderOneCrossover ..|> Crossover
    PopulationCrossover ..|> Crossover

    FlipMutation ..|> Mutation
    UniformMutation ..|> Mutation
    SwapMutation ..|> Mutation
    InversionMutation ..|> Mutation
    NonUniformMutation ..|> Mutation
    PixelMutation ..|> Mutation

    GenerationalReplacement ..|> Replacement
    ElitistReplacement ..|> Replacement
    SteadyStateReplacement ..|> Replacement

    DefaultOperatorFactory ..|> OperatorFactory
    BinaryOperatorFactory ..|> OperatorFactory
    IntegerOperatorFactory ..|> OperatorFactory
    FloatingPointOperatorFactory ..|> OperatorFactory

    GeneticAlgorithmEngine ..> GAConfig : uses
    GeneticAlgorithmEngine ..> Chromosome : processes
    GeneticAlgorithmEngine ..> SelectionStrategy : uses
    GeneticAlgorithmEngine ..> Crossover : uses
    GeneticAlgorithmEngine ..> Mutation : uses
    GeneticAlgorithmEngine ..> Replacement : uses
    GeneticAlgorithmEngine ..> GAProgressListener : notifies

    BinaryChromosome ~~~ IntegerChromosome
    IntegerChromosome ~~~ FloatingPointChromosome
    BinaryChromosomeFactory ~~~ IntegerChromosomeFactory
    IntegerChromosomeFactory ~~~ FloatingPointChromosomeFactory
    TournamentSelection ~~~ RankSelection
    RankSelection ~~~ RouletteWheelSelection
    SinglePointCrossover ~~~ NPointCrossover
    NPointCrossover ~~~ OrderOneCrossover
    OrderOneCrossover ~~~ PopulationCrossover
    FlipMutation ~~~ UniformMutation
    UniformMutation ~~~ SwapMutation
    SwapMutation ~~~ InversionMutation
    InversionMutation ~~~ NonUniformMutation
    NonUniformMutation ~~~ PixelMutation
    GenerationalReplacement ~~~ ElitistReplacement
    ElitistReplacement ~~~ SteadyStateReplacement
    DefaultOperatorFactory ~~~ BinaryOperatorFactory
    BinaryOperatorFactory ~~~ IntegerOperatorFactory
    IntegerOperatorFactory ~~~ FloatingPointOperatorFactory
```
