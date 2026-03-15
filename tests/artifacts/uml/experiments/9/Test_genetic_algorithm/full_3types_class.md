<!-- repo=repo://AbanobEssam19/Test_genetic_algorithm  variation=full_3types -->

```mermaid
classDiagram
    direction TB

    namespace ga_core {
        class GAConfig {
            <<Class>>
            -chromosomeSize: int
            -range: Range
            -fitnessFunction: FitnessFunction
            -chromosomeFactory: ChromosomeFactory
            -infeasibleCheck: InfeasibleCheck
            -populationSize: int
            -generations: int
            -mutationRate: double
            -crossoverRate: double
            -upperLimit: double
            -lowerLimit: double
        }

        class GeneticAlgorithmEngine {
            <<Class>>
            +run() Chromosome
        }

        class GAProgressListener {
            <<Interface>>
        }

        class Optimization {
            <<Enumeration>>
        }
    }

    namespace ga_chromosome {
        class Chromosome {
            <<Interface>>
        }

        class FitnessFunction {
            <<Interface>>
        }

        class InfeasibleCheck {
            <<Interface>>
        }

        class ChromosomeFactory {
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

        class BinaryChromosomeFactory {
            <<Class>>
        }

        class IntegerChromosomeFactory {
            <<Class>>
        }

        class FloatingPointChromosomeFactory {
            <<Class>>
        }

        class Range {
            <<Class>>
        }
    }

    namespace ga_operators {
        class Crossover {
            <<Interface>>
        }

        class Mutation {
            <<Interface>>
        }

        class SelectionStrategy {
            <<Interface>>
        }

        class Replacement {
            <<Interface>>
        }

        class SinglePointCrossover {
            <<Class>>
        }

        class NPointCrossover {
            <<Class>>
        }

        class OrderOneCrossover {
            <<Class>>
        }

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

        class TournamentSelection {
            <<Class>>
        }

        class RouletteWheelSelection {
            <<Class>>
        }

        class RankSelection {
            <<Class>>
        }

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

    namespace ga_factory {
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

    namespace ga_replacement_functions {
        class ReplacementFunction {
            <<Interface>>
        }

        class CutoffFunction {
            <<Class>>
        }

        class MixingFunction {
            <<Class>>
        }
    }

    namespace usecases_artistic {
        class ShapeInfeasibleCheck {
            <<Class>>
        }

        class ArtisticApproximationUI {
            <<Class>>
        }
    }

    BinaryChromosome ..|> Chromosome
    IntegerChromosome ..|> Chromosome
    FloatingPointChromosome ..|> Chromosome

    BinaryChromosomeFactory ..|> ChromosomeFactory
    IntegerChromosomeFactory ..|> ChromosomeFactory
    FloatingPointChromosomeFactory ..|> ChromosomeFactory

    ShapeInfeasibleCheck ..|> InfeasibleCheck

    SinglePointCrossover ..|> Crossover
    NPointCrossover ..|> Crossover
    OrderOneCrossover ..|> Crossover

    FlipMutation ..|> Mutation
    UniformMutation ..|> Mutation
    SwapMutation ..|> Mutation
    InversionMutation ..|> Mutation

    TournamentSelection ..|> SelectionStrategy
    RouletteWheelSelection ..|> SelectionStrategy
    RankSelection ..|> SelectionStrategy

    GenerationalReplacement ..|> Replacement
    ElitistReplacement ..|> Replacement
    SteadyStateReplacement ..|> Replacement

    CutoffFunction ..|> ReplacementFunction
    MixingFunction ..|> ReplacementFunction

    GAConfig --> ChromosomeFactory
    GAConfig --> FitnessFunction
    GAConfig --> InfeasibleCheck
    GeneticAlgorithmEngine ..> GAConfig
    ArtisticApproximationUI ..> GeneticAlgorithmEngine
    ElitistReplacement --> ReplacementFunction

    BinaryChromosome ~~ IntegerChromosome
    IntegerChromosome ~~ FloatingPointChromosome
    BinaryChromosomeFactory ~~ IntegerChromosomeFactory
    IntegerChromosomeFactory ~~ FloatingPointChromosomeFactory
    SinglePointCrossover ~~ NPointCrossover
    NPointCrossover ~~ OrderOneCrossover
    FlipMutation ~~ UniformMutation
    UniformMutation ~~ SwapMutation
    SwapMutation ~~ InversionMutation
    TournamentSelection ~~ RouletteWheelSelection
    RouletteWheelSelection ~~ RankSelection
    GenerationalReplacement ~~ ElitistReplacement
    ElitistReplacement ~~ SteadyStateReplacement
    CutoffFunction ~~ MixingFunction
```
