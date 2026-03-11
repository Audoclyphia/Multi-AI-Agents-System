<!-- repo=repo://AbanobEssam19/Test_genetic_algorithm  variation=full_3types -->

```mermaid
sequenceDiagram
    autonumber
    box "Genetic Algorithm Engine"
        participant Engine as GeneticAlgorithmEngine
        participant Selection as SelectionStrategy
        participant Crossover as PopulationCrossover
        participant Mutation as Mutation
        participant Replacement as Replacement
        participant Listener as GAProgressListener
    end
    box "Chromosome Domain"
        participant Chromosome as Chromosome
        participant Fitness as FitnessFunction
        participant Check as InfeasibleCheck
    end

    Note over Engine: Initialization Phase
    Engine->>Fitness: getFitnessFunction
    Engine->>Chromosome: createRandomChromosome
    loop for each individual in population
        Engine->>Chromosome: createRandomChromosome(size#59; range#59; fitnessFunction)
    end

    Note over Engine: Main Generational Loop
    loop for each generation
        Engine->>Selection: select(population#59; size#59; fitnessFunction)
        Selection-->>Engine: selectedPopulation
        Engine->>Crossover: crossoverPopulation(selectedPopulation#59; crossover#59; rate)
        Crossover-->>Engine: offspringPopulation
        par for each offspring
            Engine->>Mutation: mutate(chromosome#59; mutationRate#59; range)
            Mutation-->>Engine: mutatedChromosome
            alt mutatedChromosome != null AND infeasibleCheck != null
                Engine->>Check: isInfeasible(mutatedChromosome#59; range)
                Check-->>Engine: true/false
                opt isInfeasible == true
                    Note over Engine: reject infeasible mutation
                end
            end
        end
        Engine->>Replacement: replace(population#59; offspringPopulation#59; parentCount)
        Replacement-->>Engine: newPopulation
        Engine->>Engine: getBestChromosome(population#59; optimization)
        Engine->>Listener: onGenerationComplete(generation#59; bestChromosome)
    end

    Note over Engine: Algorithm Completion
    Engine->>Listener: onComplete(finalBestChromosome)
    Listener-->>Engine: (callback)
```
