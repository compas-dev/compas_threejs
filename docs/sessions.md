# State and sessions

Everything a client of the App has is kept in one `State`: its workspaces and the
registries of what they show. This is what lets one App serve several clients, each with
a `State` of its own (sessions).

## State: everything a client has

A `State` holds everything one client of the App has: its workspaces and the registries
that map what the browser refers to (a guid) to the live Python objects. It replaces the
App's `workspaces` dictionary and the `Inbox`'s registries, which kept the same data in
two places.

```mermaid
flowchart LR
    App["App"] --> State
    subgraph State["State"]
        direction TB
        W["workspaces<br/>main, beam_1, ..."]
        R["geometry · materials · metadata<br/>object_actions · brep_viewmeshes"]
        A["buttons · actions"]
    end
    WS["Workspace.add_geometry, add_ui_element, ..."] -- registers into --> State
    Inbox["Inbox: a message from the browser"] -- resolves guids with --> State
```

- Each `Workspace` registers what it shows into its `State` (`workspace.state`).
- The `Inbox` resolves incoming messages with the same `State`. Its old attributes
  (`inbox.geometry_registry`, `inbox.buttons`, ...) are views onto the `State`, so code
  reading them keeps working.
- A `Remote` keeps a `State` of its own.

```python
app = App()
box = Box(1)
app.add_geometry(box)

state = app.main.state
state.geometry[str(box.guid)] is box  # True
app.workspaces is state.workspaces    # True
```

Nothing changes in behaviour: one App still has one `State`, shared by every browser tab.
