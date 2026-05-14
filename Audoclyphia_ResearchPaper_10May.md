

Audoclyphia: Automating Cross-Repository
## Documentation Using Knowledge Graphs
## Daniel Sameh
## ∗
## , Abanob Essam
## ∗
## , Marcelino Maximos
## ∗
## , Youssef Ehab
## ∗
## ,
## Daniel Raafat
## ∗
, Mohammad El-Ramly
## ∗†
## , Mahmoud Ibrahim
## ‡
## , Omar Hesham
## ‡§
## ∗
Faculty of Computers and Artificial Intelligence, Cairo University, Cairo, Egypt
## †
University of London Branch at the European Universities in Egypt
## ‡
Siemens Digital Industries Software, Lifecycle Collaboration Software Segment, Cairo 11835, Egypt
## §
Faculty of Engineering, Ain Shams University, Cairo, Egypt
danielsameh21@gmail.com, abanobessam19@gmail.com, marcelinoebied@gmail.com,
youssefehab12356@gmail.com, danialraafat951@gmail.com, m.elramly@fci-cu.edu.eg,
mahmoud.ibrahim@siemens.com, 2401812@eng.asu.edu.eg, omar.hesham@siemens.com
## †
Mohammad El-Ramly ORCID iD: 0000-0002-5076-3829
Abstract—Synchronizing documentation with rapidly evolving
codebases  remains  a  persistent  bottleneck:  data  from  the  Stack
Overflow  2024  Developer  Survey  indicates  that  78%  of  devel-
opment  teams  report  struggling  with  documentation  debt,  and
64% of developers lose more than four hours per week searching
for  accurate  project  information.  Existing  frameworks  address
this  only  within  single-repository  contexts  and  lack  continuous
synchronization with code evolution. We introduce Audoclyphia,
an AI-powered multi-agent platform that automates documenta-
tion generation and maintenance across complex, cross-repository
projects.   Audoclyphia   constructs   a   unified   Neo4j   Knowledge
Graph  to  semantically  map  cross-repository  dependencies,  em-
ploying  a  LangGraph/LangMem  orchestrator  to  run  parallel
specialized agents that produce READMEs, UML Diagrams, API
Specifications,  Code  Comments,  and  CHANGELOGs.  Treating
documentation as a living asset, Audoclyphia updates the Knowl-
edge Graph on each commit and auto-commits artifacts via Pull
Requests,  leveraging  PR  reviews  as  human-in-the-loop  feedback
to  persist  team  preferences  in  long-term  memory.  Evaluation
via   deterministic   codebase-alignment   heuristics   and   RAGAS-
based  LLM-as-a-judge  metrics  across  twelve  repositories  yields
an overall deterministic score of 0.83 and a composite workflow
score  of  0.88,  demonstrating  strong  artifact  quality  on  indi-
vidual  repositories.  Cross-repository  dependency  propagation—
the  system’s  distinguishing  architectural  capability—is  designed
and  structurally  validated  in  this  work;  end-to-end  empirical
evaluation  across  linked  cross-repository  systems  remains  the
primary  open  item  for  follow-on  work.
Index    Terms—Documentation    debt,    Multi-agent    systems,
Knowledge  graphs,  Cross-repository  knowledge  graphs,  Auto-
mated  documentation  synchronization,  Software  maintainabil-
ity, Generative AI, Event-driven microservices, Cross-repository
codebase  intelligence.
## I.  INTRODUCTION
At  some  point,  most  developers  have  opened  a  README
and found it describing a system that no longer exists—wrong
function  signatures,  removed  dependencies,  reversed  design
decisions that nobody documented. It is a familiar frustration
and,  it  turns  out,  a  surprisingly  expensive  one.  Developers
already spend between 58% and 70% of their working hours
on  program  comprehension  alone  [1];  when  documentation
does not reflect reality, that cost climbs further. Documentation
in  active  projects  can  go  stale  within  30  to  90  days  [2],  and
practitioners consistently identify this as one of their primary
pain  points  [3].  Empirical  analysis  of  open-source  projects
confirms  that  the  problem  spans  correctness,  completeness,
and currency simultaneously [4]—and it is rarely negligence.
Developers  simply  have  no  good  mechanism  for  keeping
documentation  current,  because  writing  it  and  maintaining  it
are  two  different  problems,  and  most  tooling  addresses  only
the first. In cross-repository systems, this compounds further:
a  change  in  one  service  can  quietly  invalidate  descriptions
across several others with nothing in the toolchain noticing.
LLMs have made the generation side easier, but generation
is  no  longer  the  hard  part.  Keeping  what  was  generated
accurate  as  the  system  beneath  it  changes  is—and  current
approaches  offer  little  there.  They  have  no  model  of  how  a
codebase fits together, no awareness of cross-repository depen-
dencies, and no mechanism for detecting when something they
produced  has  gone  out  of  date.  This  paper  describes  Audo-
clyphia, a system we built to address the maintenance side of
this problem rather than just the generation side. The core idea
is to represent the entire project—across repositories, services,
and modules—as a Neo4j knowledge graph [6] that is updated
on  every  commit,  then  generate  and  maintain  documentation
through a multi-agent pipeline with access to that graph. When
code  changes,  the  graph  is  updated,  new  documentation  is
proposed  via  pull  request,  and  reviewer  feedback  is  stored
in  long-term  memory  to  progressively  shape  future  outputs
toward  team  conventions.  The  specific  contributions  of  this
work are:
-  Graph-Based   Knowledge   Representation:   A   Neo4j
knowledge    graph    that    continuously    indexes    cross-
repository structure—dependencies, inheritance, call rela-
tionships—giving the pipeline a system-level view rather
than a file-level one.
-  Multi-AgentDocumentationPipeline:A

## TABLE I
## CAPABILITY COMPARISON ACROSS DOCUMENTATION TOOLS.
Tool  /  SystemAutomationDoc.  Gen.GitHub  UpdatesChatbotDiagram  Gen.Multi-RepoDoc.  Site
Doxygen [15] / Sphinx [16]NoPartialNoNoPartialNoYes
Lucidchart [17]NoNoNoNoYesNoNo
GitHub Copilot [19]NoPartialNoYesNoNoNo
Amazon CodeWhisperer [20]NoPartialNoPartialNoNoNo
Amazon Q Developer [21]NoPartialNoYesNoNoNo
Mintlify [22]PartialYesPartialNoNoNoYes
Swimm [18]PartialPartialPartialNoNoNoYes
CodeWiki [10]NoYesNoNoNoNoYes
DocAgent [9]NoYesNoNoNoNoNo
CodexGraph [11]NoNoNoYesNoNoNo
Prometheus [12]NoNoNoNoNoNoNo
AudoclyphiaYesYesYesYesYesYesNo
Note: Automation: event-triggered updates; Doc.  Gen.: various technical documentation artifacts; GitHub  Updates: automated PR commits; Chatbot:
project Q&A; Diagram  Gen.: UML/Mermaid Diagrams; Multi-Repo: cross-repository synchronization; Doc.  Site: hosted standalone wiki.
LangGraph  [7]/LangMem  [8]  orchestrator  dispatching
parallel   specialized   agents   to   generate   and   verify
READMEs,  UML  diagrams,  API  specifications,  inline
comments,  and  CHANGELOGs,  with  a  Verifier  agent
cross-referencing every output against source code before
committing.
-  Commit-Triggered  Synchronization  with  Preference
Learning:   A   pipeline   that   re-indexes   the   knowledge
graph  on  each  commit,  proposes  updates  via  automated
pull  requests,  and  persists  reviewer  feedback  into  long-
term memory—so documentation evolves with the code-
base rather than being produced once and left to drift.
Our core contribution is the shift from documentation as a
static artifact  to documentation as a living asset. To evaluate
the utility and scientific impact of this approach, we formulate
the following research questions:
-  RQ1  (Quality  and  Fidelity): How effectively does Au-
doclyphia generate and maintain high-fidelity documenta-
tion artifacts (README, API, UML, etc.) that accurately
reflect the evolving state of a multi-repository codebase?
-  RQ2 (Comparative Maintenance): To what extent does
the  commit-triggered  synchronization  approach  mitigate
documentation debt compared to existing snapshot-based
frameworks such as DocAgent [9] and CodeWiki [10]?
-  RQ3 (Architectural Reach): How does the system-level
visibility  provided  by  a  Multi-Repository  Knowledge
Graph (MRKG) improve the identification of architectural
dependencies  compared  to  single-repository  tools  like
CodexGraph [11] and Prometheus [12]?
-  RQ4  (Developer  Productivity):  How  effectively  does
the integration of human-in-the-loop feedback from pull
request reviews reduce manual maintenance overhead and
align documentation with team-specific conventions?
To   support   reproducibility,   access   to   full   experimental
datasets will be provided by the first author upon request.
The  remainder  of  this  paper  is  organized  as  follows.  Sec-
tion  II  provides  the  empirical  background  on  documentation
debt and situates our work within the landscape of graph-based
agents. Section IV details the architecture of the MRKG and
the specialized multi-agent workflows. Section V presents our
evaluation methodology and comparative results, followed by
limitations and future work in Section VI.
## II.  BACKGROUND AND MOTIVATION
Current documentation systems fail to keep pace with mod-
ern  development  for  three  main  reasons:  they  do  not  handle
continuous changes, they are limited to single repositories, and
they are difficult to adapt to different programming languages.
A.  Documentation  Debt  and  Temporal  Decay.
We  define  “documentation  debt”  as  the  technical  and  cog-
nitive complexity created when source code and its documen-
tation are no longer synchronized.  Studies show that 78% of
developers find that outdated information significantly hinders
their daily operations [4], [5]. Existing AI tools like DocAgent
[9] help by generating initial docstrings using Large Language
Models, but they act as “snapshot” generators. Because they do
not have a mechanism to trigger updates when code changes,
the documentation begins to decay immediately after the first
generation.
B.  Cross-Repository  Dependencies.
Modern software systems, particularly those using microser-
vices, are rarely contained within a single repository. We use
the  term  “cross-repository”  to  describe  environments  where
multiple  independent  projects  depend  on  one  another.  Tools
such as CodexGraph [11] use knowledge graphs to map code
structures, but they are technically limited to the boundaries of
a single project. This creates a gap in architectural consistency;
if  a  developer  modifies  a  shared  library,  current  tools  cannot
automatically  propagate  those  changes  to  the  documentation
of dependent services in separate repositories.
C.  The Fragmented Landscape of Documentation Artifacts.
A  major  limitation  in  this  field  is  that  most  tools  focus
on  only  one  type  of  documentation  “artifact”—a  term  we
use  to  describe  any  non-code  file  that  explains  the  system,

such as a README, a diagram, or a changelog. For instance,
some  tools  only  generate  API  specifications  (like  Swagger),
while  others  only  update  inline  comments  or  changelogs.
This forces teams to use a fragmented collection of different
tools  to  maintain  their  knowledge  base.  There  is  a  lack  of
a  unified  system  capable  of  managing  the  full  spectrum  of
documentation,  including  technical  markdowns,  architectural
diagrams, API specs, inline comments, and changelogs, within
a single synchronized workflow.
## D.  System  Extensibility.
Finally,  many  automation  frameworks  are  rigidly  coupled
to specific programming languages. While tools like CodeWiki
[10]  support  several  languages,  they  often  rely  on  hardcoded
parsing  logic  that  is  difficult  to  extend  to  new  tech  stacks.
This  makes  it  challenging  for  organizations  to  maintain  a
consistent documentation standard across diverse projects that
use different languages.
## E.  Audoclyphia’s  Approach.
Audoclyphia  addresses  these  challenges  by  providing  a
unified,   event-driven   platform.   By   using   a   system-level
Knowledge   Graph   [6],   our   platform   tracks   how   changes
in  one  repository  affect  the  entire  documentation  ecosys-
tem.  Unlike  specialized  tools,  Audoclyphia  supports  a  full
range  of  artifacts—including  markdowns,  diagrams,  and  API
specs—ensuring  that  the  entire  documentation  suite  remains
accurate  and  synchronized  on  every  commit  across  multiple
repositories.
## III.  RELATED WORK
Existing  approaches  to  automated  documentation  fall  into
three  categories,  each  covering  part  of  the  problem  but  none
covering all of it.
Traditional   compilers   and   manual   platforms.   Doxy-
gen  [15]  and  Sphinx  [16]  extract  comments  developers  have
already  written—reliable  when  those  comments  exist  and
are  maintained,  but  silent  when  they  do  not  exist.  A  re-
named  method  or  a  removed  parameter  does  not  trigger  any
update.  GitBook  leaves  writing  entirely  to  the  developer.
Lucidchart  [17]  produces  UML  diagrams  manually,  with  no
mechanism  to  detect  when  an  architectural  change  has  made
them incorrect.
Commercial   AI   assistants   and   snippet   generators.
GitHub Copilot [19] and Amazon CodeWhisperer [20] suggest
docstrings and summaries in-editor. Amazon Q Developer [21]
and Swimm [18] extend this toward more structured, project-
aware suggestions, and Mintlify [22] pushes into fuller artifact
generation.  All  of  them  share  the  same  ceiling:  a  developer
triggers  them,  a  snapshot  is  produced,  and  nothing  happens
when  the  code  changes  afterward.  They  also  stop  at  the
repository boundary—a modification in a shared library leaves
the documentation of every dependent service untouched.
Academic  documentation  frameworks.  DocAgent  [9]  is
the closest research analog: a multi-agent pipeline with a built-
in Verifier that generates documentation from an incremental,
topological   view   of   the   codebase.   CodeWiki   [10]   targets
holistic repository-scale documentation, producing a structured
standalone  wiki.  Both  are  single-run,  single-repository  tools.
CodeWiki’s  output  is  physically  decoupled  from  the  source
files the moment it is generated; DocAgent produces a better
snapshot,  but  a  snapshot  still.  Neither  learns  from  developer
feedback or updates when the codebase moves.
Table  I  maps  these  tools  against  the  capabilities  that  ac-
tually  matter  for  continuous,  cross-repository  documentation
maintenance. No existing system covers all six.
Audoclyphia   covers   all   six.   It   models   the   full   project
across repositories as a Neo4j [6] knowledge graph re-indexed
on  every  commit,  runs  specialized  agents  to  generate  and
verify  documentation  artifacts—READMEs,  UML  diagrams,
API  specifications,  inline  comments,  CHANGELOGs—and
injects  them  directly  into  the  repository  via  automated  pull
request. Reviewer feedback is persisted in long-term memory,
progressively  aligning  future  outputs  with  team  conventions.
It  does  not  produce  documentation  once  and  leave  it  to  go
stale—it keeps it synchronized as the codebase changes.
## IV.  AUDOCLYPHIA APPROACH
Audoclyphia  is  built  as  an  event-driven  microservices  ar-
chitecture.  At  its  core  are  two  principal  services—the  In-
dexing  Pipeline  Service  and  the  Multi-Agent  Service—wired
together  with  a  GitHub  Integration  Service,  a  web  platform,
and RabbitMQ handling asynchronous communication across
all components. Persistent storage is split across PostgreSQL
(user profiles, project configurations, repository metadata) and
Neo4j (the cross-repository knowledge graph). Figure 1 gives
a high-level view of how these components fit together.
## A.  Indexing  Phase
The  indexing  pipeline  transforms  a  codebase  into  a  struc-
tured Knowledge Graph (KG) through four sequential phases,
as   shown   in   Figure   2.   The   KG   is   modeled   as   a   prop-
erty  graph  where  nodes  represent  code  entities  (reposito-
ries,  files,  modules,  classes,  interfaces,  functions,  endpoints)
and  edges  encode  structural  and  semantic  relations  (contain-
ment,  dependency,  inheritance,  cross-repository  calls).  Each
node  carries  typed  metadata  and  a  unified  embedding  de-
rived   from   both   source-level   context   and   LLM-generated
summaries—enabling a joint syntactic-semantic representation
within  a  single  graph  without  an  external  vector  store.  The
pipeline first breaks down a root project into its parts (Phase 1),
then it indexes each part on its own (Phase 2), connects them
through cross-repository dependencies (Phase 3), and saves the
fully linked graph (Phase 4).
1)  Repository  Indexing  Process:  Phase  2  transforms  raw
source  files  into  a  repository-scoped,  semantically  enriched
subgraph.  It  operates  on  a  task  snapshot  (added,  modified,
deleted  files),  constructs  structural  and  dependency  relations,
enriches node semantics, and detects high-level modules.
(a) Files Processing. Structural entities and dependency rela-
tions are deterministically extracted from source syntax trees

## Fig. 1.   Overall System Architecture Diagram.
via  static  analysis—distinct  from  the  probabilistic  semantic
inference used in later stages.
1)  File  triage  and  classification.  Dependency  manifests
(e.g., package.json, requirements.txt)   are
converted  into  file  nodes  connected  via  DEPENDS  re-
lations;  source  files  are  tagged  by  language  and  routed
to the correct parser.
2)  Language-aware   parsing,   linking,   and   validation.
A  language-agnostic tree-sitter  layer  (currently
Python, Java, JavaScript; extensible by adding grammars
and  mappings)  extracts  structural  and  code-level  rela-
tions (e.g., USES, INHERITS). Stable URIs are assigned
for  deterministic  entity  tracking  across  runs,  cross-file
references  are  resolved,  and  a  validation  pass  enforces
URI integrity, relation endpoint existence, and duplicate
removal.
3)  Incremental  indexing  (update  mode).  To  keep  things
fast  when  code  changes,  the  system  does  not  re-index
everything from scratch. Instead, it compares new tree-
sitter  output  against  existing  nodes  using  code  hashes,
marks  each  node  as  added,  modified,  or  deleted,  and
drops  stale  outgoing  relations  before  writing  the  new
updates to the graph.
(b)   Nodes   Enrichment.  After  structural  parsing  is  done,
each  node  goes  through  three  enrichment  steps:  semantic
generation, validation, and embedding.
1)  Semantic   generation.   Nodes   are   batched   using   a
topology-aware, token-budget-aware strategy—grouping
structurally related nodes so the LLM receives coherent
local  context,  capped  at  12,000  input  tokens  and  20
nodes  per  batch.  The  LLM  produces  structured  sum-
maries  capturing  each  node’s  semantic  description  and
external interaction signals (e.g., outbound API calls).
2)  Semantic   validation   and   self-correction.  All  sum-
maries undergo an LLM-as-a-judge step using validation
batching—the  judge  evaluates  multiple  summaries  si-
multaneously against  rubrics (truthfulness, conciseness,
structural  context  alignment).  Failed  summaries  trigger
regeneration  with  the  judge’s  critique;  a  strict  ceiling
of  two  retries  is  enforced,  after  which  the  highest-
scoring attempt is used as fallback. This loop is routed
to a lightweight model (e.g., Gemini 2.5 Flash-Lite) to
maintain throughput.
3)  Embedding   generation.   A   unified   768-dimensional
densevectoriscomputedpernodeusing
all-mpnet-base-v2[23]fromacomposite
of  the  node’s  fields,  stored  directly  on  the  node  to
enable similarity-based retrieval from within the graph.
(c)  High-Level  Modules  Detection.  To  expose  architectural
structure beyond individual symbols, the pipeline detects high-
level modules via community detection.
1)  Community  discovery.  The  Louvain  algorithm  parti-
tions  the  graph  into  functional  module  groups.  Repre-
sentatives are selected by computing PageRank central-
ity  within  each  community’s  structural  subgraph;  the
highest-ranked  nodes  are  fed  to  the  LLM  to  generate
the module’s summary.
2)  Cluster  materialization.  Communities  are  written  as
CLUSTER  nodes  with  membership  edges  linking  code
entities  to  their  cluster,  producing  an  explicit  modular
layer over the code graph.
3)  Initialization  vs.  update  handling.  On  initialization,
full community detection runs over the entire repository
graph.  On  update,  changed  nodes  are  assigned  incre-
mentally to existing communities first; full re-clustering
is  triggered  only  when  the  scope  of  changes  exceeds  a
predefined threshold.
2)  Cross-Repo    Linking:The   cross-repository   linking
phase  resolves  integration  dependencies  between  reposito-
ries  in  the  same  project  without  exhaustive  pairwise  com-
parisons.   During   enrichment   (Phase   2.b),   the   LLM   flags
entities   participating   in   external   communications   with   an
is_cross_repo_candidate  attribute  and  extracts  two
interaction   signal   types: outbound_calls   (HTTP/RPC
client  calls)  and inbound_contracts  (API  routes,  mes-
sage queue consumers).
The linking phase then proceeds as follows:
-  CandidateFiltering:Only

is_cross_repo_candidate   nodes   are   retrieved,
separatedintosources(outbound_calls)and
destinations (inbound_contracts).
-  Vector Prefiltering: The interaction signals are encoded
into  dense  embeddings  and  pairwise  cosine  similarity  is
computed  across  candidate  pairs  to  narrow  things  down
before any LLM calls are made.
-  LLM  Validation:  Pairs  that  exceed t = 0.7  (picked
empirically  to  balance  recall  against  LLM  call  cost;  it
is  a  tunable  hyperparameter)  are  passed  to  an  LLM  for
strict  validation.  The  LLM  has  to  find  concrete  inter-
action  matches—identical  URL  paths,  matching  event
topics—not just semantic proximity.
-  Persistence:  Validated  relations  are  stored  in  Neo4j  as
directed  edges,  each  annotated  with  a  confidence  score
and  the  supporting  evidence  the  LLM  used  to  confirm
the link.
B.  The  Multi-Agent  System  Framework
The system is designed as a hierarchical multi-agent frame-
work,  where  specialized  agents  are  orchestrated  to  form  a
collaborative ”team”:
-  System  Overview:  A  central  orchestrator  coordinates  a
suite of specialized agents, enforcing strict boundaries to
ensure each agent operates on specific task.
## •  Agent  Taxonomy  &  Responsibilities:
–  Orchestrator:  The  Orchestrator  functions  as  the
central management unit. Its primary role is to ana-
lyze incoming tasks and route them to the appropriate
specialized  agent,  it  ensures  that  project  goals  are
met efficiently without overlapping responsibilities.
–  DocSynthesizer:  This  agent  acts  as  the  primary
engine  for  document  generation.  It  aggregates  the
necessary  data  and  acts  as  a  specialized  unit  to
compile  the  final  outputs  that  the  other  agents  help
produce.
–  Readme   Agent:  This  agent  specializes  in  trans-
lating  technical  codebase  structures  into  high-level
documentation, translating codebase instructions into
README documents. It starts by querying the cen-
tralized  Knowledge  Graph  to  retrieve  a  high-level
map  of  the  project.  By  pulling  nodes  that  represent
directories,  files,  and  core  dependencies,  it  gathers
an  interconnected  view  of  the  system.  It  then  uses
this context to plan out sections, generate a cohesive
narrative, and safely merge the updates.
–  UML   Diagram   Agent:  This  agent  generate  se-
quence,  architecture,  and  class  diagrams.  Instead  of
just reading flat blocks of text, it queries the Knowl-
edge  Graph  for  structural  nodes  (such  as  classes,
functions,  and  relationships).  It  uses  these  nodes  to
trace  exactly  how  the  system  interacts,  drafts  the
diagram  code  (like  Mermaid.js),  and  enters  a  strict
self-correction loop fixing the syntax.
–  API  Agent:  Extracts  and  documents  endpoints  to
create  API  references.  It  specifically  searches  the
Knowledge Graph for  endpoint nodes, mapping ex-
actly  what  data  a  given  function  node  requires  as
input  and  what  it  returns—it  synthesizes  this  logic
into standard YAML that developers can easily use.
–  Comment  Agent:  Inserts  semantic  and  structural
comments   back   into   code   files.   The   Knowledge
Graph  supplies  the  agent  directly  with  the  specific
file nodes that were updated. Focusing only on these
updated files, the agent examines exactly what code
was added or removed.
–  Changelog Composer: Analyzes git or file changes
to   maintain   logical   version   histories.   It   retrieves
specifically updated files from the Knowledge Graph
to  examine  the  added  or  removed  code  alongside
the  developer’s  commit  message,  evaluates  if  the
modification  is  actually  worth  logging,  and  then
translates  only  those  meaningful  changes  into  clear
release notes.
–  QA  Verifier:  Acts  as  the  final  check  for  the  entire
system.  Its  job  is  to  review  the  work  of  all  other
agents  to  make  sure  everything  is  correct  by  com-
paring the documentation to the actual code.
C.  Coordination  and  State  Management
The   system   relies   on   structured   protocols   to   manage
distributed  tasks  across  agents.  The  underlying  state  ma-
chine  is  built  on  LangGraph,  where  state  flows  are  mapped
across  nodes  using  strictly  typed  boundaries  via  Python’s
typing_extensions.TypedDict—    each    agent    re-
ceives  explicitly  scoped  state  (e.g., QAVerifierState,
DocSynthesizerState)   rather   than   arbitrary   string-
passing.   Complex   outputs   like ModifiedSection   or
ReadmePatch are enforced through Pydantic schemas, guar-
anteeing  schema  conformance  before  any  state  transition  is
permitted. Rather than executing linearly, the orchestrator fans
out  tasks  in  parallel  via  DAG  traversal  across  conditionally
bound  edges,  then  waits  at  synchronous  aggregation  bound-
aries for all sub-agents to resolve before merging results.
## D.  Cognitive  Workflows
Agents  follow  a  structured  ReAct  [24]  ”Think-then-Act”
pattern—repeatedly  retrieving,  verifying,  and  validating—but
all autonomous correction cycles are strictly capped to prevent
unbounded oscillation. The UML Diagram Agent limits render
fix attempts to C
## UML
≤ 3; the Comment Agent caps semantic
check  iterations  at  two.  Upon  hitting  the  ceiling,  the  agent
yields  a  best-effort  fallback  or  skips  the  unresolvable  node
entirely to guarantee forward progress.
E.  Knowledge  Graph  Retrieval  and  Preference  Learning
Agents query the MRKG via Neo4j’s native Graph Data Sci-
ence  capabilities  (e.g., gds.similarity.cosine),  com-
puting   similarities   entirely   within   the   database   engine   to
eliminate theO(N
## 2
) scalar pairing cost. A relevance threshold
(τ = 0.5)  is  enforced  locally  before  accepting  any  structural
match, trimming the candidate surface efficiently.

Fig.  2.    Overview  of  the  indexing  pipeline  service  phase  across  project  initialization,  repository  indexing,  cross-repository  linking,  and  knowledge  graph
writing.
Long-term continuity is handled by LangMem, which accu-
mulates human-in-the-loop feedback from GitHub PR reviews.
Rather than vague signals, each preference is materialized as
a  strongly  typed  record  capturing  positive  or  negative  rein-
forcement,  then  written  to  one  of  three  isolated  namespaces:
user-level  for  personal  styling  choices,  repository-level  for
project-specific consistency, and global-level for organization-
wide alignment across the full cross-repository architecture.
## V.  EVALUATION
We evaluate the multi-agent documentation system through
a  unified  protocol  that  keeps  deterministic  artifact  scoring
and  LLM-as-judge  benchmarking  semantically  close  while
preserving methodological traceability.
## A.  Unified  Evaluation  Tracks
We execute two synchronized tracks:
-  Deterministic  runtime  track:  file-based  evaluator  over
saved artifacts (no runtime LLM calls).
## •  Benchmarktrack:pytest-basedbenchmark
lanesincludingRAGAS/LLM-as-judge[14]
forAPI/README/UMLandknowledgegraph
clustering,alongsideworkflowbenchmarksfor
comments/changelog.   The   benchmark   track   employs
deepseek/deepseek-v3-2   as   the   primary   LLM
judge   and google/gemini-2.5-flash-lite   as
the  generator  model,  accessed  via  OpenRouter.  A  local
fallback Qwen2.5-3B-Instruct)    is    used    when
remote inference is unavailable.
B.  Deterministic  Criteria  and  Metric  Design
Deterministic evaluation is category-specific with a normal-
ized  score  range [0, 1]  and  optional  truthfulness  blending  via
entity existence-ratio against knowledge-graph inventories.
1)  API Documentation Score:
## B
api
## = 0.20T+0.10V +0.15E+0.15D+0.15S+0.10R+0.15P
## (1)
## S
api
## = 0.88B
api
## + 0.12X
api
## (2)
where T  is  top-level  presence, V   OpenAPI  version  validity,
E  endpoint coverage, D  operation density, S  summary ratio,
R  description ratio, P  responses ratio, and X
api
truthfulness
existence-ratio.
2)  README Documentation Score:
## B
readme
## = 0.45C + 0.15B + 0.15H + 0.15R + 0.10L   (3)
## S
readme
## = 0.90B
readme
## + 0.10X
readme
## (4)
where C is section coverage, B code-block presence, H head-
ing  score, R  readability  proxy, L  length  score,  and X
readme
truthfulness existence-ratio.
3)  UML Score with Renderability Gate:
## B
uml
## = 0.30Y + 0.15N + 0.15F + 0.10Q + 0.30V(5)
## S
uml
## = 0.85B
uml
## + 0.15X
uml
## (6)
## S
final
uml
= min(S
uml
, 0.70)  if V < 1.0(7)
with hard renderability cap 0.70 applied when render success
is below 1.0. where Y  is syntax ratio, N  non-empty ratio, F
error-free ratio, Q relation signal ratio, V  SVG render success
ratio, and X
uml
truthfulness existence-ratio.
## 4)  Orchestration Metadata Score:
## S
orch
## = 0.15F + 0.10T + 0.15D + 0.15A
## + 0.15S + 0.10M + 0.10C + 0.10G
## (8)
where F  is field presence, T  task-type validity, D documenta-
tion presence, A cross-artifact consistency, S doc-synth status,
M  metadata presence, C comments-agent status proxy, and G
changelog-agent status proxy.

## 5)  Overall Deterministic Score:
## S
overall
## =
## P
i
w
i
## S
i
## P
i
w
i
## (9)
Default  weights  are:  API 0.30,  README 0.25,  UML 0.20,
orchestration 0.15, and retrieval 0.10, yielding
## P
i
w
i
## = 1.00.
## C.  Embedding  Evaluation
In  our  evaluation,  we  aggregated  the  performance  metrics
across all query subsets to measure the overall effectiveness of
the embedding models. Table II summarizes the results across
27  evaluated  queries,  achieving  a  mean  precision  of  0.7285
and a Mean Reciprocal Rank (MRR) of 1.0000. Notably, the
system  maintained  perfect  precision  at  the  top  rank  (P@1  =
1.0000)  and  an  excellent  Hit  Rate@10  of  1.0000,  indicating
highly relevant initial retrievals across the entire dataset.
## TABLE II
## OVERALL AGGREGATED EMBEDDING EVALUATION METRICS
MetricValue
## Evaluated Queries27
## Mean Precision0.7285
## Mean Recall0.5718
Mean F1-Score0.5965
Mean MRR1.0000
Mean NDCG@100.7989
## Mean Hit Rate@101.0000
## Mean P@11.0000
## Mean P@30.9259
## Mean P@50.8222
## Mean P@100.5704
## Mean R@10.1018
## Mean R@30.2793
## Mean R@50.4094
## Mean R@100.5718
D.  Knowledge  Graph  Quality  and  Cluster  Metrics
To  assess  the  quality  of  the  knowledge  graph  community
structure  (which  informs  the  documentation  context),  each
detected cluster is evaluated using an LLM-as-a-judge proto-
col. The clusters are scored across seven dimensions: member
resolution, coverage, member relatedness, summary alignment,
boundary  precision,  dependency  connectedness,  and  abstrac-
tion consistency. The aggregate cluster score is:
## S
cluster
## = 0.27R + 0.08V + 0.20M
## + 0.08A + 0.12B + 0.12D + 0.13C
## (10)
where R  is  member  resolution, V   coverage, M   member
relatedness, A summary alignment, B  boundary precision, D
dependency connectedness, and C  abstraction consistency.
In  addition  to S
cluster
,  we  report  system-level  unresolved
and  overlap  scores  to  quantify  ambiguity  and  cross-cluster
leakage.
E.  Rubric  Mapping  and  Terminology
Normalized  deterministic  scores  map  to  a  five-level  rubric
scale: very poor, weak, acceptable, good, and excellent. We use
the  following  research  terms  across  both  tracks:  truthfulness,
existence-ratio, retrieval hit-rate family (file/symbol/span), ren-
derability  gate,  confidence  proxy,  cluster  unresolved/overlap
scores, and lifecycle cohort analysis.
## F.  Repository  Evaluation  Corpus
This    evaluation    run    covers    7    repositories    spanning
JavaScript, Java, and Python.
## G.  Results
1)  Knowledge  Graph  Cluster  Evaluation:   To  assess  the
quality of the knowledge graph’s community detection output,
we  evaluate  the  clusters  produced  for  five  repositories  using
an LLM-as-judge protocol using the weighted formulation in
Eq. (10). System-level aggregates are reported in Table III.
## TABLE III
## KNOWLEDGE GRAPH CLUSTER  EVALUATION  RESULTS PER REPOSITORY
RepositoryClusters    Mean Score    Weighted Mean    Confidence
## Fuzzy Logic90.79130.77850.9775
## Genetic Algorithm160.71900.66910.9593
LMS Backend190.74720.73400.9889
## Machine Learning90.79650.79350.9210
## Neural Network140.80530.76480.9607
## Average0.77190.74800.9615
Mean cluster scores range from 0.719 (Genetic Algorithm)
to 0.805 (Neural Network), while weighted means reflect the
effect of cluster size distribution within each repository. Con-
fidence  denotes  the  mean  judge  confidence  across  evaluated
clusters. All five repositories achieve system unresolved scores
at or above 0.99 and system overlap scores of 1.00, indicating
that  the  Louvain-based  community  detection  produces  clus-
ters  with  negligible  ambiguity  and  no  cross-cluster  overlap.
Lower  scores  in  larger  repositories  are  attributable  primarily
to  reduced  summary  alignment  in  clusters  with  high  internal
heterogeneity.
## TABLE IV
## REPOSITORY CORPUS USED IN THIS EVALUATION RUN INCLUDING  BOTH
## INITIALIZATION & UPDATE LIFE-CYCLES
RepositoryPrimary Language
DanEventJavaScript
Fuzzy LogicJava
Genetic AlgorithmJava
LMS BackendJava
Machine LearningPython
Neural NetworkJava
## 2)  Deterministic Runtime Results:
Repositories evaluated: 12. Overall average score: 0.8297.
## TABLE V
## DETERMINISTIC CATEGORY  AVERAGES
CategoryAverage Score
api0.9282
orchestration0.9500
readme0.7953
retrieval0.6775
uml0.8528
The retrieval sub-score of 0.677 is notably lower than API
(0.928) and orchestration (0.950). Recall degrades on reposito-
ries with high symbol density and limited module separation,

where structurally adjacent nodes share high embedding sim-
ilarity.  This  causes  the τ = 0.5  relevance  threshold  to  admit
a  wider  candidate  set  than  is  useful—a  known  limitation  of
density-based retrieval in graphs where community boundaries
are  less  well-defined.  Dynamic  threshold  selection,  tuning τ
per community rather than globally, is a planned next step.
## TABLE VI
## LIFECYCLE COHORT SUMMARY (DETERMINISTIC TRACK)
CohortRepo CountOverall Average
initialize60.8384
update60.8211
3)  Benchmark  Lane  Results:  Benchmark  lanes  were  exe-
cuted  under  one  orchestrated  run  to  keep  agent-level  bench-
marking aligned with deterministic scoring context.
## TABLE VII
## BENCHMARK LANE EXECUTION  SUMMARY
LaneTrackStatusPassedFailedSkippedTime (s)
apiragasllmbenchmarkpassed1200485.18
readmeragasllmbenchmarkpassed10042.51
umlragasllmbenchmarkpassed1800844.88
commentsagentbenchmarkworkflowbenchmarkpassed4009.54
changelogagentbenchmarkworkflowbenchmarkpassed5008.13
## TABLE VIII
## WORKFLOW  BENCHMARK SUMMARY (COMMENTS/CHANGELOG)
AgentStatusPass RatePassedFailed
## Comments Agentpassed1.000040
## Changelog Agentpassed1.000050
Combined workflow pass-rate proxy: 1.0000.
4)  Cross-Model  Comparison  and  Recommendation:   The
latest  multi-model  benchmark  summary  was  used  to  rank
candidate models for deployment guidance.
## TABLE IX
## CROSS-MODEL BENCHMARK COMPARISON
RankModelComp. ScoreWorkflowComm.ChlogPassedFailedSkipped
## 1google/gemini-2.5-flash-lite0.87581.00001.00001.0000310
## 2qwen/qwen-2.5-72b-instruct0.86791.00001.00001.0000310
## 3deepseek/deepseek-v3.20.84961.00001.00001.0000310
## Scoringformula:0.50*workflowcombined+
## 0.20*strict
lanepassrate+0.10*lanehealth+
## 0.15*llm
weightedquality+0.05*speedscore-
## 0.05*timeout
penalty; timeoutpenalty=llmtimeoutlanes/3.
## Basedonthehighestandbestresultfrom
theLLMmodelsevals,wewillusemodel
google/gemini-2.5-flash-lite    with    an    overall
multi-agent composite workflow score of 0.8758.
## VI.  CONCLUSION
Documentation debt is not a problem that better generation
alone   can   close—the   hard   part   is   maintenance,   and   that
requires  a  different  architectural  commitment  than  snapshot-
based tools are built to make. Audoclyphia addresses this by
grounding  documentation  in  a  continuously  updated  cross-
repository  knowledge  graph  and  embedding  the  update  cycle
directly  into  the  commit  workflow.  Deterministic  evaluation
across 12 repositories returned an overall score of 0.83, with
API  and  orchestration  scoring  at  0.93  and  0.95  respectively,
and knowledge graph cluster quality averaging 0.77 with high
confidence across five repositories.
Several limitations deserve explicit acknowledgment. Most
significantly,   the   cross-repository   linking   and   propagation
pipeline  has  not  been  validated  against  ground-truth  inter-
service  dependencies  in  a  real  cross-repository  system.  The
linking  threshold  (t = 0.7)  is  set  empirically  without  sen-
sitivity  analysis.  Preference  learning  calibration  in  realistic
team  settings  with  noisy  PR  feedback  is  an  open  empirical
question. Furthermore, the retrieval sub-system underperforms
relative  to  other  components  (0.677  vs. > 0.90),  pointing
to  a  weakness  in  dense-graph  retrieval.  Finally,  operational
viability regarding cost and latency on high-frequency commit
repositories has not been measured.
## VII.  FUTURE WORK
The  most  pressing  gap  is  the  absence  of  a  genuine  cross-
repository  test;  while  designed  for  cross-repository  depen-
dency  tracking,  our  current  benchmarks  treat  repositories  as
isolated  units.  Validating  end-to-end  behavior—specifically
whether  documentation  in  dependent  services  updates  cor-
rectly   when   upstream   APIs   change—is   the   first   priority.
We  plan  to  instrument  open-source  microservice  monorepos,
manually  annotating  inter-service  dependency  ground  truth
to  report  linking  precision  and  recall  alongside  downstream
documentation quality. All automated metrics also leave room
for  the  kind  of  judgment  they  cannot  fully  capture  on  their
own.
Future  work  will  extend  evaluation  to  real-world  open-
source  cross-repository  projects,  introduce  structured  human-
in-the-loop assessments where developers rate generated arti-
facts  for  accuracy  and  usefulness,  and  study  how  preference
memory calibrates over time in active team settings. We also
plan  to  expand  language  support  beyond  Python,  Java,  and
JavaScript, and investigate dynamic threshold tuning for cross-
repository  linking  to  reduce  reliance  on  empirically  fixed
values.
## ACKNOWLEDGMENT
Siemens  Digital  Industries  Software  for  sponsoring  this
project as part of the Graduation Projects Sponsorship Program
under the supervision of Dr. Ahmed Moro, PhD.
## REFERENCES
[1]  X.  Xia,  L.  Bao,  D.  Lo,  Z.  Xing,  A.  E.  Hassan,  and  S.  Li,  “Measuring
program  comprehension:  a  large-scale  field  study  with  professionals,”
in Proceedings of the 40th International Conference on Software Engi-
neering (ICSE), 2018, p. 584.
[2]  Episteca,  “The  Documentation  Decay  Problem:  Why  Your  Technical
Docs  Are  Outdated,”  Episteca.ai,  Jan.  20,  2025.  [Online].  Available:
https://episteca.ai/blog/documentation-decay/.
[3]  E. Aghajani, C. Nagy, M. Linares-V
## ́
asquez, L. Moreno, G. Bavota, M.
Lanza, and D. C. Shepherd, “Software Documentation: The Practition-
ers’ Perspective,” in Proceedings of the 42nd International Conference
on Software Engineering (ICSE), 2020, pp. 590–601.

[4]  E.  Aghajani,  C.  Nagy,  O.  L.  Vega-M
## ́
arquez,  M.  Linares-V
## ́
asquez,  L.
Moreno,  G.  Bavota,  and  M.  Lanza,  “Software  Documentation  Issues
Unveiled,”  in  Proceedings  of  the  41st  International  Conference  on
Software Engineering (ICSE), 2019, pp. 1199–1210.
[5]  Stack  Overflow,  “2024  Developer  Survey,”  2024.  [Online].  Available:
https://survey.stackoverflow.co/2024/.
[6]  Neo4j, Inc., “Neo4j Graph Database Management System,” 2025. [On-
line]. Available: https://neo4j.com/
[7]  LangChain   Inc.,   “LangGraph:   Building   cyclic   and   stateful   multi-
agentsystems,”2025.[Online].Available:https://langchain-
ai.github.io/langgraph/
[8]  LangChain Inc., “LangMem: A long-term memory layer for AI agents,”
- [Online]. Available: https://langchain-ai.github.io/langmem/
[9]  D. Yang, A. Simoulin, X. Qian, X. Liu, Y. Cao, Z. Teng, and G. Yang,
“DocAgent: A Multi-Agent System for Automated Code Documentation
Generation,”  in  Proceedings  of  the  63rd  Annual  Meeting  of  the  Asso-
ciation  for  Computational  Linguistics  (ACL),  System  Demonstrations,
2025, pp. 460–471.
[10]  A.  N.  Hoang,  M.  Le-Anh,  B.  Le,  and  N.  D.  Q.  Bui,  “CodeWiki:
Automated  Repository-Level  Documentation  at  Scale,”  arXiv  preprint
arXiv:2510.24428, 2025.
[11]  X.  Liu,  B.  Lan,  Z.  Hu,  Y.  Liu,  Z.  Zhang,  F.  Wang,  M.  Shieh,  and
W.  Zhou,  “CODEXGRAPH:  Bridging  Large  Language  Models  and
Code  Repositories  via  Code  Graph  Databases,”  in  Proceedings  of  the
2025 Conference of the North American Chapter of the Association for
Computational Linguistics (NAACL), 2025.
## [12]  Y. Pan, Z. Chen, S. Lu, Z. Chu, X. Li, H. Li, Y. Feng, C. L. Goues, F.
Sarro, M. Monperrus, and H. Ye, “Prometheus: Towards Long-Horizon
Codebase  Navigation  for  Repository-Level  Problem  Solving,”  Proc.
ACM Softw. Eng., vol. 1, no. 1, Jan. 2026.
[13]  D.   Huwiler,   K.   Stockinger,   and   J.   F
## ̈
urst,   “VersionRAG:   Version-
Aware   Retrieval-Augmented   Generation   for   Evolving   Documents,”
arXiv preprint arXiv:2510.02442, 2025.
[14]  S.  Es,  J.  James,  A.  Jauhari,  Praveen  V,  and  S.  Shah,  “Ragas:  Auto-
mated Evaluation of Retrieval Augmented Generation,” 2024. [Online].
Available: https://docs.ragas.io/
[15]  D. van Heesch, “Doxygen: Generate documentation from source code,”
- [Online]. Available: https://www.doxygen.nl/
[16]  Sphinx Documentation Team, “Sphinx: Python Documentation Genera-
tor,” 2024. [Online]. Available: https://www.sphinx-doc.org/
[17]  Lucid  Software  Inc.,  “Lucidchart:  Intelligent  Diagramming  for  Visual
Collaboration,” 2025. [Online]. Available: https://www.lucidchart.com/
[18]  Swimm, “Swimm: Continuous Documentation for Engineering Teams,”
- [Online]. Available: https://swimm.io/
[19]  GitHub,  “GitHub  Copilot:  Your  AI  pair  programmer,”  2025.  [Online].
Available: https://github.com/features/copilot
[20]  AmazonWebServices,“AWSCodeWhisperer:ML-
poweredcoderecommendations,”2024.[Online].Available:
https://docs.aws.amazon.com/codewhisperer/
[21]  Amazon   Web   Services,   “Amazon   Q   Developer:   Generative   AI-
poweredconversationalassistant,”2026.[Online].Available:
https://aws.amazon.com/q/developer/
[22]  Mintlify, “The modern standard for public-facing documentation,” 2025.
[Online]. Available: https://www.mintlify.com/
[23]  N.  Reimers  and  I.  Gurevych,  “Sentence-BERT:  Sentence  Embeddings
using Siamese BERT-Networks,” in Proceedings of the 2019 Conference
on Empirical Methods in Natural Language Processing (EMNLP), 2019.
[24]  S. Yao, J. Zhao, D. Yu, N. Shafran, K. Narasimhan, and Y. Cao, “ReAct:
Synergizing  Reasoning  and  Acting  in  Language  Models,”  in  Proceed-
ings of the 11th International Conference on Learning Representations
## (ICLR), 2023.