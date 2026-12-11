using System;
using System.Collections.Generic;
using UnityEngine;

namespace Playtester
{
    /// <summary>
    /// Seeded bugs. Each id matches the plan's bug table. Enabled from the command line
    /// (-bugs 1,2,5) or at runtime through the playtester side channel.
    /// </summary>
    public static class BugFlags
    {
        public const int WallGap = 1, NoKillPlane = 2, CornerTrap = 3, PauseSoftlock = 4, KeyCrash = 5,
            CoinNoCount = 6, DoorNoKey = 7, ParticleSpam = 8, MissingTexture = 9, PlatformCeiling = 10,
            RespawnInHazard = 11, ScoreOverlap = 12;

        static readonly HashSet<int> enabled = new HashSet<int>();
        public static event Action Changed;

        public static bool On(int id) => enabled.Contains(id);

        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.SubsystemRegistration)]
        static void ResetStatics() { enabled.Clear(); Changed = null; }

        public static void Set(IEnumerable<int> ids)
        {
            enabled.Clear();
            foreach (var id in ids) enabled.Add(id);
            Changed?.Invoke();
        }

        public static void Parse(string csv)
        {
            var ids = new List<int>();
            foreach (var part in (csv ?? "").Split(','))
                if (int.TryParse(part.Trim(), out var id)) ids.Add(id);
            Set(ids);
        }

        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.BeforeSceneLoad)]
        static void ReadCommandLine()
        {
            var args = Environment.GetCommandLineArgs();
            for (int i = 0; i < args.Length - 1; i++)
                if (args[i] == "-bugs") Parse(args[i + 1]);
        }

        public static string Describe() => string.Join(",", enabled);
    }
}
