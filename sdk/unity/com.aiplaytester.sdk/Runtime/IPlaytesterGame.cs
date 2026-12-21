using System.Collections.Generic;
using UnityEngine;

namespace AiPlaytester
{
    /// <summary>
    /// What a game provides so the AI Playtester can drive it. The SDK does the rest: the protocol server,
    /// lockstep time, frame capture, FPS, and collecting logged errors and emitted events.
    /// All methods are called on the main thread, while the game is paused between agent requests.
    /// </summary>
    public interface IPlaytesterGame
    {
        string GameName { get; }

        /// <summary>Action names the agent may send, e.g. "forward", "jump", "interact".</summary>
        IList<string> Actions { get; }

        /// <summary>Named debug start points (checkpoints) the agent may reset to.</summary>
        IList<string> Teleports { get; }

        /// <summary>Named areas the game reports in state["zone"].</summary>
        IList<string> Zones { get; }

        /// <summary>Ids of seeded bugs this build can switch on (benchmarking only; return none in a real game).</summary>
        IList<int> BugIds { get; }

        void SetBugs(IList<int> ids);

        /// <summary>Restart play at a teleport (or the normal spawn when null). Must be synchronous.</summary>
        void ResetGame(string checkpoint, int seed);

        /// <summary>Apply an action. The SDK then runs the requested number of frames.</summary>
        void BeginStep(string action);

        /// <summary>Called after the step's frames ran, before the state is read.</summary>
        void EndStep();

        /// <summary>Fill at least x y z yaw grounded zone. Optional: vel, inside_geometry, contacts, bounds, deaths, and any
        /// game-specific debug values. The SDK adds fps, frame_ms, events and errors.</summary>
        void WriteState(IDictionary<string, object> state);

        bool TryGetTeleport(string name, out Vector3 position);

        /// <summary>A path from the player to the target over the game's navmesh:
        /// {"reachable": bool, "points": [[x, y, z], ...]}.</summary>
        IDictionary<string, object> NavPath(Vector3 target);
    }

    /// <summary>
    /// Optional, for games that load scenes asynchronously. Implement it next to <see cref="IPlaytesterGame"/> and the
    /// host waits for loading instead of handing the agent a loading screen.
    /// </summary>
    public interface IPlaytesterLoading
    {
        /// <summary>Called once per frame after ResetGame, with game time running, until it returns true. The host
        /// gives up and fails the reset after <see cref="PlaytesterHost.loadTimeout"/> seconds.</summary>
        bool ContinueReset();

        /// <summary>True while the game is between scenes (for example after walking through an exit). A step that
        /// ends while this is true is extended until it is false.</summary>
        bool IsLoading { get; }
    }
}
