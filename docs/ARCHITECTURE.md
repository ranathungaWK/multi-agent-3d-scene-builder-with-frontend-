# Architecture

Every component of the program, in one picture. The terminal version and the web app version share everything except the
orange group, which exists only in the web app version. Names in bold are the file names in `src/scene_builder/`.

| Colour | Meaning |
|---|---|
| Blue | AI: agents and models. They propose, they never approve |
| White | Plain code |
| Red | The sandbox for code written by AI |
| Green | Checks, measured by plain code |
| Purple | Saved files |
| Orange | Only in the web app version |

```mermaid
%%{init: {"theme":"base","themeVariables":{"fontFamily":"Arial, Liberation Sans, DejaVu Sans, sans-serif","fontSize":"17px","edgeLabelBackground":"#ffffff","lineColor":"#4a4f57","titleColor":"#1d1d1f"},"flowchart":{"wrappingWidth":340,"nodeSpacing":28,"rankSpacing":48,"padding":12}}}%%
flowchart TB
    user(["<b>User</b><br/>writes a scene in plain words"])

    subgraph WEB["<b>1a. Web app: only in the frontend version</b>"]
        direction LR
        pages["<b>Browser pages</b><br/>Start, Scenes, Scene, Settings<br/>three.js 3D viewer"]
        guard["<b>request_guard</b><br/>only this computer,<br/>only our own pages"]
        server["<b>server</b><br/>FastAPI, local address"]
        manager["<b>run_manager</b><br/>starts, stops, resumes:<br/>one process per run"]
        reader["<b>run_reader</b> + <b>run_files</b><br/>read saved runs,<br/>never write"]
        pages --> guard --> server
        server --> manager
        server --> reader
    end

    cli["<b>1b. main: the terminal command, in both versions</b><br/>run, resume, setup-docker, check-sandbox"]

    subgraph CONTROL["<b>2. Orchestration: who works next</b>"]
        controller["<b>run_controller</b><br/>ask, run one agent,<br/>save, repeat"]
        rules["<b>routing_rules</b><br/>refuses impossible<br/>choices only"]
        limits["<b>run_limits</b><br/>40 steps, 300k tokens,<br/>$0.06 per run"]
        best["<b>best_scene</b><br/>keeps the best<br/>version so far"]
        faults["<b>fault_injection</b><br/>float, tear,<br/>missing, api"]
        single["<b>single_agent_runner</b><br/>one model, for the<br/>comparison only"]
        workshop["<b>workshop</b><br/>shared tools: apply plan, build,<br/>assemble, measure, draw"]
        controller --- rules
        controller --- limits
        controller --> workshop
        single --> workshop
        workshop --- best
        workshop --- faults
    end

    subgraph AGENTS["<b>3. AI agents: they propose, never approve</b>"]
        direction LR
        a0["<b>Request reader</b><br/>scene, question<br/>or unclear?"]
        a1["<b>Supervisor</b><br/>next agent<br/>and reason"]
        a2["<b>Planner</b><br/>objects, sizes,<br/>relations"]
        a3["<b>CAD modeller</b><br/>build123d code"]
        a4["<b>Organic modeller</b><br/>list of simple<br/>shapes"]
        a5["<b>Assembler</b><br/>position hints"]
        a6["<b>Visual critic</b><br/>looks at images"]
        a7["<b>Prompt auditor</b><br/>rereads the<br/>prompt only"]
        a0 ~~~ a1 ~~~ a2 ~~~ a3 ~~~ a4 ~~~ a5 ~~~ a6 ~~~ a7
    end

    subgraph MODEL["<b>4. Model client</b>"]
        direction LR
        allowed["<b>allowed_models</b><br/>open-weight Qwen only"]
        spending["<b>spending</b><br/>stops before the limit"]
        router["<b>openrouter</b><br/>retries, backup model"]
        filter["<b>secret_filter</b><br/>removes API keys"]
        recorded["<b>recorded_replies</b><br/>offline tests"]
        allowed ~~~ spending ~~~ router ~~~ filter ~~~ recorded
    end

    qwen[("<b>OpenRouter</b><br/>Qwen4 35B-A3B: routing, planning<br/>Qwen3.8 27B: making, seeing<br/>Qwen3.6 35B-A3B: backup")]

    subgraph BOX["<b>5. Sandbox: no network, files or secrets</b>"]
        review["<b>code_review</b><br/>finds lost parts<br/>before running"]
        probes["<b>safety_probes</b><br/>attack the sandbox<br/>before use"]
        jail["<b>linux_sandbox</b>: bubblewrap<br/><b>docker_sandbox</b>: Windows, Mac"]
        worker["<b>worker</b><br/>runs AI code with build123d,<br/>returns an STL"]
        review --> jail
        probes --> jail
        jail --> worker
    end

    subgraph GEO["<b>6. Geometry: plain code, no AI</b>"]
        direction LR
        conflict["<b>conflict_finder</b><br/>impossible sizes,<br/>smallest fix"]
        organic["<b>organic_mesher</b><br/>blends shapes into<br/>one closed mesh"]
        place["<b>placement</b> + <b>directions</b><br/>exact positions"]
        join["<b>joining</b> + <b>meshes</b><br/>manifold3d, one solid"]
        render["<b>renderer</b><br/>embreex, images<br/>without a GPU"]
        stl["<b>stl_files</b><br/>safe reading<br/>and writing"]
        conflict ~~~ organic ~~~ place ~~~ join ~~~ render ~~~ stl
    end

    subgraph CHECKS["<b>7. Checks: plain code decides pass or fail</b>"]
        direction LR
        c1["<b>Every solid</b><br/>closed_mesh, one_piece,<br/>size, through_holes,<br/>printable, basic_shape"]
        c2["<b>Whole scene</b><br/>contact, overlap, position,<br/>counts_and_spacing"]
        c3["<b>Against the prompt</b><br/>prompt_coverage"]
        c4["<b>Saved file</b><br/>round_trip: load the<br/>STL again"]
        c1 ~~~ c2 ~~~ c3 ~~~ c4
    end

    subgraph SAVE["<b>8. Storage and reporting</b>"]
        direction LR
        journal["<b>run_journal</b><br/>SQLite, saved<br/>after every step"]
        store["<b>object_store</b><br/>good objects are<br/>never rebuilt"]
        paths["<b>safe_paths</b><br/>stays inside the<br/>run folder"]
        trace["<b>trace</b><br/>every model call:<br/>reason, tokens, cost"]
        report["<b>report</b> + <b>results_page</b><br/>checks and 3D page"]
        journal ~~~ store ~~~ paths ~~~ trace ~~~ report
    end

    out[/"<b>runs/name/</b><br/>scene.stl, objects/*.stl, checks.json, images/,<br/>trace.jsonl, report.html, journal.sqlite"/]

    user -->|browser| WEB
    user -->|terminal| cli
    WEB -->|"run_manager starts a process"| cli
    cli --> CONTROL
    CONTROL <-->|"state and images in, typed reply out"| AGENTS
    AGENTS --> MODEL
    MODEL <-->|HTTPS| qwen
    CONTROL -->|"AI-written code"| BOX
    CONTROL -->|"plan, shapes, hints"| GEO
    BOX -->|STL| GEO
    GEO -->|meshes| CHECKS
    CHECKS -->|"measured results: only what failed goes back"| CONTROL
    CONTROL -->|"after every step"| SAVE
    SAVE --> out
    out -.->|"run_reader shows the saved files"| WEB

    classDef person fill:#1d1d1f,stroke:#1d1d1f,color:#ffffff
    classDef web fill:#ffe8d1,stroke:#d9822b,color:#3d2203
    classDef code fill:#ffffff,stroke:#8a8f98,color:#1d1d1f
    classDef ai fill:#dfeaff,stroke:#3b6fd4,color:#0f2a5c
    classDef safe fill:#ffe1e1,stroke:#c94a4a,color:#4d1111
    classDef check fill:#dcf5e3,stroke:#2f9e55,color:#0c3b1c
    classDef file fill:#f1ecff,stroke:#7a5cc9,color:#2b1a5c
    class user person
    class pages,guard,server,manager,reader web
    class cli,controller,rules,limits,best,faults,single,workshop,conflict,organic,place,join,render,stl,allowed,spending,router,filter,recorded code
    class a0,a1,a2,a3,a4,a5,a6,a7,qwen ai
    class review,probes,jail,worker safe
    class c1,c2,c3,c4 check
    class journal,store,paths,trace,report,out file
    style WEB fill:#fff8f0,stroke:#d9822b,stroke-dasharray:5 4
    style CONTROL fill:#fafafa,stroke:#c8ccd2
    style AGENTS fill:#f5f8ff,stroke:#3b6fd4
    style MODEL fill:#fafafa,stroke:#c8ccd2
    style BOX fill:#fff6f6,stroke:#c94a4a
    style GEO fill:#fafafa,stroke:#c8ccd2
    style CHECKS fill:#f4fcf6,stroke:#2f9e55
    style SAVE fill:#f9f7ff,stroke:#7a5cc9
```

If the diagram does not show, open [this picture](images/architecture.png). The source of both diagrams is in
[diagrams/](diagrams/).
