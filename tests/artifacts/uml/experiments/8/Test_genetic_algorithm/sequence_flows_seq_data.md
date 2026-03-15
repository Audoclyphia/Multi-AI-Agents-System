<!-- repo=repo://AbanobEssam19/Test_genetic_algorithm  variation=sequence_flows -->

```mermaid
sequenceDiagram
    autonumber
    box "User Interface"
        participant UI as "ArtisticApproximationUI"
    end
    box "GA Core Engine"
        participant Engine as "GeneticAlgorithmEngine"
        participant Config as "GAConfig"
        participant Progress as "GAProgressListener"
    end
    box "Chromosome & Fitness"
        participant ChromosomeFactory as "ChromosomeFactory"
        participant Fitness as "FitnessFunction"
        participant Infeasible as "InfeasibleCheck"
    end
    box "Genetic Operators"
        participant Selection as "SelectionStrategy"
        participant Crossover as "Crossover"
        participant Mutation as "Mutation"
        participant Replacement as "Replacement"
    end

    UI->>Engine: startOptimization(config)
    activate Engine

    Engine->>Config: loadConfiguration()
    Config-->>Engine: return config parameters

    Engine->>ChromosomeFactory: createInitialPopulation()
    activate ChromosomeFactory
    ChromosomeFactory-->>Engine: return List<Chromosome>
    deactivate ChromosomeFactory

    loop For each generation
        Engine->>Engine: evaluatePopulationFitness()
        activate Engine
        loop For each Chromosome
            Engine->>Fitness: evaluate(chromosome, range)
            Fitness-->>Engine: return fitness value
            Engine->>Infeasible: isInfeasible(chromosome, range)
            Infeasible-->>Engine: return boolean
        end
        deactivate Engine

        Engine->>Selection: selectParents(population)
        activate Selection
        Selection-->>Engine: return parent pool
        deactivate Selection

        Engine->>Crossover: apply(population)
        activate Crossover
        Crossover-->>Engine: return offspring
        deactivate Crossover

        Engine->>Mutation: apply(offspring)
        activate Mutation
        Mutation-->>Engine: return mutated offspring
        deactivate Mutation

        Engine->>Replacement: replace(population, offspring)
        activate Replacement
        Replacement-->>Engine: return next generation
        deactivate Replacement

        Engine->>Progress: onGenerationComplete(status)
    end

    Engine-->>UI: return best solution
    deactivate Engine
```
