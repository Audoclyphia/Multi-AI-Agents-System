<!-- repo=repo://AbanobEssam19/Test_genetic_algorithm  variation=full_3types -->

```mermaid
sequenceDiagram
    autonumber
    actor User as User
    participant ArtisticApproximationUI as ArtisticApproximationUI
    participant GeneticAlgorithmEngine as GeneticAlgorithmEngine
    participant SelectionStrategy as SelectionStrategy
    participant PopulationCrossover as PopulationCrossover
    participant Crossover as Crossover
    participant Mutation as Mutation
    participant Replacement as Replacement
    participant GAProgressListener as GAProgressListener

    box "UI Layer"
        participant User
        participant ArtisticApproximationUI
    end
    box "GA Engine"
        participant GeneticAlgorithmEngine
    end
    box "GA Operators"
        participant SelectionStrategy
        participant PopulationCrossover
        participant Crossover
        participant Mutation
        participant Replacement
    end
    box "Listeners"
        participant GAProgressListener
    end

    Note over User,ArtisticApproximationUI: User launches the application
    User->>+ArtisticApproximationUI: main()
    ArtisticApproximationUI->>+ArtisticApproximationUI: initUI()

    Note over ArtisticApproximationUI,GeneticAlgorithmEngine: User starts the GA run
    User->>ArtisticApproximationUI: startGA()
    ArtisticApproximationUI->>+GeneticAlgorithmEngine: run()

    GeneticAlgorithmEngine->>+SelectionStrategy: select(population#59; size#59; fitnessFunction)
    SelectionStrategy-->>-GeneticAlgorithmEngine: selectedPopulation
    GeneticAlgorithmEngine->>+PopulationCrossover: crossoverPopulation(selectedPopulation#59; crossover#59; rate)
    PopulationCrossover->>+Crossover: crossover(parent1#59; parent2)
    Crossover-->>-PopulationCrossover: offspring
    PopulationCrossover-->>-GeneticAlgorithmEngine: offspringPopulation

    GeneticAlgorithmEngine->>+Mutation: mutate(chromosome#59; rate#59; range)
    Mutation-->>-GeneticAlgorithmEngine: mutatedChromosome

    GeneticAlgorithmEngine->>+Replacement: replace(parents#59; offspring#59; parentCount)
    Replacement-->>-GeneticAlgorithmEngine: newPopulation

    loop Each Generation
        GeneticAlgorithmEngine->>GeneticAlgorithmEngine: getBestChromosome(population#59; optimization)
        GeneticAlgorithmEngine->>+GAProgressListener: onGenerationComplete(generation#59; bestChromosome)
        GAProgressListener-->>-GeneticAlgorithmEngine: (ack)
    end

    GeneticAlgorithmEngine->>+GAProgressListener: onComplete(finalBestChromosome)
    GAProgressListener-->>-GeneticAlgorithmEngine: (ack)

    GeneticAlgorithmEngine-->>-ArtisticApproximationUI: finalBestChromosome
    ArtisticApproximationUI-->>-User: (Display result)
```
