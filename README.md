# BlackTree

[Visit the BlackTree website](https://keuperj.github.io/BlackTree/)

BlackTree is a self-hosted LaTeX workspace for people and MCP agents. Write in a browser, compile a PDF beside the source, and trace a sentence back to the edit that introduced it. Each project has its own Git history. No built-in language model or model-provider credential is required.

![BlackTree workspace showing the demo paper’s file tree, LaTeX source and compiled PDF side by side](docs/assets/workspace.webp)

*The moving-average demo is an editable paper with fictional collaborators, a TikZ figure, and a bibliography.*

## What you can do

- **Write together.** Organize UTF-8 source files in folders and tabs. Save explicit revisions, refresh to see collaborators’ edits, and discuss a selected passage without losing its context.
- **Review a change.** Compare two saved revisions, undo individual changes, or restore a file while preserving the original contributors’ attribution.
- **See who wrote what.** Inspect passage authors, edit events, and declared human input for agent edits. These declarations describe how text entered the document; they are not AI detection.
- **Read the result.** Build `main.tex` in a Docker worker. Jump between source and typeset passages, follow located diagnostics, browse thumbnails, and download the PDF.
- **Work with external agents.** Project-scoped MCP keys give agents access to the same saved source, reviews and build reports. Explicit account delegation is available for dashboard tasks.
- **Manage access and history.** Sign in with GitHub, invite collaborators, clone projects, and optionally publish a project’s complete Git history to a configured GitHub repository.

![Saved source highlighted by contributor, with a legend naming the simulated authors and their declared contributions](docs/assets/provenance.webp)

## Documentation

| If you want to… | Start here |
| --- | --- |
| Write, compile, comment, or review a paper | [User manual](USER.md) |
| Run locally, install on Ubuntu, or operate the service | [Server and administrator guide](SERVER.md) |
| Orient an agent in BlackTree | [Agent entry point](AGENTS.MD) |
| Follow an agent editing or review workflow | [Agent skills](SKILLS.md) |
| Configure an MCP client or look up a tool | [MCP reference](MCP.md) |
| Build or publish the documentation website | [Pages build guide](docs/README.md) |

BlackTree is designed for small shared workspaces. Collaboration uses saved revisions and explicit refresh, not live cursors. GitHub Pages hosts the **documentation only**; the workspace, OAuth callback, MCP endpoint and compiler run on your own HTTPS server.
