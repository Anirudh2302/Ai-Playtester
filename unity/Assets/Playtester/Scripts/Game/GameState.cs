using System.Collections.Generic;
using UnityEngine;

namespace Playtester
{
    /// <summary>Score, key, deaths, pause and the per-step event list the playtester reads.</summary>
    public class GameState : MonoBehaviour
    {
        public static GameState I { get; private set; }

        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.SubsystemRegistration)]
        static void ResetStatics() { I = null; }

        public int Coins;
        public bool HasKey;
        public int Deaths;
        public bool Paused;
        public bool LevelComplete;
        public bool Crashed;
        public readonly List<string> Errors = new List<string>();
        public readonly List<Dictionary<string, object>> Events = new List<Dictionary<string, object>>();
        public Rect Bounds;

        void Awake()
        {
            I = this;
            Application.logMessageReceived += OnLog;
        }

        void OnDestroy() => Application.logMessageReceived -= OnLog;

        void OnLog(string message, string stack, LogType type)
        {
            if (type != LogType.Exception && type != LogType.Error) return;
            Errors.Add(message);
            Emit("error", "message", message);
            // A script exception during gameplay freezes the game, like a real crash.
            // (Time.timeScale stays at 1 so ML-Agents can keep stepping and report it.)
            if (type == LogType.Exception) Crashed = true;
        }

        public void Emit(string type, params object[] kv)
        {
            var e = new Dictionary<string, object> { ["type"] = type };
            for (int i = 0; i + 1 < kv.Length; i += 2) e[(string)kv[i]] = kv[i + 1];
            Events.Add(e);
        }

        public void AddCoin(bool counts)
        {
            int before = Coins;
            if (counts) Coins++;
            Emit("coin_collected", "counter_before", before, "counter_after", Coins);
        }

        public void ResetState()
        {
            Coins = 0; HasKey = false; Paused = false; LevelComplete = false; Crashed = false;
            Errors.Clear(); Events.Clear();
        }
    }
}
