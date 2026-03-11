<!-- repo=repo://AbanobEssam19/Test_genetic_algorithm  variation=sequence_flows -->

```mermaid
sequenceDiagram
    autonumber
    box "User Interface"
        participant UI as "ArtisticApproximationUI"
    end
    box "Genetic Algorithm Core"
        participant GAEngine as "GeneticAlgorithmEngine"
        participant Config as "GAConfig"
        participant Progress as "GAProgressListener"
    end
    box "Data & Chromosomes"
        participant ChromosomeFactory as "ChromosomeFactory"
        participant ShapeFactory as "ShapeFactory"
        participant FitnessFunc as "ShapeMSE"
        participant InfeasibleCheck as "ShapeInfeasibleCheck"
        participant Renderer as "ImageRenderer"
    end

    %% Data Ingestion Phase
    UI->>UI: loadImage(targetImagePath)
    note over UI: Ingest target image for approximation

    UI->>ChromosomeFactory: setChromosomeFactory(ShapeFactory)
    UI->>FitnessFunc: setFitnessFunction(ShapeMSE)
    UI->>InfeasibleCheck: setInfeasibleCheck(ShapeInfeasibleCheck)
    note over UI,ChromosomeFactory: Configure GA components with image-specific logic

    UI->>Config: build GAConfig with population size#59; generations#59; mutation rate
    UI->>GAEngine: initialize(Config)
    activate GAEngine
    GAEngine->>+ChromosomeFactory: createInitialPopulation()
    activate ChromosomeFactory
    ChromosomeFactory->>+ShapeFactory: generate random shapes (genes)
    activate ShapeFactory
    ShapeFactory-->>-ChromosomeFactory: return list of Shape chromosomes
    deactivate ShapeFactory
    ChromosomeFactory-->>-GAEngine: return initial population
    deactivate ChromosomeFactory

    %% Transformation Phase (Evolution Loop)
    loop for each generation
        GAEngine->>+FitnessFunc: evaluate population fitness
        activate FitnessFunc
        FitnessFunc->>+Renderer: renderChromosome(currentChromosome)
        activate Renderer
        Renderer-->>-FitnessFunc: return rendered image
        deactivate Renderer
        FitnessFunc->>FitnessFunc: compute MSE vs target image
        FitnessFunc-->>-GAEngine: return fitness scores
        deactivate FitnessFunc

        GAEngine->>+InfeasibleCheck: validate chromosomes
        activate InfeasibleCheck
        InfeasibleCheck-->>-GAEngine: return feasibility status
        deactivate InfeasibleCheck

        GAEngine->>GAEngine: select parents (e.g. TournamentSelection)
        GAEngine->>GAEngine: apply crossover (e.g. OrderOneCrossover)
        GAEngine->>GAEngine: apply mutation (e.g. ShapeMutation)
        GAEngine->>GAEngine: replace population (e.g. ElitistReplacement)
    end

    %% Persistence / Output Phase
    GAEngine->>+Renderer: renderChromosome(bestSolution)
    activate Renderer
    Renderer-->>-GAEngine: return final rendered image
    deactivate Renderer
    GAEngine->>UI: onSolutionFound(bestSolution#59; finalImage)
    UI->>UI: displayResult(finalImage)
    UI->>UI: saveOutputImage(outputPath)
    note over UI: Persist approximated image to file

    UI->>Progress: updateProgress(complete)
    note over Progress: Notify UI of GA completion
    deactivate GAEngine
```
