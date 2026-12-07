Design an agent of your own, write a short design doc for it, build it, deploy it to Google Cloud Run, and present it during the final class.

## What you're building

Pick a user and a problem. Design and build an agent that solves it. There are no limits on what the agent is or does, only that it employs concepts from the class.

Your project must:

1. Come with a design doc (see below).  
2. Use at least three concepts from class, from at least two groups in the concept menu.  
3. Be new work, or build on your Project 1 or 2\. If you build on an earlier project, you have to go well past it. Only what you add for this project is graded.  
4. Be deployed to GCP Cloud Run.  
5. Be presented, live in class on **12/10** or as a recorded video.

***You may notice that the exact requirements are vague. This is by design. The most important part of this assignment is that you're creative with it and that you take risks.***

## Design doc

Write DESIGN.md and commit it to the root of your repo. Start it before you build and update it as your design changes.

### No AI Slop

* Write it by hand without AI. I will verify by running the DESIGN.md through [Pangram](https://www.pangram.com/)  
* [Links to an external site.](https://www.pangram.com/)  
* .  
* Max 1,000 words. I will measure with wc \-w DESIGN.md.

### Sections

The design doc should have six sections:

1. **User story:** A [user story](https://www.mountaingoatsoftware.com/agile/user-stories)  
2. [Links to an external site.](https://www.mountaingoatsoftware.com/agile/user-stories)  
3. describing who your target user is and why they’re using the application. For example, a statement: "As a \[type of user\], I want \[a goal\] so that \[a benefit\]."  
4. **Design:** How the agent works. How does it connect (READ/WRITE) to its data and environment? If there are multiple agents, how do they interact? A diagram is welcome.  
5. **Evaluation:** How you show the agent delivers on the user story. Describe how you would source example tests and judge the behavior of the agent (creating the actual eval dataset and evals is optional).  
6. **Token cost:** Include an estimate of how much the agent costs to run per-task.  
7. **Metrics:** If you were to scale this up to many users, what would you track?  
8. **Risks:** What you were least sure would work, and how it turned out.

## Concept menu

Pick at least three concepts to include in your design, from at least two groups.

*Larger groups come with larger expectations. Here, that means one extra concept per team member (2 team members \=\> 4 concepts, 3 team members \=\> 5 concepts).*

### Tools and Harnesses

* Structured output  
* Guardrails  
* Human-in-the-loop approval  
* RunContext / State  
* Hooks  
* Dynamic instructions  
* Deferred tool loading

### Reasoning

* Inspecting reasoning tokens  
* Dynamic reasoning effort

### Evaluation

* An offline eval suite (a gold or silver dataset with deterministic checks)  
* Model-as-a-judge w/ golden example and/or rubric  
* pass@1, pass@k, pass^k  
* Online evals  
* A write-up on your hill-climbing loop

### Observability

* Tracing w/ OpenTelemetry or another standard hooked into an observability tool like Langfuse

### RAG

* Semantic RAG  
* Reranking  
* Hybrid search  
* Filesystem RAG

### Text2SQL

* Text2SQL  
* Named entity matching  
* Permissions on your data access  
* Generating charts

### Multi-Agent

* Agent-as-tool-call  
* Handoff  
* Parallel fan-out  
* Generator/Critic pattern  
* Router pattern  
* Inbox \+ background agents  
* Deep research

### Memory and Context

* Memory across sessions  
* Context trimming or truncation  
* Context summarization  
* KV-Cache-aware context management

### Coding Agents

* Code execution  
* Running code in a sandbox  
* Including a third-party MCP Server  
* Using your own MCP Server  
* Code-mode tool calling  
* Dynamically loading skills

If you build on an earlier project, your concepts must be new to it, or re-imagine the way you were using them. If you're unsure if your plan is acceptable, open a private message in the Ed Discussion board.

## README

Your README.md should:

* Describe the project and link to the deployed agent.  
* List three tasks for the grader to try. For each, give the exact steps and what the grader should see.  
* List each concept you used and the file where it lives.

