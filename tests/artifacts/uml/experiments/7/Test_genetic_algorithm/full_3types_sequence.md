<!-- repo=repo://AbanobEssam19/Test_genetic_algorithm  variation=full_3types -->

```mermaid
sequenceDiagram
    autonumber
    box "Genetic Algorithm Engine"
        participant Engine as "GeneticAlgorithmEngine"
        participant Config as "GAConfig"
        participant Progress as "GAProgressListener"
    end
    box "Population Management"
        participant ChromosomeFactory as "ChromosomeFactory"
        participant Population as "List<Chromosome>"
    end
    box "Genetic Operators"
        participant Selection as "SelectionStrategy"
        participant Crossover as "Crossover"
        participant Mutation as "Mutation"
        participant Replacement as "Replacement"
    end

    %% Initialization phase
    Engine->>Config: getConfig()
    Engine->>ChromosomeFactory: createInitialPopulation(config)
    ChromosomeFactory-->>Population: return initial population
    Engine->>Progress: onGenerationStarted(0)
    
    %% Evaluate initial population
    loop For each chromosome in population
        Population->>Population: evaluateFitness()
        note over Population: Fitness calculated#59; cached if null
    end
    Engine->>Progress: onFitnessEvaluated()

    %% Evolution loop (one generation shown)
    Engine->>Selection: selectParents(population)
    Selection-->>Engine: return selected parents
    Engine->>Crossover: crossover(parent1, parent2, config.getCrossoverRate())
    alt crossover occurs
        Crossover-->>Engine: return two offspring
        Engine->>Mutation: mutate(offspring, config.getMutationRate(), config.getRange())
        alt mutation occurs
            Mutation-->>Engine: return mutated offspring
        else no mutation
            Mutation-->>Engine: return original offspring
        end
        Engine->>Population: add(offspring)
    else no crossover
        Crossover-->>Engine: return null
        Engine->>Population: add(parent1, parent2)
    end

    Engine->>Replacement: replace(population, offspringList)
    Replacement-->>Engine: return next generation population
    Engine->>Progress: onGenerationCompleted(0)

    note over Engine: Repeat until termination#59; criteria met
```
