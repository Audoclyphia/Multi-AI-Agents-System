<!-- repo=repo://AbanobEssam19/Test_genetic_algorithm  variation=full_3types -->

```mermaid
sequenceDiagram
    autonumber
    %% Sequence diagram for the Genetic Algorithm Engine lifecycle.
    %% This diagram is grounded in the repository context: GeneticAlgorithmEngine.run() method.

    box "User"
        participant User as "User/Client"
    end
    box "GA Engine"
        participant GAEngine as "GeneticAlgorithmEngine"
    end
    box "Operators"
        participant Selection as "SelectionStrategy"
        participant Crossover as "PopulationCrossover"
        participant Mutation as "Mutation"
        participant InfeasibleCheck as "InfeasibleCheck"
        participant Replacement as "Replacement"
    end
    box "Listeners"
        participant Listener as "GAProgressListener"
    end

    User->>+GAEngine: run()
    Note over GAEngine: Loop over generations
    loop For each generation
        GAEngine->>+Selection: select(population, size, fitnessFunction)
        Selection-->>-GAEngine: selectedPopulation
        GAEngine->>+Crossover: crossoverPopulation(selectedPopulation, crossover, rate)
        Crossover-->>-GAEngine: offspringPopulation
        GAEngine->>+Mutation: mutate(chromosome, rate, range)
        Mutation-->>-GAEngine: mutatedChromosome
        alt Infeasibility Check Enabled
            GAEngine->>+InfeasibleCheck: isInfeasible(mutatedChromosome, range)
            InfeasibleCheck-->>-GAEngine: true/false
            opt Mutation Infeasible
                GAEngine->>GAEngine: reject mutation#59; keep original
            end
        end
        GAEngine->>+Replacement: replace(population, offspringPopulation, parentCount)
        Replacement-->>-GAEngine: newPopulation
        GAEngine->>GAEngine: getBestChromosome(newPopulation, optimization)
        GAEngine->>+Listener: onGenerationComplete(generation, bestChromosome)
        Listener-->>-GAEngine:
    end
    GAEngine->>+Listener: onComplete(finalBestChromosome)
    Listener-->>-GAEngine:
    GAEngine-->>-User: finalBestChromosome
```
