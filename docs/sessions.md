# Sessions

One running App can serve several clients at once, each with its own data, while `app.py`
and the plugins stay one instance for everyone. Each client is a **session** with its own
**`State`**.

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

## Sessions: a State for each client

A **session** is one client of the App: a browser, with all its tabs, or a `Remote`. Each
session has its own `State`. The App and its plugins stay **one instance for everyone**;
only the session changes.

```mermaid
flowchart TD
    App["App + plugins<br/>one instance, the same code for everyone"]
    App --> SM["app.sessions: SessionManager"]
    SM --> D["default session<br/>everyone's, never expires"]
    SM --> A["session A"]
    SM --> B["session B"]
    A --> SA["State"]
    B --> SB["State"]
    D --> SD["State"]
    SA --> WA1["workspace main"]
    SA --> WA2["workspace beam_1"]
    WA1 --> T1(["tab 1"])
    WA1 --> T2(["tab 2"])
    WA2 --> T3(["tab 3"])
```

| Level | What it is |
|---|---|
| App + plugins | one object each, shared by every session: settings, callbacks, links between plugins |
| `Session` | one client: its id, when it was last seen, its open tabs, and its `State` |
| `State` | everything that client has: workspaces, registries, actions, the plugins' data |
| `Workspace` | one view of that client (`main`, `beam_1`, ...), shown in one or more tabs |
| Connection | one WebSocket; it comes and goes |

A session is not a workspace: it has all the App's features, several workspaces included.

### The default session

There is always a **default session**, which never expires. Until sessions are switched on,
every client is in it, so an App has one `State` as before. What is added outside of any
session (at startup, in `app.py`) goes into the default session's `State` and is
**everyone's**: every session gets the buttons and actions registered there, and a shared
callback runs with the clicking session bound.

### Finding the current session

The App binds a message's session and workspace while it handles it (a `ContextVar`), so
code anywhere below it (a plugin's handler, a UI callback) reaches them without being
handed them:

```python
from compas_threejs.viewer import current_session, current_state, current_workspace

def on_click():
    session = current_session()      # the client whose message this is
    state = current_state()          # session.state
    workspace = current_workspace()  # the tab's workspace
```

Outside of a client's message (at startup, in a thread) these raise `NoSession` rather than
guess: acting on the wrong client's data is worse than an error. `app.sessions.current()`
is the bound session or, outside of one, the default one.

A thread or timer doesn't inherit the binding. Start it with `Session.bind`:

```python
threading.Thread(target=current_session().bind(work)).start()
```

### Where sessions are kept

```mermaid
flowchart LR
    SM["SessionManager<br/>live sessions and their State,<br/>in this process"] -- create, touch, expire --> Store["SessionStore<br/>records: id, created, last seen"]
    Store --- Mem["MemorySessionStore<br/>(default)"]
    Store --- Redis["RedisSessionStore<br/>pip install compas_threejs[sessions]"]
```

A `State` holds live Python objects (geometry, a model), which can't be stored in Redis.
So the **records** of sessions go in a `SessionStore`, which expires them by itself, and
the live sessions stay in the server's memory. A session whose record exists but isn't
live here (the server restarted) starts again with an empty `State`.

```python
app = App(session_store=RedisSessionStore("redis://localhost:6379/0"), session_timeout=30 * 60)
```

`docker compose up -d redis` starts one for development and tests (`docker-compose.yml`).

## Who a message reaches

The open WebSockets are kept by session and by workspace (`ConnectionManager`), so a
message can reach one workspace, one session, or everyone. Messages kept for replay (the
scene, a plugin's state) are kept the same way, and replayed to a tab that connects or
reconnects.

```mermaid
flowchart TB
    subgraph E["everyone: every session, and sessions that start later"]
        subgraph S["one session: every workspace of one browser"]
            subgraph W["one workspace: its tabs"]
                T1(["tab"])
                T2(["tab"])
            end
            W2["another workspace"]
        end
        S2["another session"]
    end
```

**One rule decides the reach:** code that runs while handling a client's message affects
that client's session; code that runs outside of one (at startup, in `attached()`)
affects everyone. What the default session sends is everyone's, so what `app.py` adds at
startup reaches every session, and is replayed to new ones.

| Call | Inside a session | Outside (startup) |
|---|---|---|
| `Workspace.add_geometry(...)`, `send(..., workspace=w)` | that workspace's tabs | that workspace's tabs |
| `Plugin.send_all(...)` | every workspace of this session | everyone |
| `Plugin.notify(..., workspace="all")` | every tab of this session | everyone |

So data that is the same for every client (a clock, a shared feed) is sent from outside a
session: at startup, or from a thread the plugin starts.
