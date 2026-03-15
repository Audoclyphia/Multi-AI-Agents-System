<!-- repo=repo://AbanobEssam19/Test_genetic_algorithm  variation=full_3types -->

```mermaid
sequenceDiagram
    autonumber
    box "Client"
        participant Client
    end
    box "GA Engine"
        participant GeneticAlgorithmEngine
        participant SelectionStrategy
        participant PopulationCrossover
        participant Crossover
        participant Mutation
        participant InfeasibleCheck
        participant Replacement
    end
    box "Monitoring"
        participant GAProgressListener
    end

    Client->>+GeneticAlgorithmEngine: run()
    GeneticAlgorithmEngine->>GeneticAlgorithmEngine: config.getSelectionStrategy()
    GeneticAlgorithmEngine->>GeneticAlgorithmEngine: config.getCrossover()
    GeneticAlgorithmEngine->>GeneticAlgorithmEngine: config.getMutation()
    GeneticAlgorithmEngine->>GeneticAlgorithmEngine: config.getReplacement()
    GeneticAlgorithmEngine->>GeneticAlgorithmEngine: config.getFitnessFunction()
    GeneticAlgorithmEngine->>GeneticAlgorithmEngine: config.getInfeasibleCheck()
    GeneticAlgorithmEngine->>GeneticAlgorithmEngine: config.getOptimization()
    note over GeneticAlgorithmEngine: Loop for numGenerations

    loop Each Generation
        GeneticAlgorithmEngine->>+SelectionStrategy: select(population, size, fitnessFunction)
        SelectionStrategy-->>-GeneticAlgorithmEngine: selectedPopulation

        GeneticAlgorithmEngine->>+PopulationCrossover: crossoverPopulation(selectedPopulation, crossover, rate)
        PopulationCrossover->>+Crossover: crossover(parents)
        Crossover-->>-PopulationCrossover: offspring
        PopulationCrossover-->>-GeneticAlgorithmEngine: offspringPopulation

        GeneticAlgorithmEngine->>+Mutation: mutate(chromosome, mutationRate, range)
        Mutation-->>-GeneticAlgorithmEngine: mutatedChromosome

        alt InfeasibleCheck configured
            GeneticAlgorithmEngine->>+InfeasibleCheck: isInfeasible(mutatedChromosome, range)
            InfeasibleCheck-->>-GeneticAlgorithmEngine: true/false
        end

        GeneticAlgorithmEngine->>+Replacement: replace(population, offspringPopulation, parentCount)
        Replacement-->>-GeneticAlgorithmEngine: newPopulation

        GeneticAlgorithmEngine->>GeneticAlgorithmEngine: getBestChromosome(population, optimization)
        GeneticAlgorithmEngine->>+GAProgressListener: onGenerationComplete(generation, bestChromosome)
        GAProgressListener-->>-GeneticAlgorithmEngine:
    end

    GeneticAlgorithmEngine->>+GAProgressListener: onComplete(finalBestChromosome)
    GAProgressListener-->>-GeneticAlgorithmEngine:
    GeneticAlgorithmEngine-->>-Client: finalBestChromosome
```
