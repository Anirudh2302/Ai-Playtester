using System.Collections.Generic;
using Unity.MLAgents;
using Unity.MLAgents.Actuators;
using Unity.MLAgents.Sensors;
using UnityEngine;

namespace Playtester
{
    /// <summary>
    /// The ML-Agents bridge. Each step it sends a vector observation (for the RL explorer), the camera
    /// frame (for the vision LLM, via CameraSensorComponent) and a JSON debug state (for the bug oracles),
    /// then applies the chosen discrete action to the player.
    /// </summary>
    public class PlaytesterAgent : Agent
    {
        public const int Radius = 3;                                  // local tile grid is 7x7
        public const int VectorSize = 7 + (2 * Radius + 1) * (2 * Radius + 1);

        PlayerController2D player;
        Rigidbody2D rb;
        bool training;
        readonly HashSet<Vector2Int> visited = new HashSet<Vector2Int>();
        int stepCount;

        public override void Initialize()
        {
            player = GetComponent<PlayerController2D>();
            rb = GetComponent<Rigidbody2D>();
            training = AgentFactory.HasArg("-training");
            MaxStep = training ? 1500 : 0;
        }

        public override void OnEpisodeBegin()
        {
            visited.Clear();
            stepCount = 0;
            if (training) Bootstrap.I.ResetLevel();
        }

        // ---- observations ---------------------------------------------------------------------
        public override void CollectObservations(VectorSensor sensor)
        {
            var level = Bootstrap.I.Level;
            var p = transform.position;
            sensor.AddObservation(p.x / level.Width);
            sensor.AddObservation(p.y / level.Height);
            sensor.AddObservation(rb.linearVelocity / 20f);
            sensor.AddObservation(player.Grounded);
            sensor.AddObservation(GameState.I.HasKey);
            sensor.AddObservation(GameState.I.Coins / 10f);
            int cx = Mathf.FloorToInt(p.x), cy = Mathf.FloorToInt(p.y);
            for (int dy = -Radius; dy <= Radius; dy++)
                for (int dx = -Radius; dx <= Radius; dx++)
                    sensor.AddObservation(SolidAt(cx + dx, cy + dy));

            if (training) RewardFromEvents();
            // The trainer (mlagents-learn) does not read the debug state, so skip it while training.
            if (Academy.Instance.IsCommunicatorOn && !training) AgentFactory.Channel.SendState(MiniJson.Write(BuildState()));
            GameState.I.Events.Clear();
        }

        float SolidAt(int x, int y)
        {
            var level = Bootstrap.I.Level;
            int r = level.Height - 1 - y;
            if (x < 0 || x >= level.Width || r < 0 || r >= level.Height) return 0f;
            return level.Solid[x, r];
        }

        /// <summary>Debug state in the same convention as the Python mock (tile units, y down, top-left of player).</summary>
        Dictionary<string, object> BuildState()
        {
            var gs = GameState.I;
            var level = Bootstrap.I.Level;
            var p = transform.position;
            var v = rb.linearVelocity;
            return new Dictionary<string, object>
            {
                ["x"] = p.x - 0.4f, ["y"] = level.Height - (p.y + 0.45f), ["vx"] = v.x, ["vy"] = -v.y,
                ["on_ground"] = player.Grounded, ["level"] = 1, ["coins"] = gs.Coins, ["has_key"] = gs.HasKey,
                ["deaths"] = gs.Deaths, ["paused"] = gs.Paused, ["crashed"] = gs.Crashed,
                ["level_complete"] = gs.LevelComplete, ["fps"] = FrameCost.Fps,
                ["zone"] = player.CurrentZone, ["errors"] = new List<string>(gs.Errors),
                ["events"] = new List<Dictionary<string, object>>(gs.Events), ["step"] = stepCount,
                ["bounds"] = new Dictionary<string, object>
                    { ["xmin"] = 0, ["xmax"] = level.Width, ["ymin"] = -2, ["ymax"] = level.Height + 2 },
            };
        }

        // ---- actions --------------------------------------------------------------------------
        bool endPending;

        /// <summary>Exploration reward for the RL explorer: new tiles and pickups are good, dying and idling are not.</summary>
        void RewardFromEvents()
        {
            var cell = new Vector2Int(Mathf.FloorToInt(transform.position.x), Mathf.FloorToInt(transform.position.y));
            AddReward(visited.Add(cell) ? 0.02f : -0.0005f);
            foreach (var e in GameState.I.Events)
            {
                var t = (string)e["type"];
                if (t == "death") { AddReward(-0.5f); endPending = true; }
                if (t == "coin_collected" || t == "key_collected" || t == "door_opened") AddReward(0.2f);
                if (t == "level_complete") { AddReward(1f); endPending = true; }
            }
        }

        public override void OnActionReceived(ActionBuffers actions)
        {
            stepCount++;
            if (endPending) { endPending = false; EndEpisode(); return; }
            player.Command(actions.DiscreteActions[0]);
        }

        public override void Heuristic(in ActionBuffers actionsOut)
        {
            var d = actionsOut.DiscreteActions;
            d[0] = KeyboardInput.Current();
        }
    }
}
